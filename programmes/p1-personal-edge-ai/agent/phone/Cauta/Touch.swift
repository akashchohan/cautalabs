// What your fingers feel. Every tap, switch and answer goes through here, so one switch in Settings turns it all off.
import UIKit

@MainActor
enum Touch {
    static var on = UserDefaults.standard.object(forKey: "touch") as? Bool ?? true { didSet { UserDefaults.standard.set(on, forKey: "touch") } }
    private static let light = UIImpactFeedbackGenerator(style: .light), soft = UIImpactFeedbackGenerator(style: .soft), firm = UIImpactFeedbackGenerator(style: .medium)
    private static let choice = UISelectionFeedbackGenerator(), sign = UINotificationFeedbackGenerator()
    private static var lastWord = Date.distantPast

    /// A finger on a button.
    static func tap() { if on { light.impactOccurred(intensity: 0.65) } }
    /// Something leaves or opens: a question sent, Cauta starts to listen, the side panel clicks into place.
    static func go() { if on { firm.impactOccurred(intensity: 0.8) } }
    /// Cauta thinks, begins to speak, or is done.
    static func breath() { if on { soft.impactOccurred(intensity: 0.75) } }
    /// One step on a slider, one colour, one voice.
    static func step() { if on { choice.selectionChanged() } }
    /// Words arrive, like a quiet typewriter: at most eight a second.
    static func word() {
        guard on, Date.now.timeIntervalSince(lastWord) > 0.12 else { return }
        lastWord = .now
        soft.impactOccurred(intensity: 0.35)
    }
    static func good() { if on { sign.notificationOccurred(.success) } }
    static func ask() { if on { sign.notificationOccurred(.warning) } }
    static func bad() { if on { sign.notificationOccurred(.error) } }
}
