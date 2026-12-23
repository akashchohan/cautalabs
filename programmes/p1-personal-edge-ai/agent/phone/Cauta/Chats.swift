// Every talk you had with Cauta, on any of your devices. Tap one to go on with it.
import SwiftUI

struct Chat: Identifiable, Equatable {
    let id: Int
    var title: String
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

struct ChatsView: View {
    @Environment(Cauta.self) private var cauta
    @Environment(\.dismiss) private var dismiss
    @State private var found: [Chat]?
    @State private var words = ""
    @State private var naming: Chat?
    @State private var name = ""
    @State private var trouble = ""

    var body: some View {
        NavigationStack {
            List {
                if !trouble.isEmpty { Text(trouble).font(.read).foregroundStyle(.secondary).plain() }
                ForEach(days, id: \.name) { day in
                    Section {
                        ForEach(day.chats) { chat in
                            Button { open(chat) } label: { Row(chat: chat) }.buttonStyle(Soft()).plain()
                                .swipeActions {
                                    Button("Hide", systemImage: "eye.slash") { change(chat, ["hidden": true]) }.tint(.gray)
                                    Button("Rename", systemImage: "pencil") { name = chat.title; naming = chat }.tint(Color.brand[1])
                                }
                        }
                    } header: { Text(day.name).font(.small).foregroundStyle(.secondary) }
                }
                if found?.isEmpty == true, trouble.isEmpty { Text(words.isEmpty ? "Your talks will be here." : "Nothing found.").font(.read).foregroundStyle(.secondary).plain() }
            }
            .listStyle(.plain).scrollContentBackground(.hidden).background { Aurora(mood: .off) }
            .animation(.silk, value: found)
            .navigationTitle("Chats").navigationBarTitleDisplayMode(.inline)
            .toolbar { ToolbarItem(placement: .topBarTrailing) { Button("Close", systemImage: "xmark") { dismiss() }.tint(.primary) } }
            .searchable(text: $words, placement: .navigationBarDrawer(displayMode: .always), prompt: "Search everything you said")
            .alert("Rename", isPresented: Binding { naming != nil } set: { if !$0 { naming = nil } }) {
                TextField("Name", text: $name)
                Button("Save") { if let chat = naming { change(chat, ["title": name]) } }
                Button("Cancel", role: .cancel) {}
            }
        }
        .task(id: words) {
            if words.isEmpty { found = found ?? cauta.chats } else { try? await Task.sleep(for: .milliseconds(250)) }
            if !Task.isCancelled { await load() }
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

    private func load() async {
        do {
            let chats = Chat.list(try await cauta.pi.ask("conversations", "GET", ["words": words]))
            if Task.isCancelled { return }
            found = chats
            trouble = ""
            if words.isEmpty { cauta.chats = chats }
        } catch { if !Task.isCancelled { trouble = "Your Pi doesn't answer. Is Tailscale switched on?" } }
    }
    private func open(_ chat: Chat) {
        dismiss()
        if !chat.open { Task { await cauta.openChat(chat.id) } }
    }
    private func change(_ chat: Chat, _ wish: [String: Any]) {
        Task {
            do { try await cauta.pi.tell("conversations/\(chat.id)", "PUT", wish) } catch { trouble = error.localizedDescription }
            await load()
            if chat.open { try? await cauta.refresh() }
        }
    }
}

private struct Row: View {
    let chat: Chat
    var body: some View {
        VStack(alignment: .leading, spacing: 5) {
            HStack(alignment: .firstTextBaseline) {
                Text(chat.title).font(.grand(19)).lineLimit(1)
                Spacer(minLength: 12)
                Text(chat.time, format: Calendar.current.isDateInToday(chat.time) ? .dateTime.hour().minute() : .dateTime.day().month()).font(.small).foregroundStyle(.secondary)
            }
            if !chat.about.isEmpty { Text(chat.about).font(.system(.subheadline, design: .rounded)).foregroundStyle(.secondary).lineLimit(2) }
        }
        .padding(.horizontal, 18).padding(.vertical, 15).frame(maxWidth: .infinity, alignment: .leading)
        .background(Color.brand[1].opacity(chat.open ? 0.25 : 0), in: RoundedRectangle(cornerRadius: 24, style: .continuous))
        .glass(RoundedRectangle(cornerRadius: 24, style: .continuous))
    }
}

private extension View {
    func plain() -> some View { listRowBackground(Color.clear).listRowSeparator(.hidden).listRowInsets(EdgeInsets(top: 5, leading: 16, bottom: 5, trailing: 16)) }
}
