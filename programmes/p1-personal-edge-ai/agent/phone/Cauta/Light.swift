// The lamps: all together or one, pull the light up and down with a finger, pick a colour or a scene.
import SwiftUI

/// How one lamp shines, or all of them together.
struct Lamp: Equatable, Identifiable {
    var name = "", there = true, on: Bool, brightness: Double, colour: String, scene = "", speed = 100.0, kelvin: Double?, tint: Color
    var id: String { name }

    init?(_ answer: Any?) {
        guard let row = answer as? [String: Any], let on = row["on"] as? Bool, let brightness = row["brightness"] as? Double, let colour = row["colour"] as? String else { return nil }
        (self.on, self.brightness, self.colour) = (on, brightness, colour)
        name = row["name"] as? String ?? ""
        scene = row["scene"] as? String ?? ""
        speed = row["speed"] as? Double ?? 100
        kelvin = row["kelvin"] as? Double
        tint = (row["look"] as? String).map(Lamp.colour) ?? Lamp.look(colour)
    }
    /// A lamp that does not answer, because it is off at the wall.
    init(lost name: String) { (self.name, there, on, brightness, colour, tint) = (name, false, false, 0, "", .clear) }

    static let colours: [(name: String, look: Color)] = [("warm white", rgb(0xFFD9A0)), ("white", rgb(0xFFF4E0)), ("cold white", rgb(0xE3EFFF)), ("red", rgb(0xFF3B30)), ("orange", rgb(0xFF8A1F)), ("yellow", rgb(0xFFD60A)),
        ("green", rgb(0x30D158)), ("turquoise", rgb(0x2EE6B8)), ("cyan", rgb(0x3FD8FF)), ("blue", rgb(0x3B5BFF)), ("purple", rgb(0x9B4DFF)), ("pink", rgb(0xFF6FB5))]
    static func look(_ name: String) -> Color { colours.first { $0.name == name }?.look ?? rgb(0xFFD9A0) }
    static func colour(_ hex: String) -> Color { rgb(Int(hex.dropFirst(), radix: 16) ?? 0xFFD9A0) }
    private static func rgb(_ n: Int) -> Color { Color(red: Double(n >> 16 & 255) / 255, green: Double(n >> 8 & 255) / 255, blue: Double(n & 255) / 255) }
}

struct LightScene: Identifiable {
    let name: String, group: String, moves: Bool, together: Bool, looks: [Color]
    var id: String { name }

    static func list(_ answer: Any) -> [LightScene] {
        (answer as? [[String: Any]] ?? []).compactMap { row in
            guard let name = row["name"] as? String, let group = row["group"] as? String else { return nil }
            return LightScene(name: name, group: group, moves: row["moves"] as? Bool ?? false, together: row["together"] as? Bool ?? false, looks: (row["looks"] as? [String] ?? []).map(Lamp.colour))
        }
    }
}

struct LightView: View {
    @Environment(Cauta.self) private var cauta
    @Environment(\.dismiss) private var dismiss
    @State private var all: Lamp?
    @State private var each: [Lamp] = []
    @State private var scenes: [LightScene] = []
    @State private var only = "" // the lamp you chose; empty is all of them
    @State private var locked = false
    @State private var showsScenes = true
    @State private var note = ""
    @State private var sending: Task<Void, Never>?
    @State private var wishes: [String: Any] = [:] // chosen, but not sent yet
    @State private var turn = 0 // only the newest answer is shown
    @State private var before: Double? // where the light was when your finger came down
    @State private var own = Color.green // from the colour wheel
    @State private var renaming = "" // the lamp that gets a new name
    @State private var fresh = ""

    private var lamp: Lamp? { each.first { $0.name == only } ?? all }

