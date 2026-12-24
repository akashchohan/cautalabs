// A long talk, such as a meeting. Every second is written into a file on this phone first, so it needs no network and
// loses nothing. The Pi gets it live or later, writes down who said what in English, and gives text and sound to the Mac.
// The phone lets go of its file only when the Pi has all of it.
import SwiftUI

struct Said: Identifiable, Equatable {
    let id: Double
    let who: String
    let words: String
    let original: String // empty if it was English
    init?(_ line: [String: Any]) {
        guard let said = line["said"] as? String, let at = line["at"] as? Double else { return nil }
        (id, who) = (at, line["who"] as? String ?? "")
        words = line["english"] as? String ?? said
        original = line["english"] == nil ? "" : said
    }
}

/// What is kept beside the sound.
private struct TalkFile: Codable { var name: String, marks: [Double] = [], finished = false }

@MainActor @Observable
final class Talks {
    static let shared = Talks()

    private(set) var name = "" // of the talk that is written down now; empty: none
    private(set) var seconds = 0.0
    private(set) var loud: Float = 0
    private(set) var lines: [Said] = []
    private(set) var partial = ""
    private(set) var marks = 0
    private(set) var online = false
    private(set) var paused = false
    private(set) var waiting: [String] = [] // finished, but the Pi has not all of them yet
    var sent: [String] = [] // the Pi has all of it and still writes it down
    var note = "" // what happened last, in a sentence
    var going: Bool { !name.isEmpty }
    /// How good the sound of a whole hour is: 115 MB on this phone, about 15 MB on the Mac.
    @ObservationIgnored private let sound = Sound()
    @ObservationIgnored private var starting = false
    @ObservationIgnored private var writer: Writer?
    @ObservationIgnored private var sending: Task<Void, Never>?
    @ObservationIgnored private var began = Date.now
    @ObservationIgnored fileprivate static let folder: URL = {
        var folder = URL.applicationSupportDirectory.appending(path: "Talks")
        try? FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true, attributes: [.protectionKey: FileProtectionType.completeUntilFirstUserAuthentication])
        var out = URLResourceValues(); out.isExcludedFromBackup = true // it is private, big, and soon on the Mac
        try? folder.setResourceValues(out)
        return folder
    }()

    private init() {
        for var kept in Talks.all where !kept.finished { kept.finished = true; kept.save() } // iOS stopped the app in the middle
        waiting = Talks.all.map(\.name)
        NotificationCenter.default.addObserver(forName: .endTalk, object: nil, queue: .main) { _ in MainActor.assumeIsolated { if Talks.shared.going { Talks.shared.end() } } }
    }
    private static var all: [TalkFile] {
        ((try? FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: nil)) ?? []).filter { $0.pathExtension == "json" }
            .compactMap { try? JSONDecoder().decode(TalkFile.self, from: Data(contentsOf: $0)) }.sorted { $0.name < $1.name }
    }

    func begin() async {
        guard !going, !starting else { return }
        starting = true
        defer { starting = false }
        guard await Sound.allowed() else { note = "Allow the microphone in Settings > Apps > Cauta"; return }
        if Cauta.shared.listens { Cauta.shared.endTalk() } // one of them at a time
        let when = DateFormatter()
        when.locale = Locale(identifier: "en_GB_POSIX"); when.dateFormat = "yyyy-MM-dd HH.mm.ss"
        let kept = TalkFile(name: when.string(from: .now))
        guard let new = Writer(file: kept.sound) else { note = "This phone has no room for it"; return }
        kept.save()
        writer = new
        sound.onPiece = { [weak self] piece, loud in
            new.add(piece)
            Task { @MainActor in self?.heard(loud, new.size) }
        }
        sound.onPause = { [weak self] on in Task { @MainActor in self?.paused = on } }
        do { try await sound.start(calm: true) } catch { note = "The microphone didn't start: \(error.localizedDescription)"; kept.remove(); return }
        (lines, partial, marks, seconds, paused, note, began) = ([], "", 0, 0, false, "", .now)
        name = kept.name
        Live.shared.begin("listening", "Writing down")
        send()
    }

    private func heard(_ now: Float, _ size: Int) {
        guard going else { return }
        loud = max(now, loud * 0.85)
        let before = Int(seconds)
        seconds = Double(size) / 32_000
        if Int(seconds) != before, before % 5 == 0 || lines.isEmpty { show() }
    }
    private func show() { Live.shared.show("listening", "Writing down  \(Talks.clock(seconds))", partial.isEmpty ? lines.last?.words ?? "" : partial) }

    func mark() {
        guard var kept = Talks.all.first(where: { $0.name == name }) else { return }
        kept.marks.append((seconds * 10).rounded() / 10)
        kept.save()
        marks += 1
    }

    func end() {
        guard going else { return }
        sound.stop()
        writer?.close()
        writer = nil
        if var kept = Talks.all.first(where: { $0.name == name }) { kept.finished = true; kept.save() }
        waiting.append(name)
        note = online ? "Saved. Your Mac gets the text and the sound." : "Saved on this phone. It goes to your Mac when there is a network."
        (name, loud, partial) = ("", 0, "")
        Live.shared.end()
        send()
        if UIApplication.shared.applicationState == .active { Task { try? await Task.sleep(for: .seconds(1)); await Cauta.shared.waitForName() } }
    }

    static func clock(_ seconds: Double) -> String { Duration.seconds(seconds).formatted(seconds >= 3600 ? .time(pattern: .hourMinuteSecond) : .time(pattern: .minuteSecond(padMinuteToLength: 2))) }

    // MARK: To the Pi

    /// The running talk first, then the ones that wait. Also called when the app opens.
    func send() {
        guard sending == nil, going || !waiting.isEmpty, Cauta.shared.signedIn else { return }
        sending = Task {
            let more = UIApplication.shared.beginBackgroundTask() // a little longer, if the phone goes into a pocket
            var rest = 1.0
            while going || !waiting.isEmpty, !Task.isCancelled {
                let next = going ? name : waiting[0]
                do { try await send(next); rest = 1 } catch { online = false; try? await Task.sleep(for: .seconds(rest)); rest = min(rest * 2, going ? 4 : 30) }
            }
            UIApplication.shared.endBackgroundTask(more)
            sending = nil
        }
    }

    private func send(_ one: String) async throws {
        guard var kept = Talks.all.first(where: { $0.name == one }) else { waiting.removeAll { $0 == one }; return }
        let line = Cauta.shared.pi.talk()
        line.maximumMessageSize = 1 << 20
        line.resume()
        let place = Place()
        let hearing = Task { // what the Pi says
            while true {
                guard case .string(let text) = try await line.receive(), let news = try? JSONSerialization.jsonObject(with: Data(text.utf8)) as? [String: Any] else { continue }
                if news["whole"] != nil { return }
                if let have = news["have"] as? Int { place.at = have; if one == name { online = true; if lines.isEmpty { lines = (news["lines"] as? [[String: Any]] ?? []).compactMap(Said.init) } } }
                guard one == name else { continue }
                if let new = (news["line"] as? [String: Any]).flatMap(Said.init) { lines.append(new); partial = ""; show() }
                if let words = news["partial"] as? String { partial = words; show() }
                if let words = news["warning"] as? String { note = words }
            }
        }
        defer { hearing.cancel(); line.cancel(with: .goingAway, reason: nil) }
        try await line.send(.string(Talks.json(["name": one])))
        let file = try FileHandle(forReadingFrom: kept.sound)
        defer { try? file.close() }
        var told = 0, asked = -1, late = 0
        while place.at == nil { try await Task.sleep(for: .milliseconds(50)); late += 1; if late > 200 { throw Problem(words: "The Pi does not answer") } }
        while true {
            if going, one != name { throw Problem(words: "The talk of now goes first") }
            kept = Talks.all.first { $0.name == one } ?? kept
            while told < kept.marks.count { try await line.send(.string(Talks.json(["mark": kept.marks[told]]))); told += 1 }
            let at = place.at ?? 0
            try file.seek(toOffset: UInt64(at))
            if let piece = try file.read(upToCount: 32_000), !piece.isEmpty {
                try await line.send(.data(piece)) // waits until it has gone out, so a slow network is not flooded
                if place.at == at { place.at = at + piece.count }
                if piece.count == 32_000 { continue }
            } else if kept.finished, asked != at {
                asked = at
                try await line.send(.string(Talks.json(["stop": at])))
                try await Talks.limit(20) { try await hearing.value }
                kept.remove()
                sent.append(one)
                waiting.removeAll { $0 == one }
                if waiting.isEmpty, !going { note = "" }
                return
            }
            try await Task.sleep(for: .milliseconds(250))
            if line.closeCode != .invalid { throw Problem(words: "The line closed") }
        }
    }
    private final class Place { var at: Int? }
    private static func json(_ what: [String: Any]) -> String { String(decoding: (try? JSONSerialization.data(withJSONObject: what)) ?? Data(), as: UTF8.self) }
    private static func limit(_ seconds: Double, _ act: @escaping @Sendable () async throws -> Void) async throws {
        try await withThrowingTaskGroup(of: Void.self) { group in
            group.addTask { try await act() }
            group.addTask { try await Task.sleep(for: .seconds(seconds)); throw Problem(words: "The Pi does not answer") }
            try await group.next()
            group.cancelAll()
        }
    }
}

