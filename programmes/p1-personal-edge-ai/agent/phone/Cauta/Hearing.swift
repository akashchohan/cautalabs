// How loud your voice arrives, and through which microphone: this iPhone's own or the Cauta Ear.
import SwiftUI

/// Ten times a second, and only while you look at the app.
@MainActor @Observable
final class Level {
    static let shared = Level()
    private(set) var loud: Float = 0 // 0 is a quiet room, 1 is shouting
    private(set) var ear = false
    @ObservationIgnored nonisolated private let eyes = Eyes()
    var seen: Bool { get { eyes.open } set { eyes.open = newValue } }

    nonisolated func hear(_ strength: Float, ear: Bool) {
        guard eyes.open else { return }
        let now = min(1, max(0, (20 * log10(max(strength, 1e-6)) + 55) / 42)) // as ears count: each step is so many times louder
        Task { @MainActor in
            let new = max(now, loud - 0.14) // up at once, down softly
            if new != loud { loud = new }
            if ear != self.ear { self.ear = ear }
        }
    }

    private final class Eyes: @unchecked Sendable {
        private let lock = NSLock()
        private var yes = false
        var open: Bool { get { lock.withLock { yes } } set { lock.withLock { yes = newValue } } }
    }
}

struct Hearing: View {
    @Environment(Cauta.self) private var cauta
    @State private var level = Level.shared
    private static let steps = 16

    var body: some View {
        HStack(spacing: 8) {
            Image(systemName: cauta.muted ? "mic.slash.fill" : level.ear ? "dot.radiowaves.left.and.right" : "iphone")
                .font(.system(size: 15, weight: .medium)).foregroundStyle(cauta.muted ? .orange : Color.icon)
                .contentTransition(.symbolEffect(.replace)).frame(width: 20)
            Text(cauta.muted ? "Muted" : level.ear ? "Cauta Ear" : "iPhone").font(.cauta(.footnote)).foregroundStyle(Color.soft).lineLimit(1).contentTransition(.opacity)
            Spacer(minLength: 10)
            HStack(spacing: 3) {
                ForEach(0..<Self.steps, id: \.self) { step in
                    Capsule().fill(Float(step) < level.loud * Float(Self.steps) ? (step >= Self.steps - 2 ? Color.orange : Color.brand[1]) : Color.primary.opacity(0.13))
                        .frame(width: 3, height: 13)
                }
            }.animation(.smooth(duration: 0.12), value: level.loud)
        }
        .padding(.horizontal, 20).frame(minHeight: 22).animation(.silk, value: level.ear)
        .accessibilityElement(children: .ignore).accessibilityLabel("Microphone").accessibilityValue(cauta.muted ? "Muted" : level.ear ? "Cauta Ear" : "iPhone")
    }
}
