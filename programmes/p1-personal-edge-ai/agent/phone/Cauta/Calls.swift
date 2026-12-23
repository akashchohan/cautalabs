// Are you in a call? iOS tells every app that a call goes on (Phone, FaceTime, WhatsApp), never with whom, and without a permission.
import CallKit

@MainActor
final class Calls: NSObject, CXCallObserverDelegate {
    private let observer = CXCallObserver()
    private var again: Task<Void, Never>?
    private var told = false

    override init() {
        super.init()
        observer.setDelegate(self, queue: .main)
    }

    nonisolated func callObserver(_ observer: CXCallObserver, callChanged call: CXCall) { Task { @MainActor in tell() } }

    /// Now, and then every minute while the call lasts, because the Pi forgets a call it hears nothing more of.
    func tell() {
        let on = observer.calls.contains { !$0.hasEnded && ($0.hasConnected || $0.isOutgoing) }
        guard on || told else { return }
        if on != told { again?.cancel(); again = nil; if on { Cauta.shared.hangUp() } }
        told = on
        guard again == nil else { return }
        again = Task { [weak self] in
            repeat {
                _ = try? await Cauta.shared.pi.ask("phone-call/\(on ? "on" : "off")", "POST")
                if on { try? await Task.sleep(for: .seconds(60)) }
            } while on && !Task.isCancelled
            if !Task.isCancelled { self?.again = nil }
        }
    }
}
