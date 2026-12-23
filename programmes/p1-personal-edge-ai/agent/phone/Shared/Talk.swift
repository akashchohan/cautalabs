// What the app and the lock screen both know: how a talk looks there, and the button that begins one.
import ActivityKit
import AppIntents
import SwiftUI

struct TalkLook: ActivityAttributes {
    struct ContentState: Codable, Hashable {
        var mood: String
        var note: String
        var words: String
    }
}

struct TalkIntent: AppIntent {
    static let title: LocalizedStringResource = "Talk to Cauta"
    static let description = IntentDescription("Opens Cauta and starts listening.")
    static let openAppWhenRun = true
    @MainActor func perform() async throws -> some IntentResult {
        NotificationCenter.default.post(name: .talk, object: nil)
        return .result()
    }
}

/// The button on the lock screen. iOS runs it inside the app, which is awake because it listens.
struct EndIntent: LiveActivityIntent {
    static let title: LocalizedStringResource = "End the talk"
    static let isDiscoverable = false
    @MainActor func perform() async throws -> some IntentResult {
        NotificationCenter.default.post(name: .endTalk, object: nil)
        return .result()
    }
}

extension Notification.Name {
    static let talk = Notification.Name("cauta.talk")
    static let endTalk = Notification.Name("cauta.end")
}

extension Color {
    static let brand = [Color(red: 0.27, green: 0.72, blue: 1), Color(red: 0.35, green: 0.42, blue: 1), Color(red: 0.54, green: 0.42, blue: 1), Color(red: 1, green: 0.44, blue: 0.57)]
    /// Green: on, and at home. Blue: in the cloud. Grey: only waiting for its name.
    static func mood(_ mood: String) -> Color {
        switch mood {
        case "listening", "home": Color(red: 0.21, green: 0.88, blue: 0.54)
        case "cloud": Color(red: 0.38, green: 0.71, blue: 1)
        case "speaking": Color(red: 0.62, green: 0.55, blue: 1)
        default: .gray
        }
    }
}
