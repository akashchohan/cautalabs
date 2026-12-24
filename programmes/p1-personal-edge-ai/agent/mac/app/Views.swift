// The looks: moving ring, menu bar panel and setup window.
import CoreText
import SwiftUI

let mint = Color(red: 0.78, green: 1, blue: 0.9), emerald = Color(red: 0.2, green: 0.95, blue: 0.62), teal = Color(red: 0.02, green: 0.56, blue: 0.56)
let lime = Color(red: 0.55, green: 0.98, blue: 0.42), alive = Color(red: 0.2, green: 0.84, blue: 0.55)

extension Font {
    /// Apple's round letters, with an "a" like the one in Cauta's name: a circle and a stem.
    static func cauta(_ size: CGFloat, _ weight: NSFont.Weight = .regular) -> Font {
        let usual = NSFont.systemFont(ofSize: size, weight: weight)
        let roundA = [NSFontDescriptor.FeatureKey.typeIdentifier: kStylisticAlternativesType, .selectorIdentifier: kStylisticAltSevenOnSelector]
        let ours = usual.fontDescriptor.withDesign(.rounded)?.addingAttributes([.featureSettings: [roundA]])
        return Font(ours.flatMap { NSFont(descriptor: $0, size: size) } ?? usual)
    }
}

/// Real glass on macOS 26 and later, frosted material before.
struct Glass: ViewModifier {
    var corner: CGFloat = 20
    var tint: Color? = nil
    func body(content: Content) -> some View {
        let shape = RoundedRectangle(cornerRadius: corner, style: .continuous)
        if #available(macOS 26, *) {
            content.glassEffect(tint.map { .regular.tint($0) } ?? .regular, in: shape)
        } else {
            content.background(.ultraThinMaterial, in: shape).overlay(shape.strokeBorder(.white.opacity(0.14)))
        }
    }
}
extension View { func glass(_ corner: CGFloat = 20, tint: Color? = nil) -> some View { modifier(Glass(corner: corner, tint: tint)) } }

/// Three waves woven into one ring, as in Cauta's logo. It moves only while it is on, and stands still when less motion is wished.
struct Ring: View {
    var on = true
    @Environment(\.accessibilityReduceMotion) private var still
    @State private var seen = true // nothing is drawn while the window is closed or covered
    private static let colours: [[Color]] = [[emerald, teal], [lime, emerald], [.white, mint]]
    private func wave(_ number: Int, _ t: Double, _ size: CGSize) -> Path {
        var line = Path()
        let r: Double = size.width * 0.33, turn: Double = Double(number) * 2 * .pi / 3
        for step in 0...120 {
            let a: Double = Double(step) / 120 * 2 * .pi
            let slow: Double = 0.1 * sin(3 * a + turn + t * 0.9), quick: Double = 0.03 * sin(5 * a - t * 1.3)
            let far: Double = r * (1 + slow + quick)
            let spot = CGPoint(x: size.width / 2 + far * cos(a), y: size.height / 2 + far * sin(a))
            if step == 0 { line.move(to: spot) } else { line.addLine(to: spot) }
        }
        line.closeSubpath()
        return line
    }
    var body: some View {
        TimelineView(.animation(minimumInterval: 1 / 15, paused: !on || still || !seen)) { time in
            Canvas { drawing, size in
                let t: Double = on && !still ? time.date.timeIntervalSinceReferenceDate : 0
                for number in 0..<3 {
                    let line = wave(number, t, size), pair: [Color] = on ? Self.colours[number] : [.gray, .secondary]
                    let paint = GraphicsContext.Shading.linearGradient(Gradient(colors: pair), startPoint: .zero, endPoint: CGPoint(x: size.width, y: size.height))
                    if on {
                        drawing.drawLayer { layer in
                            layer.addFilter(.blur(radius: size.width * 0.05))
                            layer.stroke(line, with: paint, lineWidth: size.width * 0.05)
                        }
                    }
                    drawing.stroke(line, with: paint, lineWidth: max(1.2, size.width * 0.028))
                }
            }
        }
        .onReceive(NotificationCenter.default.publisher(for: NSApplication.didChangeOcclusionStateNotification)) { _ in seen = NSApp.occlusionState.contains(.visible) }
        .accessibilityHidden(true)
    }
}