private extension TalkFile {
    var sound: URL { Talks.folder.appending(path: "\(name).pcm") }
    private var facts: URL { Talks.folder.appending(path: "\(name).json") }
    func save() { try? JSONEncoder().encode(self).write(to: facts, options: [.atomic, .completeFileProtectionUntilFirstUserAuthentication]) }
    func remove() { try? FileManager.default.removeItem(at: sound); try? FileManager.default.removeItem(at: facts) }
}

/// Writes on the sound thread, so nothing waits for the screen or the network.
private final class Writer: @unchecked Sendable {
    private let file: FileHandle
    private let lock = NSLock()
    private var count = 0
    private var open = true
    init?(file url: URL) {
        FileManager.default.createFile(atPath: url.path, contents: nil, attributes: [.protectionKey: FileProtectionType.completeUntilFirstUserAuthentication])
        guard let file = try? FileHandle(forWritingTo: url) else { return nil }
        self.file = file
    }
    var size: Int { lock.withLock { count } }
    func add(_ piece: Data) { lock.withLock { if open, (try? file.write(contentsOf: piece)) != nil { count += piece.count } } }
    func close() { lock.withLock { open = false; try? file.close() } }
}

// MARK: The page

struct TalksView: View {
    @State private var talks = Talks.shared
    @Environment(Cauta.self) private var cauta
    @Environment(\.dismiss) private var dismiss
    @State private var old: [String]?
    @State private var reading: Page?
    private struct Page: Identifiable { let id: String; let words: String }

