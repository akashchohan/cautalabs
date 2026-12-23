// How Cauta's letters look and how everything moves, in one place.
import SwiftUI

extension Font {
    /// Big words and short labels: calm, with round ends. Only the name has letters of its own (Wordmark).
    static func grand(_ size: CGFloat) -> Font { .system(size: size, weight: .medium, design: .rounded) }
    /// What you read: a little larger and stronger than usual. It follows the text size you chose for the iPhone.
    static let read = Font.system(.title3, design: .rounded, weight: .medium)
    static let small = Font.system(.subheadline, design: .rounded, weight: .medium)
}

/// Round letters also where Apple draws them: titles and search fields.
@MainActor func roundLetters() {
    func font(_ size: CGFloat, _ weight: UIFont.Weight) -> UIFont {
        let usual = UIFont.systemFont(ofSize: size, weight: weight)
        return usual.fontDescriptor.withDesign(.rounded).map { UIFont(descriptor: $0, size: size) } ?? usual
    }
    UINavigationBar.appearance().titleTextAttributes = [.font: font(19, .semibold)]
    UITextField.appearance(whenContainedInInstancesOf: [UISearchBar.self]).defaultTextAttributes = [.font: font(18, .medium), .foregroundColor: UIColor.label]
}

extension Animation {
    /// Slow to stop and without a bounce, like silk.
    static let silk = Animation.spring(duration: 0.6, bounce: 0)
    static let glide = Animation.spring(duration: 0.7, bounce: 0.12)
}

/// Gives a little when you press it.
struct Soft: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        configuration.label.scaleEffect(configuration.isPressed ? 0.93 : 1).opacity(configuration.isPressed ? 0.85 : 1)
            .animation(.spring(duration: 0.35, bounce: 0.3), value: configuration.isPressed)
            .sensoryFeedback(.impact(weight: .light, intensity: 0.6), trigger: configuration.isPressed) { _, pressed in pressed }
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
