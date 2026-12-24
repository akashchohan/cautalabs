// The iPhone's microphone and speaker. iOS takes Cauta's own voice out of the microphone (voice processing), so you can
// talk over it. While this runs, iOS keeps the app alive with the phone locked and in a pocket.
import AVFoundation

final class Sound: @unchecked Sendable {
    /// A tenth of a second of sound: 1,600 whole numbers at 16,000 a second, and how loud it is.
    var onPiece: (@Sendable (Data, Float) -> Void)?
    /// iOS took the sound away (a phone call), or gave it back.
    var onPause: (@Sendable (Bool) -> Void)?

    /// Waiting for its name only: no echo work, no earphone calls, long rests for the processor. Music keeps its quality.
    private(set) var saving = false

    // Everything below happens on this queue and never on the screen's thread: iOS can take a second to switch echo removal on.
    private static let work = DispatchQueue(label: "sound", qos: .userInteractive) // one for the talk and the recorder, so they never cross
    private var work: DispatchQueue { Sound.work }
    private var engine = AVAudioEngine()
    private var player = AVAudioPlayerNode()
    private var pace = AVAudioUnitTimePitch()
    private var rate = 48_000.0
    private var running = false, rests = false
    private var loudness: Float = 1, tempo: Float = 1
    private var restarts = 0, lastRestart = Date.distantPast
    private var watching: [NSObjectProtocol] = []
    /// What is still to be heard. iOS stops the sound whenever it likes (another app, earphones, a new way of listening).
    /// These pieces are then played again on the new one, so no word of an answer is lost.
    private struct Piece { let id: Int, sound: Data, heard: (@Sendable () -> Void)? }
    private var ahead: [Piece] = [], count = 0
    private var round = 0 // a new one each time the player stops, so an old player's word no longer counts
    private var mending = false, minding = false, stuck = 0
    private(set) var mended = 0 // how often iOS stopped it while Cauta spoke
    #if targetEnvironment(simulator)
    private var pretend: Task<Void, Never>?
    #endif

    private static let heard = AVAudioFormat(commonFormat: .pcmFormatInt16, sampleRate: 16_000, channels: 1, interleaved: true)!

    static func allowed() async -> Bool { await AVAudioApplication.requestRecordPermission() }

    /// calm: only listen, as for a long talk: the room as it is, little battery, and your music stays as it was.
    func start(calm: Bool = false) async throws {
        saving = calm
        Mix.shared.rest(false) // a long talk needs every sound
        try await withCheckedThrowingContinuation { (done: CheckedContinuation<Void, Error>) in
            work.async { [self] in
                rests = calm
                running = true
                watch()
                do { try choose(); try build(); Mix.shared.open(onPiece); done.resume() } catch { halt(); done.resume(throwing: error) }
            }
        }
    }

    func save(_ on: Bool) {
        guard on != saving else { return }
        saving = on
        Mix.shared.rest(on)
        work.async { [self] in
            guard running, rests != saving else { return } // changed back meanwhile: then the sound need not stop at all
            rests = saving
            again()
        }
    }

    func stop() { work.async { [self] in halt() } }

    private func halt() {
        guard running else { return }
        Mix.shared.open(nil)
        running = false
        #if targetEnvironment(simulator)
        pretend?.cancel()
        #endif
        watching.forEach(NotificationCenter.default.removeObserver)
        watching = []
        silent()
        drop()
        engine.inputNode.removeTap(onBus: 0)
        engine.stop()
        // An old engine takes the sound back a moment later, and then iOS keeps the whole app awake in your pocket.
        (engine, player, pace) = (AVAudioEngine(), AVAudioPlayerNode(), AVAudioUnitTimePitch())
        try? AVAudioSession.sharedInstance().setActive(false, options: .notifyOthersOnDeactivation) // your music goes on
    }

