// What the app and the lock screen both know: how a talk looks there, and the button that begins one.
import ActivityKit
import AppIntents
import CoreText
import SwiftUI
import UIKit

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
    static let brand = [Color(red: 0.36, green: 0.96, blue: 0.66), Color(red: 0.08, green: 0.76, blue: 0.5), Color(red: 0.03, green: 0.58, blue: 0.55), Color(red: 0.72, green: 1, blue: 0.5)] // mint, emerald, teal, lime: the light of the G2 glasses
    /// For words that matter less. Lighter than Apple's grey, so they stay readable on dark glass.
    static let soft = Color(UIColor { $0.userInterfaceStyle == .dark ? UIColor(red: 0.72, green: 0.8, blue: 0.76, alpha: 1) : UIColor(red: 0.3, green: 0.38, blue: 0.34, alpha: 1) })
    /// Green: on, and at home. Blue: in the cloud. Grey: only waiting for its name.
    static func mood(_ mood: String) -> Color {
        switch mood {
        case "listening", "home": Color(red: 0.3, green: 0.95, blue: 0.55)
        case "cloud": Color(red: 0.24, green: 0.84, blue: 0.86)
        case "speaking": Color(red: 0.72, green: 1, blue: 0.5)
        default: .gray
        }
    }
}

extension UIFont {
    /// Apple's round letters, with an "a" like the one in Cauta's name: a circle and a stem.
    static func cauta(_ size: CGFloat, _ weight: UIFont.Weight) -> UIFont {
        let usual = UIFont.systemFont(ofSize: size, weight: weight)
        let roundA = [UIFontDescriptor.FeatureKey.type: kStylisticAlternativesType, .selector: kStylisticAltSevenOnSelector]
        return usual.fontDescriptor.withDesign(.rounded).map { UIFont(descriptor: $0.addingAttributes([.featureSettings: [roundA]]), size: size) } ?? usual
    }
}

extension Font {
    static func cauta(_ style: UIFont.TextStyle, _ weight: UIFont.Weight = .medium) -> Font {
        Font(UIFont.cauta(UIFont.preferredFont(forTextStyle: style).pointSize, weight))
    }
}
