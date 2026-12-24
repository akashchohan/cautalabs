// The side panel: every place in Cauta and every talk. Swipe from the left edge, or tap the lines at the top.
import SwiftUI

/// Where the side panel leads.
enum Spot: String, Identifiable, CaseIterable {
    case camera, room, learn, work, write, memory, light, settings
    var id: String { rawValue }
    var name: String {
        switch self { case .camera: "Camera"; case .room: "Room"; case .work: "Computer"; case .write: "Long talk"; default: rawValue.capitalized }
    }
    var icon: String {
        switch self {
        case .camera: "camera.fill"
        case .room: "web.camera.fill"
        case .learn: "graduationcap.fill"
        case .work: "desktopcomputer"
        case .write: "waveform.badge.mic"
        case .memory: "book.closed.fill"
        case .light: "lightbulb.fill"
        case .settings: "slider.horizontal.3"
        }
    }
}

/// Lays the panel over the page and lets it follow your finger.
struct Drawer<Page: View>: View {
    @Binding var open: Bool
    let go: (Spot) -> Void
    @ViewBuilder let page: Page
    @State private var drag: CGFloat = 0
    @State private var sideways: Bool? // decided once for each touch, so lists still scroll

    var body: some View {
        GeometryReader { space in
            let wide = min(space.size.width * 0.87, 400), part = max(0, min(1, (open ? 1 : 0) + drag / wide))
            ZStack(alignment: .leading) {
                page.offset(x: part * 70).allowsHitTesting(part == 0).accessibilityHidden(open)
                Color.black.opacity(0.25 * part).ignoresSafeArea().allowsHitTesting(part > 0).onTapGesture { move(false) }
                    .accessibilityHidden(!open).accessibilityLabel("Close the side panel").accessibilityAddTraits(.isButton)
                Panel(awake: part > 0, close: { move(false) }, go: { move(false); go($0) }).frame(width: wide)
                    .offset(x: (part - 1) * (wide + 30)).allowsHitTesting(open).accessibilityHidden(!open)
            }
            .simultaneousGesture(DragGesture(minimumDistance: 14).onChanged { touch in
                if sideways == nil { sideways = abs(touch.translation.width) > abs(touch.translation.height) * 1.4 && (open || touch.startLocation.x < 34) }
                if sideways == true { drag = touch.translation.width }
            }.onEnded { touch in
                let was = sideways
                sideways = nil
                guard was == true else { return }
                move((open ? wide : 0) + touch.predictedEndTranslation.width > wide / 2)
            })
        }
    }
    private func move(_ to: Bool) {
        if to != open { Touch.go() }
        withAnimation(.panel) { open = to; drag = 0 }
    }
}

private struct Panel: View {
    let awake: Bool // it is on the screen, at least a little
    let close: () -> Void
    let go: (Spot) -> Void
    @Environment(\.colorScheme) private var scheme
    @Environment(Cauta.self) private var cauta
    @State private var talks = Talks.shared
    @State private var work = Work.shared
    @State private var found: [Chat]?
    @State private var words = ""
    @State private var naming: Chat?
    @State private var name = ""
    @State private var trouble = ""
    @State private var lamp: Lamp?
    @FocusState private var searching: Bool

    var body: some View {
        VStack(spacing: 0) {
            HStack(spacing: 11) {
                Group { if awake { Ring(mood: cauta.mood, loud: cauta.loud) } else { Color.clear } }.frame(width: 44, height: 44)
                Wordmark(high: 23)
                Spacer()
                Button { close(); Task { await cauta.newChat() } } label: { Image(systemName: "square.and.pencil").font(.title3).frame(width: 48, height: 48).glass(Circle()) }.buttonStyle(Soft()).accessibilityLabel("New chat")
            }.padding(.leading, 16).padding(.trailing, 18).padding(.top, 8).padding(.bottom, 14)
            ScrollView {
                LazyVStack(alignment: .leading, spacing: 8) {
                    if !searching, words.isEmpty { places.padding(.bottom, 12).transition(.opacity) }
                    search
                    if !trouble.isEmpty { Text(trouble).font(.small).foregroundStyle(Color.soft).padding(12) }
                    ForEach(days, id: \.name) { day in
                        Text(day.name).font(.small).foregroundStyle(Color.soft).padding(.leading, 12).padding(.top, 14).accessibilityAddTraits(.isHeader)
                        ForEach(day.chats) { chat in row(chat) }
                    }
                    if found?.isEmpty == true, trouble.isEmpty { Text(words.isEmpty ? "Your talks will be here." : "Nothing found.").font(.read).foregroundStyle(Color.soft).padding(12) }
                }.padding(.horizontal, 14).padding(.bottom, 24)
            }.scrollIndicators(.hidden).scrollDismissesKeyboard(.immediately)
        }
        .background { UnevenRoundedRectangle(bottomTrailingRadius: 46, topTrailingRadius: 46, style: .continuous).fill(.ultraThinMaterial).overlay { UnevenRoundedRectangle(bottomTrailingRadius: 46, topTrailingRadius: 46, style: .continuous).strokeBorder(.primary.opacity(0.08)) }.ignoresSafeArea().shadow(color: .black.opacity(awake ? 0.18 : 0), radius: 24, x: 8) }
        .animation(.silk, value: found).animation(.silk, value: searching)
        .onChange(of: awake) { _, now in if now { Task { await look() } } else { searching = false; words = "" } }
        .task(id: words) {
            guard awake else { return }
            try? await Task.sleep(for: .milliseconds(250))
            if !Task.isCancelled { await load() }
        }
        .alert("Rename", isPresented: Binding { naming != nil } set: { if !$0 { naming = nil } }) {
            TextField("Name", text: $name)
            Button("Save") { if let chat = naming { change(chat, ["title": name]) } }
            Button("Cancel", role: .cancel) {}
        }
    }

