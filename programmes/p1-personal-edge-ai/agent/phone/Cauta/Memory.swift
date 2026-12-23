// What Cauta knows about you, kept on your Pi. Read it, correct it, or remove it.
import SwiftUI

struct Note: Identifiable, Hashable {
    let id: String // the file's name on the Pi
    let changed: Date
    var folder: String { id.contains("/") ? String(id.split(separator: "/")[0]) : "" }
    var name: String {
        let last = id.split(separator: "/").last.map(String.init) ?? id
        let plain = last.replacingOccurrences(of: ".md", with: "")
        if let day = try? Date(plain, strategy: .iso8601.year().month().day()) { return day.formatted(.dateTime.weekday(.wide).day().month(.wide)) }
        return plain.replacingOccurrences(of: "-", with: " ").replacingOccurrences(of: "_", with: " ").prefix(1).uppercased() + plain.replacingOccurrences(of: "-", with: " ").replacingOccurrences(of: "_", with: " ").dropFirst()
    }
    /// Cauta writes these itself, from what happened that day.
    var fixed: Bool { ["days", "diary"].contains(folder) }
}

struct MemoryView: View {
    @Environment(Cauta.self) private var cauta
    @Environment(\.dismiss) private var dismiss
    @State private var notes: [Note]?
    @State private var trouble = ""

    var body: some View {
        NavigationStack {
            List {
                if !trouble.isEmpty { Text(trouble).font(.read).listRowBackground(Color.clear) }
                ForEach(folders, id: \.name) { folder in
                    Section {
                        ForEach(folder.notes) { note in
                            NavigationLink(value: note) {
                                HStack { Text(note.name).font(.read).lineLimit(1); Spacer(); Text(note.changed, format: .relative(presentation: .named)).font(.cauta(.footnote, .regular)).foregroundStyle(Color.soft) }.padding(.vertical, 6)
                            }
                        }
                    } header: { Text(folder.name).font(.small) }.listRowBackground(Color.primary.opacity(0.06))
                }
                if notes?.isEmpty == true { Text("Nothing yet. Say “remember that…” and it will be here.").font(.read).listRowBackground(Color.clear) }
            }
            .scrollContentBackground(.hidden).background { Aurora(mood: .off) }
            .navigationTitle("Memory").navigationBarTitleDisplayMode(.inline)
            .toolbar { ToolbarItem(placement: .topBarTrailing) { Button("Close", systemImage: "xmark") { Touch.tap(); dismiss() }.tint(.primary) } }
            .navigationDestination(for: Note.self) { NoteView(note: $0).environment(cauta) }
            .task { await load() }.refreshable { await load() }
        }
    }
    private var folders: [(name: String, notes: [Note])] {
        let names = ["": "What Cauta knows", "days": "Your talks, day by day", "diary": "Your diary"]
        return Dictionary(grouping: notes ?? [], by: \.folder).sorted { ($0.key.isEmpty ? "" : $0.key) < ($1.key.isEmpty ? "" : $1.key) }
            .map { (names[$0.key] ?? $0.key.capitalized, $0.value.sorted { $0.fixed ? $0.id > $1.id : $0.id < $1.id }) }
    }
    private func load() async {
        do {
            let rows = try await cauta.pi.ask("memory") as? [[String: Any]] ?? []
            notes = rows.compactMap { row in (row["name"] as? String).map { Note(id: $0, changed: Date(timeIntervalSince1970: row["changed"] as? Double ?? 0)) } }
            trouble = ""
        } catch { trouble = error is Problem ? error.localizedDescription : "Your Pi doesn't answer. Is Tailscale switched on?" }
    }
}

private struct NoteView: View {
    let note: Note
    @Environment(Cauta.self) private var cauta
    @Environment(\.dismiss) private var dismiss
    @State private var text: String?
    @State private var draft = ""
    @State private var writing = false
    @State private var removing = false
    @State private var trouble = ""

    var body: some View {
        Group {
            if writing { TextEditor(text: $draft).font(.read).scrollContentBackground(.hidden).padding(.horizontal, 16) } else {
                ScrollView {
                    VStack(alignment: .leading, spacing: 14) {
                        if !trouble.isEmpty { Text(trouble).font(.read).foregroundStyle(.orange) }
                        Prose(text: text ?? "", writing: false)
                    }.padding(22).frame(maxWidth: .infinity, alignment: .leading)
                }
            }
        }
        .background { Aurora(mood: .off) }.navigationTitle(note.name).navigationBarTitleDisplayMode(.inline)
        .toolbar {
            if !note.fixed, text != nil {
                if writing { Button("Save") { save() }.font(.grand(17)) } else {
                    Button("Edit", systemImage: "pencil") { Touch.tap(); draft = text ?? ""; writing = true }
                    Button("Remove", systemImage: "trash") { Touch.ask(); removing = true }
                }
            }
        }
        .confirmationDialog("Remove “\(note.name)” from the memory?", isPresented: $removing, titleVisibility: .visible) { Button("Remove", role: .destructive) { remove() } }
        .task { do { text = try await cauta.pi.words(of: note.id) } catch { trouble = "I couldn't open it." } }
    }
    private func save() {
        Task { do { try await cauta.pi.keep(draft, in: note.id); text = draft; writing = false; trouble = ""; Touch.good() } catch { trouble = "I couldn't save it."; writing = false; Touch.bad() } }
    }
    private func remove() {
        Task { do { try await cauta.pi.ask("memory/file", "DELETE", ["name": note.id]); Touch.good(); dismiss() } catch { trouble = "I couldn't remove it."; Touch.bad() } }
    }
}
