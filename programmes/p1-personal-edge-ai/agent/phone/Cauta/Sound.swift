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
            guard running, rests != on else { return }
            rests = on
            again()
        }
    }

    func stop() { work.async { [self] in halt() } }

    private func halt() {
        if running { Mix.shared.open(nil) }
        running = false
        #if targetEnvironment(simulator)
        pretend?.cancel()
        #endif
        watching.forEach(NotificationCenter.default.removeObserver)
        watching = []
        player.stop() // whoever waits for the end of a sentence goes on
        engine.inputNode.removeTap(onBus: 0)
        engine.stop()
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
        #if PROBE
        Probe.say("sound on: saving \(rests), microphone \(engine.inputNode.outputFormat(forBus: 0)), out \(engine.outputNode.inputFormat(forBus: 0)), route \(AVAudioSession.sharedInstance().currentRoute.inputs.map(\.portName)) to \(AVAudioSession.sharedInstance().currentRoute.outputs.map(\.portName)), volume \(AVAudioSession.sharedInstance().outputVolume)")
        #endif
    }

    /// From the iPhone's own microphone: passed on unless the Cauta Ear is nearer to you (Ear.swift).
    private func phone(_ piece: Data, _ loud: Float) { if Mix.shared.takesPhone { onPiece?(piece, loud) } }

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
        guard running, !engine.isRunning else { return }
        #if PROBE
        Probe.say("sound was stopped by iOS, going on")
        #endif
        restarts = Date.now.timeIntervalSince(lastRestart) < 10 ? restarts + 1 : 1
        lastRestart = .now
        guard restarts < 6 else { onPause?(true); return } // rather quiet and honest than a loop
        player.stop()
        do { try run() } catch { again() }
    }

    /// Everything new: another way of listening, or iOS gave the sound back after a call.
    private func again(tries: Int = 5) {
        guard running else { return }
        player.stop()
        engine.inputNode.removeTap(onBus: 0)
        engine.stop()
        do {
            try choose()
            try build()
            if tries < 5 { onPause?(false) }
        } catch where tries > 0 {
            work.asyncAfter(deadline: .now() + 1.5) { [weak self] in self?.again(tries: tries - 1) }
        } catch { onPause?(true) }
    }

    // MARK: Speaking

    func volume(_ new: Float) { work.async { [self] in loudness = new; player.volume = new } }
    func speed(_ new: Float) { work.async { [self] in tempo = new; pace.rate = new } }

    /// Get ready for a voice that comes at this rate. Only while nothing plays.
    func prepare(rate new: Double) {
        work.async { [self] in
            guard new != rate, new > 0 else { return }
            rate = new
            player.stop()
            engine.disconnectNodeOutput(player)
            engine.disconnectNodeOutput(pace)
            connect()
        }
    }

    /// Put this piece behind the ones before it.
    func add(_ samples: Data) {
        work.async { [self] in
            guard let buffer = buffer(samples) else { return }
            if !player.isPlaying { player.play() }
            player.scheduleBuffer(buffer)
        }
    }

    /// A moment of silence after a sentence. It returns when everything before has been heard, or was stopped.
    func silence(_ seconds: Double) async {
        await withCheckedContinuation { (done: CheckedContinuation<Void, Never>) in
            work.async { [self] in
                guard let buffer = buffer(Data(count: Int(rate * seconds) * 2)) else { return done.resume() }
                if !player.isPlaying { player.play() }
                player.scheduleBuffer(buffer, completionCallbackType: .dataPlayedBack) { _ in done.resume() }
            }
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

    func hush() { work.async { [self] in player.stop() } }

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