    private func choose() throws {
        let session = AVAudioSession.sharedInstance()
        if rests {
            try session.setCategory(.playAndRecord, mode: .default, options: [.defaultToSpeaker, .allowBluetoothA2DP, .mixWithOthers])
            try? session.setPreferredSampleRate(16_000)
            try? session.setPreferredIOBufferDuration(0.09)
        } else {
            try session.setCategory(.playAndRecord, mode: .voiceChat, options: [.defaultToSpeaker, .allowBluetoothHFP, .mixWithOthers])
            try? session.setPreferredSampleRate(48_000)
            try? session.setPreferredIOBufferDuration(0.02)
        }
        try? session.setAllowHapticsAndSystemSoundsDuringRecording(true) // else the phone never taps while it listens
        try session.setActive(true)
    }

    private func build() throws {
        engine = AVAudioEngine()
        player = AVAudioPlayerNode()
        pace = AVAudioUnitTimePitch()
        #if !targetEnvironment(simulator)
        if !rests {
            try engine.inputNode.setVoiceProcessingEnabled(true)
            engine.inputNode.voiceProcessingOtherAudioDuckingConfiguration = .init(enableAdvancedDucking: true, duckingLevel: .min)
        }
        #endif
        engine.attach(player)
        engine.attach(pace)
        connect()
        try run()
    }

    /// Start the engine as it is. iOS stops it once when echo removal comes on, or when earphones come and go.
    private func run() throws {
        #if targetEnvironment(simulator)
        pretend?.cancel()
        pretend = Pretend.microphone { [weak self] piece, loud in if Pretend.ear { Mix.shared.ear(piece) } else { self?.phone(piece, loud) } }
        engine.mainMixerNode.outputVolume = 0 // the simulator is for looking; it must not talk in the room
        #else
        let microphone = engine.inputNode, pack = Packer { [weak self] piece, loud in self?.phone(piece, loud) }
        microphone.removeTap(onBus: 0)
        microphone.installTap(onBus: 0, bufferSize: 2048, format: nil) { buffer, _ in pack.add(buffer, to: Sound.heard) }
        #endif
        engine.prepare()
        try engine.start()
        (player.volume, pace.rate) = (loudness, tempo)
        player.play()
        aloud()
        if !ahead.isEmpty { mended += 1 }
        ahead.forEach(play)
        #if PROBE
        Probe.say("sound on: saving \(rests), microphone \(engine.inputNode.outputFormat(forBus: 0)), out \(engine.outputNode.inputFormat(forBus: 0)), route \(AVAudioSession.sharedInstance().currentRoute.inputs.map(\.portName)) to \(AVAudioSession.sharedInstance().currentRoute.outputs.map(\.portName)), volume \(AVAudioSession.sharedInstance().outputVolume)")
        #endif
    }

    /// From the iPhone's own microphone: passed on unless the Cauta Ear is nearer to you (Ear.swift).
    private func phone(_ piece: Data, _ loud: Float) { if Mix.shared.takesPhone { onPiece?(piece, loud) } }

    /// After a change iOS sometimes picks the small earpiece, and then you hear nothing.
    private func aloud() {
        let session = AVAudioSession.sharedInstance(), out = session.currentRoute.outputs
        if !out.isEmpty, out.allSatisfy({ $0.portType == .builtInReceiver }) { try? session.overrideOutputAudioPort(.speaker) }
    }

    /// Where the sound comes out, and how loud the iPhone is.
    static var outlet: String {
        let session = AVAudioSession.sharedInstance()
        return "\(session.currentRoute.outputs.first?.portType.rawValue ?? "nowhere") \(Int(session.outputVolume * 100))%"
    }

    private func connect() {
        let format = AVAudioFormat(standardFormatWithSampleRate: rate, channels: 1)!
        engine.connect(player, to: pace, format: format)
        engine.connect(pace, to: engine.mainMixerNode, format: format)
    }

