// The iPhone's microphone and speaker. iOS takes Cauta's own voice out of the microphone (voice processing), so you can
// talk over it. While this runs, iOS keeps the app alive with the phone locked and in a pocket.
import AVFoundation

final class Sound: @unchecked Sendable {
    /// A tenth of a second of sound: 1,600 whole numbers at 16,000 a second, and how loud it is.
    var onPiece: (@Sendable (Data, Float) -> Void)?
    /// iOS took the sound away (a phone call), or gave it back.
    var onPause: (@Sendable (Bool) -> Void)?

    private var engine = AVAudioEngine()
    private var player = AVAudioPlayerNode()
    private var pace = AVAudioUnitTimePitch()
    private var rate = 48_000.0
    private var running = false
    /// Waiting for its name only: no echo work, no earphone calls, long rests for the processor. Music keeps its quality.
    private(set) var saving = false
    private var watching: [NSObjectProtocol] = []
    #if targetEnvironment(simulator)
    private var pretend: Task<Void, Never>?
    #endif

    private static let heard = AVAudioFormat(commonFormat: .pcmFormatInt16, sampleRate: 16_000, channels: 1, interleaved: true)!

    static func allowed() async -> Bool { await AVAudioApplication.requestRecordPermission() }

    /// calm: only listen, as for a long talk: the room as it is, little battery, and your music stays as it was.
    func start(calm: Bool = false) throws {
        saving = calm
        try choose()
        try build()
        running = true
        watch(AVAudioSession.sharedInstance())
    }

    func save(_ on: Bool) {
        guard running, on != saving else { return }
        saving = on
        recover()
    }

    private func choose() throws {
        let session = AVAudioSession.sharedInstance()
        if saving {
            try session.setCategory(.playAndRecord, mode: .default, options: [.defaultToSpeaker, .allowBluetoothA2DP, .mixWithOthers])
            try? session.setPreferredSampleRate(16_000)
            try? session.setPreferredIOBufferDuration(0.09)
        } else {
            try session.setCategory(.playAndRecord, mode: .voiceChat, options: [.defaultToSpeaker, .allowBluetoothHFP, .mixWithOthers])
            try? session.setPreferredSampleRate(48_000)
            try? session.setPreferredIOBufferDuration(0.02)
        }
        try session.setActive(true)
    }

    func stop() {
        running = false
        #if targetEnvironment(simulator)
        pretend?.cancel()
        #endif
        watching.forEach(NotificationCenter.default.removeObserver)
        watching = []
        engine.inputNode.removeTap(onBus: 0)
        engine.stop()
        try? AVAudioSession.sharedInstance().setActive(false, options: .notifyOthersOnDeactivation) // your music goes on
    }

    private func build() throws {
        engine = AVAudioEngine()
        player = AVAudioPlayerNode()
        pace = AVAudioUnitTimePitch()
        let microphone = engine.inputNode
        #if !targetEnvironment(simulator)
        if !saving {
            try microphone.setVoiceProcessingEnabled(true)
            microphone.voiceProcessingOtherAudioDuckingConfiguration = .init(enableAdvancedDucking: true, duckingLevel: .min)
        }
        #endif
        engine.attach(player)
        engine.attach(pace)
        connect()
        let pack = Packer { [weak self] piece, loud in self?.onPiece?(piece, loud) }
        #if targetEnvironment(simulator)
        pretend?.cancel()
        pretend = Pretend.microphone { [weak self] piece, loud in self?.onPiece?(piece, loud) }
        _ = pack
        #else
        microphone.installTap(onBus: 0, bufferSize: 2048, format: nil) { buffer, _ in pack.add(buffer, to: Sound.heard) }
        #endif
        #if targetEnvironment(simulator)
        engine.mainMixerNode.outputVolume = 0 // the simulator is for looking; it must not talk in the room
        #endif
        engine.prepare()
        try engine.start()
        player.play()
    }

    private func connect() {
        let format = AVAudioFormat(standardFormatWithSampleRate: rate, channels: 1)!
        engine.connect(player, to: pace, format: format)
        engine.connect(pace, to: engine.mainMixerNode, format: format)
    }

    /// Other earphones, a phone call, or iOS starting its sound anew: build everything again and go on.
    private func watch(_ session: AVAudioSession) {
        let center = NotificationCenter.default
        let again: @Sendable (Notification) -> Void = { [weak self] _ in if self?.engine.isRunning == false { self?.recover() } }
        watching = [
            center.addObserver(forName: .AVAudioEngineConfigurationChange, object: nil, queue: .main, using: again),
            center.addObserver(forName: AVAudioSession.mediaServicesWereResetNotification, object: nil, queue: .main, using: again),
            center.addObserver(forName: AVAudioSession.interruptionNotification, object: session, queue: .main) { [weak self] note in
                let kind = (note.userInfo?[AVAudioSessionInterruptionTypeKey] as? UInt).flatMap(AVAudioSession.InterruptionType.init)
                self?.onPause?(kind == .began)
                if kind == .ended { self?.recover(tries: 4) }
            },
        ]
    }

    private func recover(tries: Int = 5) {
        guard running else { return }
        engine.inputNode.removeTap(onBus: 0)
        engine.stop()
        do {
            let (loud, fast) = (player.volume, pace.rate)
            try choose()
            try build()
            (player.volume, pace.rate) = (loud, fast)
            if tries < 5 { onPause?(false) }
        } catch where tries > 0 {
            DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) { [weak self] in self?.recover(tries: tries - 1) }
        } catch { onPause?(true) }
    }

    // MARK: Speaking

    var volume: Float { get { player.volume } set { player.volume = newValue } }
    var speed: Float { get { pace.rate } set { pace.rate = newValue } }

    /// Get ready for a voice that comes at this rate. Only while nothing plays.
    func prepare(rate new: Double) {
        guard new != rate, new > 0 else { return }
        rate = new
        player.stop()
        engine.disconnectNodeOutput(player)
        engine.disconnectNodeOutput(pace)
        connect()
    }

    /// Put this piece behind the ones before it.
    func add(_ samples: Data) {
        guard let buffer = buffer(samples) else { return }
        if !player.isPlaying { player.play() }
        player.scheduleBuffer(buffer)
    }

    /// A moment of silence. In front of a sentence it is a reserve against a slow network; after it, it returns when
    /// everything before has been heard, or was stopped.
    func silence(_ seconds: Double) async {
        guard let buffer = buffer(Data(count: Int(rate * seconds) * 2)) else { return }
        await player.scheduleBuffer(buffer, completionCallbackType: .dataPlayedBack)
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

    func hush() { player.stop() }

    /// Two soft notes: it heard its name.
    func chime() {
        let size = Int(rate * 0.42)
        var wave = Data(capacity: size * 2)
        for i in 0..<size {
            let at = Double(i) / rate, note = at < 0.13 ? 660.0 : 880.0, since = at < 0.13 ? at : at - 0.13
            let value = Int16(sin(2 * .pi * note * at) * exp(-since * 13) * min(1, since * 200) * 4_500)
            withUnsafeBytes(of: value.littleEndian) { wave.append(contentsOf: $0) }
        }
        add(wave)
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
        }
    }
}
