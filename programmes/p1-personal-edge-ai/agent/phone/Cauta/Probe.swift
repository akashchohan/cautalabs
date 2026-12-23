// Only in a test build (phone/probe.sh): says on the Mac what the real phone does: microphone, line, stutters, work.
// It prints how loud it is and how many words came, never the words themselves.
#if PROBE
import QuartzCore
import UIKit

@MainActor
final class Probe: NSObject {
    static let shared = Probe()
    private var link: CADisplayLink?
    private var last = 0.0, frames = 0, late = 0, worst = 0.0, spent = 0.0, at = CACurrentMediaTime()

    nonisolated static func say(_ words: String) { print("PROBE \(String(format: "%.2f", CACurrentMediaTime().truncatingRemainder(dividingBy: 1000))) \(words)"); fflush(stdout) }

    func begin() {
        guard link == nil else { return }
        spent = Probe.work()
        link = CADisplayLink(target: self, selector: #selector(frame))
        link?.preferredFrameRateRange = .init(minimum: 60, maximum: 120, preferred: 120)
        link?.add(to: .main, forMode: .common)
        if ProcessInfo.processInfo.environment["TALK"] != nil { Task { try? await Task.sleep(for: .seconds(3)); await Cauta.shared.beginTalk(); try? await Task.sleep(for: .seconds(4)); Probe.say("speaks now"); Cauta.shared.greet("there") } }
    }

    @objc private func frame(_ link: CADisplayLink) {
        let now = CACurrentMediaTime()
        if last > 0 { let gap = now - last; frames += 1; worst = max(worst, gap); if gap > 0.025 { late += 1 } }
        last = now
        guard now - at > 2 else { return }
        let used = Probe.work()
        Probe.say("screen \(Int(Double(frames) / (now - at)))/s, late \(late), worst \(Int(worst * 1000)) ms, processor \(Int((used - spent) / (now - at) * 100))%, heat \(ProcessInfo.processInfo.thermalState.rawValue), saver \(ProcessInfo.processInfo.isLowPowerModeEnabled), mood \(Cauta.shared.mood.rawValue), note: \(Cauta.shared.note)")
        (frames, late, worst, spent, at) = (0, 0, 0, used, now)
    }

    private static func work() -> Double {
        var use = rusage()
        getrusage(RUSAGE_SELF, &use)
        return Double(use.ru_utime.tv_sec + use.ru_stime.tv_sec) + Double(use.ru_utime.tv_usec + use.ru_stime.tv_usec) / 1e6
    }
}

/// Once a second: how many pieces the microphone gave, and the loudest.
final class Meter: @unchecked Sendable {
    static let microphone = Meter()
    private let lock = NSLock()
    private var pieces = 0, loudest: Float = 0, at = CACurrentMediaTime()
    func add(_ loud: Float) {
        lock.withLock {
            pieces += 1; loudest = max(loudest, loud)
            let now = CACurrentMediaTime()
            guard now - at > 1 else { return }
            Probe.say("microphone \(pieces) pieces, loudest \(String(format: "%.4f", loudest))")
            (pieces, loudest, at) = (0, 0, now)
        }
    }
}
#endif
