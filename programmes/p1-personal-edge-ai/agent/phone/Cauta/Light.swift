// The smart bulb: pull the light up and down with a finger, and pick a colour.
import SwiftUI

struct Lamp: Equatable {
    var on: Bool, brightness: Double, colour: String

    init?(_ answer: Any?) {
        guard let row = answer as? [String: Any], let on = row["on"] as? Bool, let brightness = row["brightness"] as? Double, let colour = row["colour"] as? String else { return nil }
        (self.on, self.brightness, self.colour) = (on, brightness, colour)
    }
    static let colours: [(name: String, look: Color)] = [("warm white", rgb(0xFFD9A0)), ("white", rgb(0xFFF4E0)), ("cold white", rgb(0xE3EFFF)), ("red", rgb(0xFF3B30)), ("orange", rgb(0xFF8A1F)), ("yellow", rgb(0xFFD60A)),
        ("green", rgb(0x30D158)), ("turquoise", rgb(0x2EE6B8)), ("cyan", rgb(0x3FD8FF)), ("blue", rgb(0x3B5BFF)), ("purple", rgb(0x9B4DFF)), ("pink", rgb(0xFF6FB5))]
    static func look(_ name: String) -> Color { colours.first { $0.name == name }?.look ?? rgb(0xFFD9A0) }
    private static func rgb(_ n: Int) -> Color { Color(red: Double(n >> 16 & 255) / 255, green: Double(n >> 8 & 255) / 255, blue: Double(n & 255) / 255) }
}

struct LightView: View {
    @Environment(Cauta.self) private var cauta
    @Environment(\.dismiss) private var dismiss
    @State private var lamp: Lamp?
    @State private var note = ""
    @State private var sending: Task<Void, Never>?
    @State private var before: Double? // where the light was when your finger came down

    var body: some View {
        let look = Lamp.look(lamp?.colour ?? "warm white"), on = lamp?.on == true
        VStack(spacing: 26) {
            HStack {
                Text("Light").font(.grand(30))
                Spacer()
                Button { dismiss() } label: { Image(systemName: "xmark").font(.headline).frame(width: 46, height: 46).glass(Circle()) }.buttonStyle(Soft()).accessibilityLabel("Close")
            }
            Spacer(minLength: 0)
            column(look, on)
            Text(note.isEmpty ? (on ? "\(Int(lamp?.brightness ?? 0))%" : lamp == nil ? "Looking for the light" : "Off") : note).font(.grand(24)).monospacedDigit().contentTransition(.numericText()).multilineTextAlignment(.center)
            Button { change(on: !on) } label: { Label(on ? "Switch off" : "Switch on", systemImage: "power").font(.grand(19)).padding(.horizontal, 26).padding(.vertical, 16).glass(Capsule()) }.buttonStyle(Soft()).disabled(lamp == nil)
            Spacer(minLength: 0)
            LazyVGrid(columns: Array(repeating: GridItem(.flexible()), count: 6), spacing: 16) {
                ForEach(Lamp.colours, id: \.name) { colour in
                    Button { Touch.step(); change(colour: colour.name) } label: {
                        Circle().fill(colour.look.gradient).frame(width: 42, height: 42).padding(5)
                            .overlay(Circle().stroke(.primary, lineWidth: on && lamp?.colour == colour.name ? 3 : 0)).contentShape(Circle())
                    }.buttonStyle(Soft()).accessibilityLabel(colour.name)
                }
            }.disabled(lamp == nil)
        }
        .padding(24).background { ZStack { Aurora(mood: .off); RadialGradient(colors: [look.opacity(on ? 0.35 : 0), .clear], center: .center, startRadius: 20, endRadius: 420).ignoresSafeArea() } }
        .animation(.silk, value: lamp)
        .task { do { lamp = Lamp(try await cauta.pi.ask("light")) } catch { note = "The light doesn't answer." } }
    }

    private func column(_ look: Color, _ on: Bool) -> some View {
        let high = 300.0, level = on ? (lamp?.brightness ?? 0) / 100 : 0
        return ZStack(alignment: .bottom) {
            Rectangle().fill(.primary.opacity(0.08))
            Rectangle().fill(look.gradient).frame(height: high * level)
            Image(systemName: on ? "sun.max.fill" : "moon.fill").font(.system(size: 34)).foregroundStyle(level > 0.16 ? .black.opacity(0.55) : .primary.opacity(0.6)).padding(.bottom, 26)
        }
        .frame(width: 130, height: high).clipShape(RoundedRectangle(cornerRadius: 46, style: .continuous)).shadow(color: look.opacity(on ? 0.5 * level : 0), radius: 40)
        .contentShape(Rectangle())
        .gesture(DragGesture(minimumDistance: 2).onChanged { touch in
            guard let lamp else { return }
            let start = before ?? (lamp.on ? lamp.brightness : 0)
            before = start
            let new = max(1, min(100, (start - touch.translation.height / high * 100).rounded()))
            if Int(new) / 5 != Int(lamp.brightness) / 5 { Touch.step() }
            change(brightness: new)
        }.onEnded { _ in before = nil })
        .accessibilityElement().accessibilityLabel("Brightness").accessibilityValue("\(Int(lamp?.brightness ?? 0)) percent")
        .accessibilityAdjustableAction { way in change(brightness: max(1, min(100, (lamp?.brightness ?? 50) + (way == .increment ? 10 : -10)))) }
    }

    /// Shown at once; the bulb is told when your finger rests for a moment.
    private func change(on: Bool? = nil, brightness: Double? = nil, colour: String? = nil) {
        guard var new = lamp else { return }
        var wish: [String: Any] = [:]
        if let on { new.on = on; wish["on"] = on }
        if let brightness { new.on = true; new.brightness = brightness; wish["brightness"] = brightness }
        if let colour { new.on = true; new.colour = colour; wish["colour"] = colour; wish["brightness"] = new.brightness }
        lamp = new
        sending?.cancel()
        sending = Task {
            try? await Task.sleep(for: .milliseconds(brightness == nil ? 10 : 160))
            if Task.isCancelled { return }
            do { try await cauta.pi.tell("light", "PUT", wish); note = "" } catch { if !Task.isCancelled { note = "The light doesn't answer."; Touch.bad() } }
        }
    }
}