    var body: some View {
        NavigationStack {
            ZStack {
                Aurora(mood: talks.going ? .listening : .off)
                if talks.going { now } else { start }
            }
            .animation(.silk, value: talks.going)
            .navigationTitle(talks.going ? "" : "Long talks").navigationBarTitleDisplayMode(.inline)
            .toolbar { ToolbarItem(placement: .topBarTrailing) { Button("Close", systemImage: talks.going ? "chevron.down" : "xmark") { dismiss() }.tint(.primary) } }
        }
        .task(id: talks.waiting) {
            talks.send(); await load()
            while !talks.sent.isEmpty, (try? await Task.sleep(for: .seconds(2))) != nil { await load() }
        }
        .sheet(item: $reading) { page in
            NavigationStack {
                ScrollView { Text(tidy(page.words)).font(.read).lineSpacing(6).textSelection(.enabled).frame(maxWidth: .infinity, alignment: .leading).padding(22) }
                    .background { Aurora() }.navigationTitle(day(page.id)).navigationBarTitleDisplayMode(.inline)
                    .toolbar { ToolbarItem(placement: .topBarTrailing) { ShareLink(item: page.words) } }
            }.presentationCornerRadius(34)
        }
    }

    private var now: some View {
        VStack(spacing: 0) {
            VStack(spacing: 8) {
                Ring(mood: .listening, loud: talks.loud).frame(width: 120, height: 120)
                Text(Talks.clock(talks.seconds)).font(.grand(52)).monospacedDigit().contentTransition(.numericText())
                Label(status, systemImage: talks.paused ? "pause.circle" : talks.online ? "checkmark.icloud" : "iphone").font(.small).foregroundStyle(Color.soft).multilineTextAlignment(.center)
            }.padding(.horizontal, 24)
            ScrollView {
                LazyVStack(alignment: .leading, spacing: 18) {
                    if talks.lines.isEmpty, talks.partial.isEmpty { Text("What is said appears here in English, whoever speaks.\nTell the others that you record.").font(.read).foregroundStyle(Color.soft).multilineTextAlignment(.center).frame(maxWidth: .infinity).padding(.top, 30) }
                    let lines = talks.lines
                    ForEach(Array(lines.enumerated()), id: \.offset) { number, line in
                        VStack(alignment: .leading, spacing: 4) {
                            if number == 0 || lines[number - 1].who != line.who { Text(line.who).font(.small).foregroundStyle(Color.brand[1]) }
                            Text(line.words).font(.read)
                            if !line.original.isEmpty { Text(line.original).font(.cauta(.callout, .regular)).foregroundStyle(Color.soft) }
                        }.transition(.opacity.combined(with: .move(edge: .bottom)))
                    }
                    if !talks.partial.isEmpty { Text(talks.partial).font(.read).foregroundStyle(Color.soft) }
                }.padding(22).animation(.silk, value: talks.lines)
            }.defaultScrollAnchor(.bottom).padding(.top, 14)
                .mask { VStack(spacing: 0) { LinearGradient(colors: [.clear, .black], startPoint: .top, endPoint: .bottom).frame(height: 40); Color.black } }
            HStack(spacing: 34) {
                button(talks.marks > 0 ? "star.fill" : "star", talks.marks > 0 ? "\(talks.marks) marked" : "Mark", .primary) { talks.mark(); Touch.go() }
                button("stop.fill", "Stop and save", .red) { talks.end() }
            }.padding(.bottom, 14).padding(.top, 8)
        }
    }
    private var status: String { talks.paused ? "Paused: another app uses the microphone" : talks.online ? (talks.note.isEmpty ? "Live, and saved on this phone" : talks.note) : "No line to your Pi. Everything is safe on this phone." }