    var body: some View {
        let look = lamp?.tint ?? .clear, on = lamp?.on == true
        VStack(spacing: 18) {
            HStack {
                Text("Light").font(.grand(30))
                Spacer()
                Button { change(on: !on) } label: { Image(systemName: "power").font(.headline).frame(width: 46, height: 46).foregroundStyle(on ? Color.icon : .primary).glass(Circle()) }.buttonStyle(Soft()).disabled(lamp?.there != true).accessibilityLabel(on ? "Switch off" : "Switch on")
                Button { dismiss() } label: { Image(systemName: "xmark").font(.headline).frame(width: 46, height: 46).glass(Circle()) }.buttonStyle(Soft()).accessibilityLabel("Close")
            }.padding(.horizontal, 24)
            ScrollView {
                VStack(spacing: 24) {
                    if each.count > 1 { chips }
                    if locked { Text("Your WiZ lamps obey only with your home's key. Open Light on Cauta's web page and choose the file from the WiZ app there.").font(.read).multilineTextAlignment(.center).padding(20).background(Color.tile, in: RoundedRectangle(cornerRadius: 24, style: .continuous)).padding(.horizontal, 24) }
                    column(look, on)
                    Text(words(on)).font(.grand(22)).monospacedDigit().contentTransition(.numericText()).multilineTextAlignment(.center).padding(.horizontal, 24)
                    if !scenes.isEmpty, !each.isEmpty {
                        Picker("", selection: $showsScenes) { Text("Scenes").tag(true); Text("Colours").tag(false) }.pickerStyle(.segmented).padding(.horizontal, 24)
                    }
                    Group { if showsScenes, !scenes.isEmpty, !each.isEmpty { sceneTiles } else { colours(on) } }.disabled(lamp?.there != true)
                }.padding(.bottom, 40)
            }.scrollIndicators(.hidden)
        }
        .padding(.top, 24).background { ZStack { Aurora(mood: .off); RadialGradient(colors: [look.opacity(on ? 0.35 : 0), .clear], center: .init(x: 0.5, y: 0.35), startRadius: 20, endRadius: 420).ignoresSafeArea() } }
        .animation(.silk, value: lamp)
        .task { await load(); if let list = try? await cauta.pi.ask("light/scenes") { scenes = LightScene.list(list) } }
        .alert("What do you call this lamp?", isPresented: .init { !renaming.isEmpty } set: { if !$0 { renaming = "" } }) {
            TextField("Name", text: $fresh)
            Button("Save") { [renaming, fresh] in setUp("name", ["lamp": renaming, "name": fresh]) }
            Button("Cancel", role: .cancel) {}
        }
    }

    private func words(_ on: Bool) -> String {
        guard note.isEmpty else { return note }
        guard let lamp else { return "Looking for the light" }
        if !lamp.there { return "\(lamp.name) doesn't answer. Is it on at the wall?" }
        return !on ? "Off" : lamp.scene.isEmpty ? "\(Int(lamp.brightness))%" : "\(LightView.title(lamp.scene)), \(Int(lamp.brightness))%"
    }
    private static func title(_ name: String) -> String { name.prefix(1).uppercased() + name.dropFirst() }

    private var chips: some View {
        ScrollView(.horizontal) {
            HStack(spacing: 10) {
                chip("", "All", all?.on == true ? AnyShapeStyle(AngularGradient(colors: wheel, center: .center)) : AnyShapeStyle(.clear), true)
                ForEach(each) { one in
                    chip(one.name, one.name, AnyShapeStyle(one.on ? one.tint : .clear), one.there).contextMenu {
                        Button("Blink, to see which one it is", systemImage: "light.beacon.max") { setUp("blink", ["lamp": one.name]) }
                        Button("Rename", systemImage: "pencil") { fresh = one.name; renaming = one.name }
                    }
                }
            }.padding(.horizontal, 24)
        }.scrollIndicators(.hidden)
    }
    private var wheel: [Color] { let lit = each.filter(\.on).map(\.tint); return lit + lit.prefix(1) }
    private func chip(_ name: String, _ words: String, _ fill: AnyShapeStyle, _ there: Bool) -> some View {
        Button { Touch.step(); only = name } label: {
            HStack(spacing: 9) { Circle().fill(fill).frame(width: 18, height: 18).overlay(Circle().stroke(.primary.opacity(0.25))); Text(LightView.title(words)).font(.small).lineLimit(1) }
                .padding(.horizontal, 17).padding(.vertical, 13).background(Color.tile, in: Capsule())
                .overlay(Capsule().stroke(Color.icon, lineWidth: only == name ? 2 : 0)).opacity(there ? 1 : 0.5).contentShape(Capsule())
        }.buttonStyle(Soft()).accessibilityAddTraits(only == name ? .isSelected : [])
    }

