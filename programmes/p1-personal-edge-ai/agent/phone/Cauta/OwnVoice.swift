// The iPhone's own voice. It speaks only when your Mac's voice does not come: the Mac sleeps, is busy, or is out of reach.
import AVFoundation

enum OwnVoice {
    /// A sentence as pieces of sound, for the same loudspeaker and echo removal as Cauta's usual voice. Made on this phone.
    static func pieces(_ words: String) -> AsyncStream<(rate: Double, sound: Data)> {
        let wish = AVSpeechUtterance(string: words), maker = AVSpeechSynthesizer(), latest = Latest()
        wish.voice = best
        let (stream, line) = AsyncStream<(rate: Double, sound: Data)>.makeStream()
        maker.write(wish) { buffer in
            guard let buffer = buffer as? AVAudioPCMBuffer, buffer.frameLength > 0 else { return line.finish() } // an empty one is the last
            latest.set()
            if let sound = numbers(buffer) { line.yield((buffer.format.sampleRate, sound)) }
        }
        // iOS does not always send that empty one. It makes speech far faster than it is spoken, so a second without any is the end.
        let end = Task {
            while !Task.isCancelled, latest.age < (latest.came ? 1 : 5) { try? await Task.sleep(for: .seconds(0.1)) }
            line.finish()
        }
        line.onTermination = { _ in end.cancel(); _ = maker } // it must live until the last piece
        return stream
    }

    /// When the latest piece came.
    private final class Latest: @unchecked Sendable {
        private let lock = NSLock()
        private var at = Date.now, some = false
        func set() { lock.withLock { (at, some) = (.now, true) } }
        var age: Double { lock.withLock { Date.now.timeIntervalSince(at) } }
        var came: Bool { lock.withLock { some } }
    }

    /// The best English voice on this phone: one you downloaded in iOS Settings, else the usual one.
    private static let best = AVSpeechSynthesisVoice.speechVoices()
        .filter { $0.language.hasPrefix("en") && $0.quality != .default && !$0.voiceTraits.contains(.isNoveltyVoice) }
        .max { $0.quality.rawValue < $1.quality.rawValue } ?? AVSpeechSynthesisVoice(language: "en-GB")

    private static func numbers(_ buffer: AVAudioPCMBuffer) -> Data? {
        let count = Int(buffer.frameLength)
        if let whole = buffer.int16ChannelData?[0] { return Data(bytes: whole, count: count * 2) }
        guard let wave = buffer.floatChannelData?[0] else { return nil }
        var sound = Data(capacity: count * 2)
        for i in 0..<count { withUnsafeBytes(of: Int16(max(-1, min(1, wave[i])) * 32_767).littleEndian) { sound.append(contentsOf: $0) } }
        return sound
    }
}