    private func watch() {
        let center = NotificationCenter.default
        watching = [
            center.addObserver(forName: .AVAudioEngineConfigurationChange, object: nil, queue: nil) { [weak self] note in
                let which = note.object as AnyObject?
                self?.work.asyncAfter(deadline: .now() + 0.1) { if let self, which === self.engine { self.settle() } }
            },
            center.addObserver(forName: AVAudioSession.routeChangeNotification, object: nil, queue: nil) { [weak self] _ in self?.work.async { if let self, self.running { self.aloud() } } },
            center.addObserver(forName: AVAudioSession.mediaServicesWereResetNotification, object: nil, queue: nil) { [weak self] _ in self?.work.async { self?.again() } },
            center.addObserver(forName: AVAudioSession.interruptionNotification, object: nil, queue: nil) { [weak self] note in
                let kind = (note.userInfo?[AVAudioSessionInterruptionTypeKey] as? UInt).flatMap(AVAudioSession.InterruptionType.init)
                self?.onPause?(kind == .began)
                if kind == .ended { self?.work.async { self?.again(tries: 4) } }
            },
        ]
    }

    /// The same engine goes on. Building a new one here would make iOS stop it again, and so on for ever.
    private func settle() {
        guard running, !mending, !engine.isRunning else { return }
        #if PROBE
        Probe.say("sound was stopped by iOS, going on")
        #endif
        restarts = Date.now.timeIntervalSince(lastRestart) < 10 ? restarts + 1 : 1
        lastRestart = .now
        guard restarts < 6 else { drop(); onPause?(true); return } // rather quiet and honest than a loop
        silent()
        do { try run() } catch { again() }
    }

    /// Everything new: another way of listening, or iOS gave the sound back after a call.
    private func again(tries: Int = 5) {
        mending = false
        guard running else { return }
        silent()
        engine.inputNode.removeTap(onBus: 0)
        engine.stop()
        do {
            try choose()
            try build()
            if tries < 5 { onPause?(false) }
        } catch where tries > 0 {
            mending = true
            work.asyncAfter(deadline: .now() + 1.5) { [weak self] in self?.again(tries: tries - 1) }
        } catch { drop(); onPause?(true) }
    }

    // MARK: Speaking

    func volume(_ new: Float) { work.async { [self] in loudness = new; player.volume = new } }
    func speed(_ new: Float) { work.async { [self] in tempo = new; pace.rate = new } }

    /// Get ready for a voice that comes at this rate. Only while nothing plays.
    func prepare(rate new: Double) {
        work.async { [self] in
            guard new != rate, new > 0 else { return }
            rate = new
            guard running, player.engine != nil else { return } // the next start uses it
            player.stop()
            engine.disconnectNodeOutput(player)
            engine.disconnectNodeOutput(pace)
            connect()
        }
    }

    /// Put this piece behind the ones before it.
    func add(_ samples: Data) { work.async { [self] in put(samples) } }

    private func put(_ samples: Data, heard: (@Sendable () -> Void)? = nil) {
        guard running, samples.count > 1 else { heard?(); return }
        count += 1
        let piece = Piece(id: count, sound: samples, heard: heard)
        ahead.append(piece)
        mind()
        if engine.isRunning { play(piece) } else { work.asyncAfter(deadline: .now() + 0.3) { [weak self] in self?.settle() } } // it waits until the sound is back
    }

    private func play(_ piece: Piece) {
        guard let buffer = buffer(piece.sound) else { return }
        let mine = round
        player.scheduleBuffer(buffer, completionCallbackType: .dataPlayedBack) { [weak self] _ in self?.work.async { self?.over(piece.id, mine) } }
        if !player.isPlaying { player.play() }
    }

    private func over(_ id: Int, _ mine: Int) {
        guard mine == round, engine.isRunning, let at = ahead.firstIndex(where: { $0.id == id }) else { return }
        ahead.remove(at: at).heard?()
        stuck = 0
    }

    /// Sometimes the sound stands still and iOS says nothing. If a piece is not over a second after it should be, begin anew.
    private func mind() {
        guard !minding, let next = ahead.first else { return }
        minding = true
        work.asyncAfter(deadline: .now() + Double(next.sound.count / 2) / rate + 1) { [weak self] in
            guard let self else { return }
            minding = false
            if running, !mending, ahead.first?.id == next.id {
                stuck += 1
                switch stuck {
                case 1: silent(); engine.stop(); do { try run() } catch { again() } // the same one usually goes on
                case 2, 3: again()
                default: stuck = 0; drop()
                }
            }
            mind()
        }
    }