    private var sceneTiles: some View {
        VStack(alignment: .leading, spacing: 12) {
            if let lamp, lamp.on, scenes.first(where: { $0.name == lamp.scene })?.moves == true {
                HStack(spacing: 14) {
                    Image(systemName: "tortoise.fill").foregroundStyle(Color.soft)
                    Slider(value: .init { lamp.speed } set: { change(speed: $0) }, in: 10...200, step: 10).tint(Color.icon).accessibilityLabel("Speed of the scene")
                    Image(systemName: "hare.fill").foregroundStyle(Color.soft)
                }.padding(.bottom, 8)
            }
            let groups = scenes.reduce(into: [String]()) { if $0.last != $1.group { $0.append($1.group) } }
            ForEach(groups, id: \.self) { group in
                Text(group).font(.small).foregroundStyle(Color.soft).padding(.top, 8)
                LazyVGrid(columns: Array(repeating: GridItem(.flexible(), spacing: 12), count: 3), spacing: 12) {
                    ForEach(scenes.filter { $0.group == group }) { scene in
                        Button { Touch.step(); if scene.together { only = "" }; change(scene: scene) } label: { tile(scene) }.buttonStyle(Soft())
                    }
                }
            }
        }.padding(.horizontal, 24)
    }
    private func tile(_ scene: LightScene) -> some View {
        let chosen = lamp?.on == true && lamp?.scene == scene.name
        return Text(LightView.title(scene.name)).font(.small).foregroundStyle(.white).shadow(color: .black.opacity(0.7), radius: 3, y: 1).lineLimit(2).minimumScaleFactor(0.8)
            .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .bottomLeading).padding(12).frame(height: 86)
            .background { LinearGradient(colors: scene.looks, startPoint: .topLeading, endPoint: .bottomTrailing).overlay(LinearGradient(colors: [.clear, .black.opacity(0.45)], startPoint: .center, endPoint: .bottom)) }
            .clipShape(RoundedRectangle(cornerRadius: 20, style: .continuous))
            .overlay(RoundedRectangle(cornerRadius: 20, style: .continuous).stroke(Color.icon, lineWidth: chosen ? 3.5 : 0)).accessibilityAddTraits(chosen ? .isSelected : [])
    }

    private func colours(_ on: Bool) -> some View {
        VStack(spacing: 26) {
            LazyVGrid(columns: Array(repeating: GridItem(.flexible()), count: 6), spacing: 16) {
                ForEach(Lamp.colours, id: \.name) { colour in
                    Button { Touch.step(); change(colour: colour.name, tint: colour.look) } label: {
                        Circle().fill(colour.look.gradient).frame(width: 42, height: 42).padding(5)
                            .overlay(Circle().stroke(.primary, lineWidth: on && lamp?.colour == colour.name ? 3 : 0)).contentShape(Circle())
                    }.buttonStyle(Soft()).accessibilityLabel(colour.name)
                }
            }
            if !each.isEmpty {
                VStack(spacing: 8) {
                    Slider(value: .init { lamp?.kelvin ?? 2700 } set: { change(colour: "\(Int($0))K", kelvin: $0) }, in: 2200...6500, step: 100).tint(.clear).accessibilityLabel("Warm to cold")
                        .background(LinearGradient(colors: [0xFFB866, 0xFFD9A0, 0xFFF4E0, 0xDBE9FF].map { Lamp.colour(String(format: "#%06X", $0)) }, startPoint: .leading, endPoint: .trailing).frame(height: 12).clipShape(Capsule()))
                    HStack { Text("Warm"); Spacer(); Text("Cold") }.font(.small).foregroundStyle(Color.soft)
                }
                ColorPicker("Any colour", selection: $own, supportsOpacity: false).font(.read).padding(.horizontal, 18).padding(.vertical, 13).background(Color.tile, in: RoundedRectangle(cornerRadius: 22, style: .continuous))
                    .onChange(of: own) { _, new in change(colour: LightView.hex(new), tint: new) }
            }
        }.padding(.horizontal, 24)
    }
    private static func hex(_ colour: Color) -> String {
        var (red, green, blue): (CGFloat, CGFloat, CGFloat) = (0, 0, 0)
        UIColor(colour).getRed(&red, green: &green, blue: &blue, alpha: nil)
        return "#" + [red, green, blue].map { String(format: "%02x", Int(min(1, max(0, $0)) * 255)) }.joined()
    }

    private func column(_ look: Color, _ on: Bool) -> some View {
        let high = 250.0, level = on ? (lamp?.brightness ?? 0) / 100 : 0
        return ZStack(alignment: .bottom) {
            Rectangle().fill(.primary.opacity(0.08))
            Rectangle().fill(look.gradient).frame(height: high * level)
            Image(systemName: on ? "sun.max.fill" : "moon.fill").font(.system(size: 34)).foregroundStyle(level > 0.16 ? .black.opacity(0.55) : .primary.opacity(0.6)).padding(.bottom, 26)
        }
        .frame(width: 130, height: high).clipShape(RoundedRectangle(cornerRadius: 46, style: .continuous)).shadow(color: look.opacity(on ? 0.5 * level : 0), radius: 40)
        .contentShape(Rectangle())
        .highPriorityGesture(DragGesture(minimumDistance: 2).onChanged { touch in
            guard let lamp, lamp.there else { return }
            let start = before ?? (lamp.on ? lamp.brightness : 0)
            before = start
            let new = max(1, min(100, (start - touch.translation.height / high * 100).rounded()))
            if Int(new) / 5 != Int(lamp.brightness) / 5 { Touch.step() }
            change(brightness: new)
        }.onEnded { _ in before = nil })
        .accessibilityElement().accessibilityLabel("Brightness").accessibilityValue("\(Int(lamp?.brightness ?? 0)) percent")
        .accessibilityAdjustableAction { way in change(brightness: max(1, min(100, (lamp?.brightness ?? 50) + (way == .increment ? 10 : -10)))) }
    }

    private func load() async {
        do { show(try await cauta.pi.ask("light")); note = "" } catch { if all == nil { note = "The light doesn't answer." } }
    }
    private func show(_ answer: Any) {
        guard let row = answer as? [String: Any], let new = Lamp(row) else { return }
        all = new
        each = (row["lamps"] as? [[String: Any]] ?? []).map { Lamp($0) ?? Lamp(lost: $0["name"] as? String ?? "") }
        locked = row["locked"] as? Bool ?? false
        if !each.contains(where: { $0.name == only }) { only = "" }
    }

    /// Shown at once; the lamps are told when your finger rests for a moment, and then say how they shine.
    private func change(on: Bool? = nil, brightness: Double? = nil, colour: String? = nil, tint: Color? = nil, kelvin: Double? = nil, scene: LightScene? = nil, speed: Double? = nil) {
        guard var whole = all else { return }
        let which = only.isEmpty ? [:] : ["lamp": only], slides = brightness != nil || speed != nil || kelvin != nil || tint != nil && scene == nil
        var wish: [String: Any] = which
        if wishes["lamp"] as? String == which["lamp"] { sending?.cancel(); wish.merge(wishes) { $1 } } // a colour and then the brightness: both count
        if let on { wish = which; wish["on"] = on } else { wish["on"] = nil }
        if let brightness { wish["brightness"] = brightness }
        if let colour { wish["colour"] = colour; wish["scene"] = nil }
        if let scene { wish["scene"] = scene.name; wish["colour"] = nil }
        if let speed { wish["speed"] = speed }
        func apply(_ lamp: inout Lamp) {
            lamp.on = on ?? true
            if let brightness { lamp.brightness = brightness }
            if let colour { (lamp.colour, lamp.scene, lamp.kelvin) = (colour, "", kelvin); if let tint { lamp.tint = tint } }
            if let scene { (lamp.scene, lamp.colour, lamp.kelvin) = (scene.name, "", nil); if let first = scene.looks.first { lamp.tint = first } }
            if let speed { lamp.speed = speed }
        }
        if only.isEmpty { apply(&whole); all = whole }
        for place in each.indices where each[place].there && (only.isEmpty || each[place].name == only) { apply(&each[place]) }
        wishes = wish
        turn += 1
        sending = Task { [turn] in
            try? await Task.sleep(for: .milliseconds(slides ? 160 : 10))
            if Task.isCancelled { return }
            wishes = [:]
            sending = nil // on its way now, so nothing stops it any more
            do {
                let now = try await cauta.pi.send("light", "PUT", wish)
                if turn == self.turn { note = ""; if before == nil { show(now) } }
            } catch { if turn == self.turn { note = error.localizedDescription; Touch.bad() } }
        }
    }
    private func setUp(_ what: String, _ wish: [String: Any]) {
        Task {
            do { try await cauta.pi.send("light/\(what)", "POST", wish); note = ""; if what == "name" { only = ""; await load() } } catch { note = error.localizedDescription; Touch.bad() }
        }
    }
}