/// Cool dark or bright light behind the glass, with a breath of the logo's colours, so the glass has something to bend.
struct Backdrop: View {
    @Environment(\.colorScheme) private var scheme
    var body: some View {
        let dark = scheme == .dark
        ZStack {
            (dark ? Color(red: 0.01, green: 0.04, blue: 0.03) : Color(red: 0.95, green: 1, blue: 0.97)).opacity(dark ? 0.66 : 0.6)
            RadialGradient(colors: [teal.opacity(dark ? 0.26 : 0.3), .clear], center: .topLeading, startRadius: 0, endRadius: 460)
            RadialGradient(colors: [emerald.opacity(dark ? 0.24 : 0.2), .clear], center: .bottomTrailing, startRadius: 0, endRadius: 560)
            RadialGradient(colors: [lime.opacity(dark ? 0.1 : 0.12), .clear], center: .init(x: 0.9, y: 0.1), startRadius: 0, endRadius: 320)
        }.ignoresSafeArea()
    }
}

/// The one thing to press: the logo's green on glass.
struct Main: ButtonStyle {
    @Environment(\.isEnabled) private var usable
    func makeBody(configuration: Configuration) -> some View {
        configuration.label.font(.cauta(13.5, .medium)).foregroundStyle(.white).padding(.horizontal, 18).padding(.vertical, 9)
            .background(LinearGradient(colors: [Color(red: 0.06, green: 0.62, blue: 0.52), Color(red: 0.13, green: 0.66, blue: 0.36)], startPoint: .topLeading, endPoint: .bottomTrailing), in: Capsule())
            .overlay(Capsule().strokeBorder(.white.opacity(0.35), lineWidth: 0.8))
            .shadow(color: emerald.opacity(usable ? 0.45 : 0), radius: 12, y: 3)
            .opacity(usable ? 1 : 0.45).scaleEffect(configuration.isPressed ? 0.96 : 1).animation(.spring(duration: 0.25), value: configuration.isPressed)
    }
}

struct Dot: View {
    var ready: Ready
    var colour: Color { switch ready { case .yes: alive; case .no: .orange; case .waiting: teal; case .unknown: .gray } }
    var body: some View { Circle().fill(colour).frame(width: 8, height: 8).shadow(color: colour.opacity(ready == .yes ? 0.9 : 0), radius: 5) }
}

struct ConnectingView: View {
    @ObservedObject var cauta = Cauta.shared
    var body: some View {
        VStack(spacing: 18) {
            Ring(on: cauta.on).frame(width: 150, height: 150)
            Text(cauta.on ? "Connecting to your Pi" : "Cauta is off").font(.cauta(19, .medium))
            Text(cauta.on ? "This takes a few seconds. If it stays here, check that the Pi is on and Tailscale is connected."
                          : "Turn it on to talk to it.").foregroundStyle(.secondary).multilineTextAlignment(.center).frame(maxWidth: 340)
            HStack {
                if !cauta.on { Button("Turn on") { cauta.turn(on: true) }.buttonStyle(Main()) }
                Button("Check the setup") { Setup.show() }
            }.controlSize(.large)
        }.padding(40).frame(maxWidth: .infinity, maxHeight: .infinity).background(Backdrop())
    }
}

// ---- Menu bar ----

struct MenuPanel: View {
    @ObservedObject var cauta = Cauta.shared
    var close: () -> Void
    private var state: String {
        if !cauta.on { return "Off" }
        if !cauta.reached { return "Connecting to the Pi" }
        return cauta.ready["microphone"] == .yes ? "On. Say “Cauta”" : "On"
    }
    var body: some View {
        VStack(spacing: 12) {
            HStack(spacing: 12) {
                Ring(on: cauta.on).frame(width: 50, height: 50)
                VStack(alignment: .leading, spacing: 2) {
                    Text("Cauta").font(.cauta(14, .medium))
                    Text(state).font(.cauta(12)).foregroundStyle(.secondary)
                }
                Spacer()
                Toggle("Cauta", isOn: Binding(get: { cauta.on }, set: { cauta.turn(on: $0) })).toggleStyle(.switch).labelsHidden().controlSize(.large).tint(alive)
            }.padding(14).glass()
            HStack(spacing: 10) {
                Tile(name: "Talk", icon: "waveform", key: "⌃⌥Space", off: !cauta.reached) { close(); PageWindow.shared.talk() }
                Tile(name: "Open", icon: "macwindow", key: "⌘O", off: false) { close(); PageWindow.shared.show() }
            }
            VStack(alignment: .leading, spacing: 9) {
                line("Your Pi", cauta.reached ? .yes : cauta.on ? .waiting : .unknown)
                line("Voice", part(.voice)); line("Hearing", part(.ears)); line("Mac control", part(.helper))
            }.padding(14).frame(maxWidth: .infinity).glass()
            HStack {
                Button("Setup and permissions…") { close(); Setup.show() }
                Spacer()
                Button("Quit completely") { cauta.leave() }
            }.buttonStyle(.plain).font(.cauta(12.5)).foregroundStyle(.secondary).padding(.horizontal, 6)
        }.padding(14).frame(width: 304).background(Backdrop())
    }
    private func part(_ which: Cauta.Part) -> Ready { cauta.running.contains(which) ? .yes : cauta.on ? .waiting : .unknown }
    private func line(_ name: String, _ ready: Ready) -> some View {
        HStack { Text(name); Spacer(); Text(ready == .yes ? "Ready" : ready == .waiting ? "Starting" : "Off").foregroundStyle(.secondary); Dot(ready: ready) }.font(.cauta(12.5))
    }
}