    /// The player stops, but what is still ahead stays.
    private func silent() { round += 1; player.stop() }
    /// Nothing more will be played, so whoever waits for the end of a sentence goes on.
    private func drop() { let old = ahead; ahead = []; old.forEach { $0.heard?() } }

    /// A moment of silence after a sentence. It returns when everything before has been heard, or was stopped.
    func silence(_ seconds: Double) async {
        await withCheckedContinuation { (done: CheckedContinuation<Void, Never>) in
            work.async { [self] in put(Data(count: Int(rate * seconds) * 2)) { done.resume() } }
        }
    }

    private func buffer(_ samples: Data) -> AVAudioPCMBuffer? {
        let count = samples.count / 2
        guard running, engine.isRunning, count > 0, let format = AVAudioFormat(standardFormatWithSampleRate: rate, channels: 1),
              let buffer = AVAudioPCMBuffer(pcmFormat: format, frameCapacity: AVAudioFrameCount(count)), let wave = buffer.floatChannelData?[0] else { return nil }
        buffer.frameLength = AVAudioFrameCount(count)
        samples.withUnsafeBytes { raw in
            for i in 0..<count { wave[i] = Float(Int16(littleEndian: raw.loadUnaligned(fromByteOffset: i * 2, as: Int16.self))) / 32_768 }
        }
        return buffer
    }

    func hush() { work.async { [self] in silent(); drop() } }

    /// Two soft notes: it heard its name.
    func chime() {
        work.async { [self] in
            let size = Int(rate * 0.42)
            var wave = Data(capacity: size * 2)
            for i in 0..<size {
                let at = Double(i) / rate, note = at < 0.13 ? 660.0 : 880.0, since = at < 0.13 ? at : at - 0.13
                let value = Int16(sin(2 * .pi * note * at) * exp(-since * 13) * min(1, since * 200) * 11_000)
                withUnsafeBytes(of: value.littleEndian) { wave.append(contentsOf: $0) }
            }
            add(wave)
        }
    }
}

/// Turns whatever the microphone delivers into even pieces for the ears.
private final class Packer: @unchecked Sendable { // used only on the sound thread
    private var converter: AVAudioConverter?
    private var rest = Data()
    private let done: @Sendable (Data, Float) -> Void
    init(done: @escaping @Sendable (Data, Float) -> Void) { self.done = done }

    func add(_ buffer: AVAudioPCMBuffer, to format: AVAudioFormat) {
        if converter?.inputFormat != buffer.format {
            converter = AVAudioConverter(from: buffer.format, to: format)
            converter?.channelMap = [0] // with voice processing there can be more channels; the first is the clean one
        }
        let room = AVAudioFrameCount(Double(buffer.frameLength) * format.sampleRate / buffer.format.sampleRate) + 32
        guard let converter, let out = AVAudioPCMBuffer(pcmFormat: format, frameCapacity: room) else { return }
        var given = false
        converter.convert(to: out, error: nil) { _, status in
            status.pointee = given ? .noDataNow : .haveData
            defer { given = true }
            return given ? nil : buffer
        }
        guard let samples = out.int16ChannelData?[0], out.frameLength > 0 else { return }
        rest.append(Data(bytes: samples, count: Int(out.frameLength) * 2))
        while rest.count >= 3_200 {
            let piece = Data(rest.prefix(3_200))
            rest = Data(rest.dropFirst(3_200))
            let sum = piece.withUnsafeBytes { raw in raw.bindMemory(to: Int16.self).reduce(Float(0)) { $0 + Float($1) * Float($1) } }
            done(piece, (sum / 1_600).squareRoot() / 32_768)
            #if PROBE
            Meter.microphone.add((sum / 1_600).squareRoot() / 32_768)
            #endif
        }
    }
}
