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
    /// One colour for the light and one for the dark look, the same numbers as in the page (core/web/style.css).
    static func pair(_ light: UInt32, _ dark: UInt32) -> Color {
        Color(UIColor { looks in
            let hex = looks.userInterfaceStyle == .dark ? dark : light
            return UIColor(red: CGFloat(hex >> 16) / 255, green: CGFloat(hex >> 8 & 255) / 255, blue: CGFloat(hex & 255) / 255, alpha: 1)
        })
    }
    static let accent = pair(0x0F6B43, 0x83D6AB)
    static let brand = [pair(0x3FAE7C, 0x9BE3BF), pair(0x12804F, 0x5FCE98), pair(0x0F6B43, 0x3E9C73), pair(0x7CC9A3, 0xBFEBD3)] // greens only: light, usual, deep, pale
    /// For words that matter less. Lighter than Apple's grey, so they stay readable on dark glass.
    static let soft = pair(0x5F6964, 0x9BA4A0)
    /// Green: on, and at home. Blue: in the cloud. Grey: only waiting for its name.
    static func mood(_ mood: String) -> Color {
        switch mood {
        case "listening", "home": brand[1]
        case "cloud": pair(0x2F6DB5, 0x84B6EE)
        case "speaking": brand[0]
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