    private var places: some View {
        VStack(spacing: 2) {
            ForEach(Spot.allCases) { place in
                Button { go(place) } label: {
                    HStack(spacing: 16) {
                        Image(systemName: place.icon).font(.system(size: 19, weight: .regular)).frame(width: 30).foregroundStyle(tint(place))
                        Text(place.name).font(.read)
                        Spacer(minLength: 0)
                        if place == .write, talks.going { Text(Talks.clock(talks.seconds)).font(.small).monospacedDigit().foregroundStyle(Color.soft) }
                        if place == .work, work.now != nil { Text("Working").font(.small).foregroundStyle(Color.accent) }
                    }.padding(.horizontal, 12).padding(.vertical, 11).contentShape(Rectangle())
                }.buttonStyle(Magnified())
            }
        }
    }
    private func tint(_ place: Spot) -> Color {
        if place == .light, let lamp, lamp.on { return scheme == .light ? lamp.tint.mix(with: .orange, by: 0.55).mix(with: .black, by: 0.2) : lamp.tint }
        return place == .write && talks.going ? .red : Color.icon
    }

    private var search: some View {
        HStack(spacing: 10) {
            Image(systemName: "magnifyingglass").foregroundStyle(Color.soft)
            TextField("Search", text: $words, prompt: Text("Search everything you said").foregroundStyle(Color.soft)).font(.cauta(.body, .regular)).focused($searching).submitLabel(.search)
            if !words.isEmpty { Button { words = "" } label: { Image(systemName: "xmark.circle.fill").foregroundStyle(Color.soft) }.buttonStyle(Soft()).accessibilityLabel("Clear") }
        }.padding(.horizontal, 16).padding(.vertical, 13).background(Color.tile, in: Capsule())
    }

    private func row(_ chat: Chat) -> some View {
        Button {
            close()
            if !chat.open { Task { await cauta.openChat(chat.id) } }
        } label: {
            VStack(alignment: .leading, spacing: 4) {
                HStack(alignment: .firstTextBaseline, spacing: 10) {
                    Text(chat.title).font(.grand(18)).lineLimit(1)
                    Spacer(minLength: 0)
                    Text(chat.time, format: Calendar.current.isDateInToday(chat.time) ? .dateTime.hour().minute() : .dateTime.day().month()).font(.cauta(.footnote, .regular)).foregroundStyle(Color.soft)
                }
                if !chat.about.isEmpty { Text(chat.about).font(.cauta(.subheadline, .regular)).foregroundStyle(Color.soft).lineLimit(1) }
            }.padding(.horizontal, 14).padding(.vertical, 12)
                .background(chat.open ? Color.tile : .clear, in: RoundedRectangle(cornerRadius: 20, style: .continuous)).contentShape(Rectangle())
        }
        .buttonStyle(Soft())
        .contextMenu {
            Button("Rename", systemImage: "pencil") { name = chat.title; naming = chat }
            Button("Hide", systemImage: "eye.slash") { change(chat, ["hidden": true]) }
        }
    }

    private var days: [(name: String, chats: [Chat])] {
        let calendar = Calendar.current
        var days: [(name: String, chats: [Chat])] = []
        for chat in found ?? [] {
            let name = calendar.isDateInToday(chat.time) ? "Today" : calendar.isDateInYesterday(chat.time) ? "Yesterday" : chat.time > .now.addingTimeInterval(-7 * 86_400) ? "This week" : chat.time.formatted(.dateTime.month(.wide).year())
            if days.last?.name == name { days[days.count - 1].chats.append(chat) } else { days.append((name, [chat])) }
        }
        return days
    }

    private func look() async {
        found = found ?? cauta.chats
        async let light = try? cauta.pi.ask("light")
        await load()
        lamp = Lamp(await light)
    }
    private func load() async {
        do {
            let chats = Chat.list(try await cauta.pi.ask("conversations", "GET", ["words": words]))
            if Task.isCancelled { return }
            found = chats
            trouble = ""
            if words.isEmpty { cauta.chats = chats }
        } catch { if !Task.isCancelled { trouble = "Your Pi doesn't answer. Is Tailscale switched on?" } }
    }
    private func change(_ chat: Chat, _ wish: [String: Any]) {
        Task {
            do { try await cauta.pi.tell("conversations/\(chat.id)", "PUT", wish) } catch { trouble = error.localizedDescription }
            await load()
            if chat.open { try? await cauta.refresh() }
        }
    }
}

struct Chat: Identifiable, Equatable {
    let id: Int
    let title: String
    let about: String
    let time: Date
    let open: Bool

    static func list(_ answer: Any) -> [Chat] {
        guard let answer = answer as? [String: Any], let rows = answer["list"] as? [[String: Any]] else { return [] }
        return rows.compactMap { row in
            guard let id = row["id"] as? Int, let title = row["title"] as? String else { return nil }
            return Chat(id: id, title: title, about: row["summary"] as? String ?? "", time: (row["touched_at"] as? String).flatMap { Reminders.time($0, world: true) } ?? .distantPast, open: id == answer["open"] as? Int)
        }
    }
}
