// How Cauta's letters look and how everything moves, in one place.
import SwiftUI

extension Font {
    /// Big words and short labels: calm, with round ends and the round a of the name (Wordmark).
    static func grand(_ size: CGFloat) -> Font { Font(UIFont.cauta(size, .medium)) }
    /// What you read: a little larger and stronger than usual. It follows the text size you chose for the iPhone.
    static var read: Font { .cauta(.title3, .regular) }
    /// A little stronger: titles in a list, labels, whatever matters first.
    static var small: Font { .cauta(.subheadline) }
}

/// Round letters also where Apple draws them: titles and search fields.
@MainActor func roundLetters() {
    UINavigationBar.appearance().titleTextAttributes = [.font: UIFont.cauta(19, .semibold)]
    UITextField.appearance(whenContainedInInstancesOf: [UISearchBar.self]).defaultTextAttributes = [.font: UIFont.cauta(18, .medium), .foregroundColor: UIColor.label]
}

extension Color {
    /// Under what Cauta says: a little lighter than the page, in the dark and in the light.
    static let card = Color(UIColor { UIColor(white: 1, alpha: $0.userInterfaceStyle == .dark ? 0.08 : 0.72) })
}

extension Color {
    /// The side panel: a step darker green than the page, the same as in the web page. Its tiles and icons.
    static let side = Color(UIColor { $0.userInterfaceStyle == .dark ? UIColor(red: 0.027, green: 0.157, blue: 0.11, alpha: 1) : UIColor(red: 0.827, green: 0.918, blue: 0.867, alpha: 1) })
    static let sideLow = Color(UIColor { $0.userInterfaceStyle == .dark ? UIColor(red: 0.016, green: 0.102, blue: 0.071, alpha: 1) : UIColor(red: 0.765, green: 0.886, blue: 0.82, alpha: 1) })
    static let tile = Color(UIColor { $0.userInterfaceStyle == .dark ? UIColor(red: 0.059, green: 0.267, blue: 0.188, alpha: 0.65) : UIColor(red: 1, green: 1, blue: 1, alpha: 0.61) })
    static let icon = Color(UIColor { $0.userInterfaceStyle == .dark ? UIColor(red: 0.36, green: 0.94, blue: 0.65, alpha: 1) : UIColor(red: 0.02, green: 0.42, blue: 0.25, alpha: 1) })
}

extension Animation {
    /// Slow to stop and without a bounce, like silk.
    static let silk = Animation.spring(duration: 0.6, bounce: 0)
    static let panel = Animation.spring(duration: 0.42, bounce: 0.06)
    static let glide = Animation.spring(duration: 0.7, bounce: 0.12)
}

/// Gives a little when you press it.
struct Soft: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        configuration.label.scaleEffect(configuration.isPressed ? 0.93 : 1).opacity(configuration.isPressed ? 0.85 : 1)
            .animation(.spring(duration: 0.35, bounce: 0.3), value: configuration.isPressed)
            .onChange(of: configuration.isPressed) { _, pressed in if pressed { Touch.tap() } }
    }
}

/// Text that flows in while it is written: the newest letters rise and become clear, however the network delivers them.
struct Flowing: View {
    let words: AttributedString
    let writing: Bool
    @State private var shown: Double?

    var body: some View {
        if writing || shown != nil {
            Text(words).textRenderer(Flow(shown: shown ?? 0))
                .onChange(of: words.characters.count, initial: true) { _, count in withAnimation(.smooth(duration: 0.8)) { shown = Double(count) + Flow.edge } }
        } else { Text(words) }
    }
}

private struct Flow: TextRenderer {
    static let edge = 18.0
    var shown: Double
    var animatableData: Double { get { shown } set { shown = newValue } }

    func draw(layout: Text.Layout, in pen: inout GraphicsContext) {
        var number = 0.0
        for line in layout {
            for run in line {
                let after = number + Double(run.count)
                if after <= shown - Flow.edge { pen.draw(run); number = after; continue }
                for letter in run {
                    let clear = min(1, max(0, (shown - number) / Flow.edge))
                    number += 1
                    guard clear > 0 else { continue }
                    var soft = pen
                    soft.opacity = clear
                    soft.translateBy(x: 0, y: (1 - clear) * 7)
                    soft.draw(letter)
                }
            }
        }
    }
}

/// The name in its own letters: every round part is the same perfect circle, like the ring (brand/cauta-name.svg).
struct Wordmark: View {
    var high: CGFloat = 20
    var body: some View { Name().stroke(style: StrokeStyle(lineWidth: high * 30 / 292, lineCap: .round, lineJoin: .round)).frame(width: high * 1158 / 292, height: high).accessibilityLabel("Cauta") }

    private struct Name: Shape {
        func path(in place: CGRect) -> Path {
            let k = place.height / 292, base = 177.0 // the middle of the circles
            func at(_ x: Double, _ y: Double) -> CGPoint { CGPoint(x: (x + 15) * k, y: (base + y) * k) }
            var path = Path()
            func line(_ x: Double, _ from: Double, _ to: Double) { path.move(to: at(x, from)); path.addLine(to: at(x, to)) }
            path.addArc(center: at(100, 0), radius: 100 * k, startAngle: .degrees(-46), endAngle: .degrees(46), clockwise: true)
            for x in [253.5, 928.4] { path.addEllipse(in: CGRect(origin: at(x, -100), size: CGSize(width: 200 * k, height: 200 * k))); line(x + 200, -100, 100) }
            path.move(to: at(537.5, -100)); path.addLine(to: at(537.5, 14))
            path.addArc(center: at(623.5, 14), radius: 86 * k, startAngle: .degrees(180), endAngle: .degrees(0), clockwise: true)
            line(709.5, -100, 100)
            line(773 + 46, -162, 100); path.move(to: at(773, -100)); path.addLine(to: at(865, -100))
            return path
        }
    }
}
