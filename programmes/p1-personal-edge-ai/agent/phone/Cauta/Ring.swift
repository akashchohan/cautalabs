// Cauta's living mark, the same ring as in the page (core/web/ring.js): it opens up to your voice, turns while a model
// thinks, and ripples while Cauta speaks.
import SwiftUI

struct Ring: View {
    let mood: Cauta.Mood
    var loud: Float = 0
    @State private var motion = Motion()
    @Environment(\.accessibilityReduceMotion) private var still
    @Environment(\.colorScheme) private var scheme

    var body: some View {
        TimelineView(.animation(minimumInterval: mood == .off || mood == .waiting ? 1 / 30 : 1 / 60)) { time in
            Canvas { pen, size in
                motion.move(to: mood, loud: Double(loud), at: time.date.timeIntervalSinceReferenceDate, still: still)
                draw(&pen, min(size.width, size.height))
            }
        }
        .aspectRatio(1, contentMode: .fit)
        .accessibilityHidden(true)
    }

    private func draw(_ pen: inout GraphicsContext, _ size: CGFloat) {
        let middle = CGPoint(x: size / 2, y: size / 2), loud = motion.loud, radius = size * (0.28 + loud * 0.03)
        let glow = Color(red: 0.31, green: 0.75, blue: 1)
        pen.fill(Path(ellipseIn: CGRect(x: 0, y: 0, width: size, height: size)), with: .radialGradient(
            Gradient(stops: [.init(color: glow.opacity(0), location: 0), .init(color: glow.opacity(0.24 + loud * 0.4), location: 0.42), .init(color: glow.opacity(0), location: 1)]),
            center: middle, startRadius: radius * 0.45, endRadius: size / 2))
        pen.fill(Path(ellipseIn: CGRect(x: middle.x - radius, y: middle.y - radius, width: radius * 2, height: radius * 2)), with: .radialGradient(
            Gradient(colors: [Color(red: 0.55, green: 0.75, blue: 1).opacity(0.1 + loud * 0.5), Color(red: 0.47, green: 0.43, blue: 1).opacity(0.05 + loud * 0.25), .clear]),
            center: CGPoint(x: middle.x, y: middle.y - radius * 0.3), startRadius: 0, endRadius: radius))
        for (number, wave) in Ring.waves.enumerated() {
            let deep = radius * (motion.depth * 1.6 + loud * 0.3)
            var path = Path()
            for i in 0...160 {
                let at = Double(i) / 160 * 2 * .pi, way = number % 2 == 1 ? -1.0 : 1.0
                let far = radius + deep * sin(3 * at + wave.phase + motion.time * way) * (0.6 + 0.4 * cos(at - wave.phase + motion.time * 0.6))
                let point = CGPoint(x: middle.x + far * cos(at + motion.angle), y: middle.y + far * sin(at + motion.angle))
                if i == 0 { path.move(to: point) } else { path.addLine(to: point) }
            }
            path.closeSubpath()
            let colours = scheme == .light && number == 2 ? [Color(red: 0.11, green: 0.25, blue: 0.56), Color(red: 0.15, green: 0.32, blue: 0.62)] : wave.colours
            pen.stroke(path, with: .linearGradient(Gradient(colors: colours), startPoint: CGPoint(x: size * 0.2, y: size * 0.2), endPoint: CGPoint(x: size * 0.8, y: size * 0.8)),
                       style: StrokeStyle(lineWidth: radius * wave.width * 2.2, lineJoin: .round))
        }
    }

    private static let waves: [(phase: Double, width: Double, colours: [Color])] = [
        (0, 0.085, [Color(red: 0.56, green: 0.97, blue: 0.88), Color(red: 0.27, green: 0.72, blue: 1), Color(red: 0.35, green: 0.42, blue: 1)]),
        (1.9, 0.068, [Color(red: 1, green: 0.75, blue: 0.6), Color(red: 1, green: 0.44, blue: 0.57), Color(red: 0.54, green: 0.42, blue: 1)]),
        (3.9, 0.036, [.white, Color(red: 0.87, green: 0.95, blue: 1), .white]),
    ]

    private final class Motion {
        var depth = 0.09, speed = 0.5, turn = 0.05, time = 0.0, angle = 0.0, loud = 0.0
        private var before = 0.0

        func move(to mood: Cauta.Mood, loud wish: Double, at now: Double, still: Bool) {
            let step = max(0, min(0.1, now - before)), ease = 1 - exp(-step * 5)
            before = now
            let goal: (Double, Double, Double) = switch mood {
            case .off, .waiting: (0.09, 0.5, 0.05)
            case .listening: (0.1, 0.9, 0.1)
            case .home: (0.15, 2.2, 0.5)
            case .cloud: (0.16, 2.6, 0.8)
            case .speaking: (0.1, 1.6, 0.12)
            }
            depth += (goal.0 - depth) * ease; speed += (goal.1 - speed) * ease; turn += (goal.2 - turn) * ease
            let voice = mood == .speaking ? 0.35 + 0.25 * sin(now * 9) * sin(now * 5.3) : wish
            loud += (voice - loud) * (1 - exp(-step * 16))
            if !still { time += step * speed; angle += step * turn }
        }
    }
}
