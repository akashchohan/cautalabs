// How Cauta's letters look and how everything moves, in one place.
import SwiftUI

extension Font {
    /// The name and big words: wide and calm.
    static func grand(_ size: CGFloat) -> Font { .system(size: size, weight: .medium).width(.init(0.1)) }
    /// What you read: a little larger and stronger than usual. It follows the text size you chose for the iPhone.
    static let read = Font.system(.title3, weight: .medium)
    static let small = Font.system(.subheadline, weight: .medium)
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