struct Tile: View {
    var name: String, icon: String, key: String, off: Bool, act: () -> Void
    @State private var over = false
    var body: some View {
        Button(action: act) {
            VStack(spacing: 6) {
                Image(systemName: icon).font(.title2)
                Text(name).font(.cauta(12.5, .medium))
                Text(key).font(.cauta(10.5)).foregroundStyle(.secondary)
            }.frame(maxWidth: .infinity).padding(.vertical, 12).contentShape(Rectangle())
        }
        .buttonStyle(.plain).glass(18, tint: over ? emerald.opacity(0.3) : nil).disabled(off).opacity(off ? 0.5 : 1)
        .onHover { over = $0 }.animation(.easeOut(duration: 0.15), value: over)
    }
}

// ---- Setup ----

struct Check: Identifiable {
    var id: String, icon: String, name: String, why: String, done = "Allowed", button: String, act: (@MainActor () async -> Void)?
}

struct SetupView: View {
    @ObservedObject var cauta = Cauta.shared
    @State private var walking = false

    private func ssh(_ command: String) -> String { "ssh -t '\(cauta.pi.replacingOccurrences(of: "'", with: ""))' '\(command)'" }
    private var mac: [Check] { [
        Check(id: "microphone", icon: "mic.fill", name: "Microphone", why: "So it hears you. Your voice is turned into text on this Mac.", button: "Allow") { await cauta.allowMicrophone() },
        Check(id: "accessibility", icon: "cursorarrow.motionlines", name: "Move the cursor and type", why: "Switch on “Cauta Hands” under Accessibility.", button: "Allow") { await cauta.allowHands("Privacy_Accessibility") },
        Check(id: "screen", icon: "rectangle.dashed.badge.record", name: "See the screen", why: "Switch on “Cauta Hands” under Screen Recording. Only single pictures, when needed.", button: "Allow") { await cauta.allowHands("Privacy_ScreenCapture") },
        Check(id: "apps", icon: "macwindow.on.rectangle", name: "Steer Safari, Chrome and Finder", why: "macOS asks once for each app.", button: "Allow") { await cauta.allowApps() },
        Check(id: "login", icon: "power", name: "Start when you log in", why: "Then Cauta is always there when you call it.", done: "On", button: "Turn on") { cauta.setLogin(!cauta.loginItem) },
        Check(id: "models", icon: "arrow.down.circle", name: "Voice and hearing on this Mac", why: "6.2 GB, downloaded once when Cauta is turned on.", done: "Here", button: "Download") { cauta.turn(on: true) },
    ] }
    private var pi: [Check] { [
        Check(id: "service", icon: "cpu", name: "Your Raspberry Pi", why: "Cauta's memory and thinking run there, at \(cauta.pi).", done: "Connected", button: "Try again") { await cauta.check() },
        Check(id: "camera", icon: "web.camera", name: "Camera", why: "The 4K camera on the Pi. Look and steer in the Live panel.", done: "Plugged in", button: "Try again") { await cauta.check() },
    ] }
    private var accounts: [Check] { [
        Check(id: "claude", icon: "sparkle", name: "Claude", why: "Opens Anthropic's own sign-in for your subscription.", done: "Signed in", button: "Connect") { cauta.inTerminal(ssh("~/.local/bin/claude auth login --claudeai")) },
        Check(id: "gemini", icon: "atom", name: "Google Antigravity", why: "Opens Google's own sign-in for Gemini.", done: "Signed in", button: "Connect") { cauta.inTerminal(ssh("~/.local/bin/agy login --no-browser")) },
        Check(id: "codex", icon: "chevron.left.forwardslash.chevron.right", name: "Codex", why: "Not part of Cauta yet. It needs a download on the Pi first.", done: "Installed", button: "", act: nil),
    ] }
    private var needed: [Check] { (mac + pi + accounts).filter { $0.id != "codex" } }
    private var good: Int { needed.filter { cauta.ready[$0.id] == .yes }.count }

    var body: some View {
        VStack(spacing: 0) {
            HStack(spacing: 18) {
                Ring(on: cauta.on).frame(width: 84, height: 84)
                VStack(alignment: .leading, spacing: 4) {
                    Text(good == needed.count ? "Everything is ready" : "Set up Cauta").font(.cauta(26, .medium))
                    Text(good == needed.count ? "Nothing can stop it now. Say “Cauta” and start talking." : "\(good) of \(needed.count) ready. Go through the rest once, and nothing stops it later.")
                        .foregroundStyle(.secondary)
                    ProgressView(value: Double(good), total: Double(needed.count)).tint(alive).frame(maxWidth: 320).animation(.smooth, value: good)
                }
                Spacer()
                Button { Task { walking = true; await walk(); walking = false } } label: { Text(walking ? "Waiting for you…" : "Allow all, one by one") }
                    .buttonStyle(Main()).disabled(walking || missing.isEmpty)
            }.padding(.horizontal, 28).padding(.top, 34).padding(.bottom, 18)
            ScrollView {
                VStack(alignment: .leading, spacing: 22) {
                    group("This Mac", mac); group("Your Pi", pi); group("Accounts", accounts)
                    if !cauta.problem.isEmpty { Text(cauta.problem).foregroundStyle(.orange).font(.cauta(12.5)) }
                }.padding(.horizontal, 28).padding(.bottom, 28)
            }.scrollIndicators(.never)
        }
        .frame(minWidth: 640, idealWidth: 700, minHeight: 520, idealHeight: 760)
        .background(Backdrop())
        .task { while !Task.isCancelled { await cauta.check(); try? await Task.sleep(for: .seconds(6)) } }
    }

    private var missing: [Check] { mac.filter { !["models"].contains($0.id) && cauta.ready[$0.id] != .yes } }
    /// One question after another. It waits for you at each one, up to two minutes.
    private func walk() async {
        for check in missing {
            await check.act?()
            for _ in 0..<60 where cauta.ready[check.id] != .yes {
                try? await Task.sleep(for: .seconds(2))
                await cauta.check()
            }
        }
    }

    private func group(_ name: String, _ checks: [Check]) -> some View {
        VStack(alignment: .leading, spacing: 10) {
            Text(name).font(.cauta(14, .medium)).padding(.leading, 6)
            VStack(spacing: 0) {
                ForEach(Array(checks.enumerated()), id: \.element.id) { i, check in
                    if i > 0 { Divider().opacity(0.5).padding(.leading, 58) }
                    row(check)
                }
            }.glass()
        }
    }

    private func row(_ check: Check) -> some View {
        let state = cauta.ready[check.id] ?? .unknown
        return HStack(spacing: 14) {
            Image(systemName: check.icon).font(.system(size: 17, weight: .medium)).frame(width: 34, height: 34)
                .foregroundStyle(state == .yes ? alive : .primary).background(Circle().fill(.primary.opacity(0.07)))
            VStack(alignment: .leading, spacing: 2) {
                Text(check.name).font(.cauta(13.5, .medium))
                Text(check.why).font(.cauta(12.5)).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            }
            Spacer(minLength: 12)
            if state == .yes {
                Label(check.done, systemImage: "checkmark.circle.fill").foregroundStyle(alive).font(.cauta(12.5, .medium))
            } else if let act = check.act {
                if state == .unknown && cauta.checking { ProgressView().controlSize(.small) }
                Button(check.button) { Task { await act() } }.controlSize(.regular)
            } else {
                Text("Later").foregroundStyle(.secondary).font(.cauta(12.5))
            }
        }.padding(.horizontal, 14).padding(.vertical, 11).accessibilityElement(children: .combine)
    }
}