    private var start: some View {
        ScrollView {
            VStack(spacing: 20) {
                Button { Task { await talks.begin() } } label: {
                    VStack(spacing: 14) {
                        Ring(mood: .waiting).frame(width: 150, height: 150)
                        Text("Write a talk down").font(.grand(26))
                        Text("Who said what, translated into English, with the sound. It works without a network and with the phone locked.").font(.read).foregroundStyle(Color.soft).multilineTextAlignment(.center)
                    }.padding(26).frame(maxWidth: .infinity).glass(RoundedRectangle(cornerRadius: 34, style: .continuous))
                }.buttonStyle(Soft())
                if !talks.note.isEmpty { Text(talks.note).font(.small).foregroundStyle(Color.soft).multilineTextAlignment(.center) }
                ForEach(talks.waiting, id: \.self) { name in row(name, "Safe on this phone, waits for the network", "iphone") {} }
                ForEach(talks.sent, id: \.self) { name in row(name, "Your Pi has it and writes it down", "waveform") {} }
                ForEach(old ?? [], id: \.self) { name in row(name, "Tap to read", "text.quote") { Task { if let words = try? await cauta.pi.words(of: "files/Talk \(name).md") { reading = Page(id: name, words: words) } } } }
                if old?.isEmpty == false { Text("Text and sound are also put on your Mac, in the folder Cauta, Talks.").font(.small).foregroundStyle(Color.soft).multilineTextAlignment(.center) }
            }.padding(20).animation(.silk, value: talks.waiting).animation(.silk, value: talks.sent).animation(.silk, value: old)
        }
    }

    private func row(_ name: String, _ about: String, _ icon: String, _ act: @escaping () -> Void) -> some View {
        Button(action: act) {
            HStack(spacing: 14) {
                Image(systemName: icon).font(.title3).contentTransition(.symbolEffect(.replace)).foregroundStyle(Color.brand[1]).frame(width: 30)
                VStack(alignment: .leading, spacing: 3) { Text(day(name)).font(.read); Text(about).font(.cauta(.footnote, .regular)).foregroundStyle(Color.soft) }
                Spacer(minLength: 0)
            }.padding(18).glass(RoundedRectangle(cornerRadius: 24, style: .continuous))
        }.buttonStyle(Soft())
    }
    private func button(_ icon: String, _ name: String, _ colour: Color, _ act: @escaping () -> Void) -> some View {
        Button(action: act) { VStack(spacing: 8) { Image(systemName: icon).font(.system(size: 26, weight: .semibold)).foregroundStyle(colour).frame(width: 76, height: 76).glass(Circle()); Text(name).font(.small) } }.buttonStyle(Soft())
    }
    private func load() async {
        guard let files = try? await cauta.pi.ask("memory") as? [[String: Any]] else { return }
        old = files.compactMap { $0["name"] as? String }.filter { $0.hasPrefix("files/Talk 20") }.map { String($0.dropFirst(11).dropLast(3)) }.sorted(by: >)
        talks.sent.removeAll { (old ?? []).contains($0) }
    }
    private func day(_ name: String) -> String {
        let parts = name.split(separator: " "), when = parts.first.flatMap { try? Date(String($0), strategy: .iso8601.year().month().day()) }
        return "\(when?.formatted(.dateTime.weekday(.wide).day().month(.wide)) ?? name), \(parts.last?.prefix(5).replacingOccurrences(of: ".", with: ":") ?? "")"
    }
    private func tidy(_ text: String) -> AttributedString { (try? AttributedString(markdown: text.replacing(#/(?m)^# .*\n/#, with: "").replacing(#/(?m)^>[ ]/#, with: ""), options: .init(interpretedSyntax: .inlineOnlyPreservingWhitespace))) ?? AttributedString(text) }
}
