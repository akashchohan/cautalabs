// What Cauta does on its own computer: every step while it happens, and the results, which stay on this phone too, so you
// can read them on a train without a network.
import QuickLook
import SwiftUI

struct Job: Codable, Identifiable, Equatable {
    let id: Int
    var title: String
    var state: String // waiting, working, asks, done, failed or stopped
    var doing: String
    var steps: Int
    var result: String?
    var began: String?
    var ended: String?
    var log: [[String]]?
    var `private`: Int? // it read files from the Mac
    var screen: Bool? // it left a picture of its screen

    var busy: Bool { state == "working" || state == "asks" }
    var way: [String] { (log ?? []).compactMap(\.last) }
    var start: Date? { began.flatMap { Reminders.time($0) } }
    var end: Date? { ended.flatMap { Reminders.time($0) } }
    var short: String { (result ?? "").components(separatedBy: "\n---").first?.trimmingCharacters(in: .whitespacesAndNewlines) ?? "" }
    /// What it handed over: name and place on your Pi.
    var files: [(name: String, path: String)] {
        (result ?? "").matches(of: /\[([^\]\n]+)\]\((\/own\/file\/\d+\/[^\s)]+)\)/).map { ("\($0.output.1)", "\($0.output.2)") }
    }
}

@MainActor @Observable
final class Work {
    static let shared = Work()
    private(set) var jobs: [Job] = []
    private(set) var since: Date? // how old this list is
    private(set) var here = false // it came from the Pi just now
    var file: URL? // a result that is open
    var trouble = ""
    /// What it works on this minute.
    var now: Job? { here ? jobs.first(where: \.busy) : nil }
    @ObservationIgnored private let kept = URL.applicationSupportDirectory.appending(path: "work.json")

    private init() {
        guard let data = try? Data(contentsOf: kept), let old = try? JSONDecoder().decode([Job].self, from: data) else { return }
        jobs = old
        since = (try? FileManager.default.attributesOfItem(atPath: kept.path))?[.modificationDate] as? Date
    }

    func load(_ pi: Pi) async {
        do {
            let list = try JSONDecoder().decode([Job].self, from: JSONSerialization.data(withJSONObject: try await pi.ask("own/jobs")))
            if list != jobs { jobs = list; keep() }
            (since, here) = (.now, true)
        } catch { if !(error is CancellationError) { here = false } }
    }

    /// One step, sent by the Pi the moment it happens.
    func heard(_ news: [String: Any]) {
        guard let id = news["id"] as? Int, let state = news["state"] as? String else { return }
        let doing = news["doing"] as? String ?? ""
        if let at = jobs.firstIndex(where: { $0.id == id }) {
            if !doing.isEmpty, doing != jobs[at].doing { jobs[at].log = Array(((jobs[at].log ?? []) + [["", doing]]).suffix(60)) }
            (jobs[at].state, jobs[at].doing, jobs[at].steps) = (state, doing, news["steps"] as? Int ?? jobs[at].steps)
        } else { jobs.insert(Job(id: id, title: news["title"] as? String ?? "", state: state, doing: doing, steps: 0), at: 0) }
        here = true
        if !["working", "asks"].contains(state) { Task { await load(Cauta.shared.pi) } } // over: fetch the result
    }

    func give(_ task: String) async { await tell("own/jobs", ["text": task]) }
    func stop(_ job: Job) async { await tell("own/jobs/\(job.id)/stop", [:]) }
    func answer(_ job: Job, _ words: String) async { await tell("own/jobs/\(job.id)/answer", ["text": words]) }
    private func tell(_ path: String, _ words: [String: Any]) async {
        do { try await Cauta.shared.pi.send(path, "POST", words); trouble = ""; Touch.good() } catch { trouble = error is Problem ? error.localizedDescription : "Your Pi doesn't answer. Is Tailscale switched on?"; Touch.bad() }
        await load(Cauta.shared.pi)
    }

    /// Fetched once, then it opens without a network as well.
    func open(_ path: String) async {
        let name = path.removingPercentEncoding.map { URL(filePath: $0).lastPathComponent } ?? "file", number = path.split(separator: "/").dropLast().last.map(String.init) ?? "0"
        let place = URL.cachesDirectory.appending(path: "results/\(number)/\(name)")
        if FileManager.default.fileExists(atPath: place.path) { file = place; return }
        do {
            let data = try await Cauta.shared.pi.data(path)
            try FileManager.default.createDirectory(at: place.deletingLastPathComponent(), withIntermediateDirectories: true)
            try data.write(to: place, options: [.atomic, .completeFileProtection])
            file = place
        } catch { trouble = "I couldn't fetch \(name)."; Touch.bad() }
    }

    func forget() {
        jobs = []; since = nil; here = false
        try? FileManager.default.removeItem(at: kept)
        try? FileManager.default.removeItem(at: URL.cachesDirectory.appending(path: "results"))
    }
    private func keep() {
        try? FileManager.default.createDirectory(at: .applicationSupportDirectory, withIntermediateDirectories: true)
        try? JSONEncoder().encode(jobs).write(to: kept, options: [.atomic, .completeFileProtection])
    }
}

extension View {
    /// A link to a result opens here, and you can share it from there. Other links go to Safari.
    func opensFiles() -> some View { modifier(OpensFiles()) }
}
private struct OpensFiles: ViewModifier {
    @State private var work = Work.shared
    @State private var shows = false
    func body(content: Content) -> some View {
        content
            .environment(\.openURL, OpenURLAction { url in
                guard url.path().hasPrefix("/own/file/") else { return .systemAction }
                Task { await work.open(url.path(percentEncoded: true)) }
                return .handled
            })
            .quickLookPreview(Binding { shows ? work.file : nil } set: { if $0 == nil { work.file = nil } })
            .onAppear { shows = true }.onDisappear { shows = false } // only the page in front opens it
    }
}

/// How its screen looked at the end of a job. Fetched once, then it is there without a network too.
struct LastScreen: View {
    let job: Int
    @State private var data: Data?
    var body: some View {
        VStack(spacing: 0) { if let data { Photo(data: data) } else { Color.clear.frame(height: 0.5) } } // something must be there, or it never begins to fetch
            .task(id: job) {
                let place = URL.cachesDirectory.appending(path: "results/\(job)/screen.jpg")
                if let old = try? Data(contentsOf: place) { data = old; return }
                guard let new = try? await Cauta.shared.pi.data("/own/screen/\(job)") else { return } // this job left no picture
                data = new
                try? FileManager.default.createDirectory(at: place.deletingLastPathComponent(), withIntermediateDirectories: true)
                try? new.write(to: place, options: [.atomic, .completeFileProtection])
            }
    }
}

/// Above the text field while it works, wherever you chat: its screen, small, and what it does.
struct WorkStrip: View {
    let job: Job
    let open: () -> Void
    @State private var picture: UIImage?
    @Environment(\.scenePhase) private var phase
    var body: some View {
        Button(action: open) {
            HStack(spacing: 13) {
                if let picture { Image(uiImage: picture).resizable().scaledToFill().frame(width: 74, height: 46).clipShape(RoundedRectangle(cornerRadius: 11, style: .continuous)).transition(.opacity).accessibilityHidden(true) }
                Pulse(asks: job.state == "asks")
                VStack(alignment: .leading, spacing: 2) {
                    Text(job.title).font(.small).lineLimit(1)
                    Text(job.doing.isEmpty ? "Beginning" : job.doing).font(.cauta(.footnote, .regular)).foregroundStyle(Color.soft).lineLimit(1).contentTransition(.opacity).animation(.smooth, value: job.doing)
                }
                Spacer(minLength: 0)
                Image(systemName: "chevron.right").font(.footnote.weight(.semibold)).foregroundStyle(Color.soft)
            }.padding(.horizontal, 18).padding(.vertical, 12).glass(RoundedRectangle(cornerRadius: 24, style: .continuous))
        }.buttonStyle(Soft()).accessibilityLabel("Cauta's computer: \(job.title)").accessibilityValue(job.doing)
            .task(id: phase == .active) {
                while phase == .active, !Task.isCancelled {
                    if let data = try? await Cauta.shared.pi.data("/own/picture"), let small = await UIImage(data: data)?.byPreparingThumbnail(ofSize: CGSize(width: 288, height: 180)) { withAnimation(.smooth) { picture = small } }
                    try? await Task.sleep(for: .seconds(5))
                }
            }
    }
}

private struct Pulse: View {
    var asks = false
    var body: some View {
        Breath(seconds: 2) { on in Circle().fill(asks ? Color.orange : Color.brand[1]).opacity(1 - 0.6 * on) }.frame(width: 10, height: 10)
    }
}

struct WorkView: View {
    @Environment(Cauta.self) private var cauta
    @Environment(\.dismiss) private var dismiss
    @Environment(\.scenePhase) private var phase
    @State private var work = Work.shared
    @State private var picture: UIImage?
    @State private var task = ""
    @State private var said = ""
    @FocusState private var typing: Bool

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 30) {
                    if let job = work.now { active(job) } else { rest }
                    if !work.trouble.isEmpty { Text(work.trouble).font(.small).foregroundStyle(.orange) }
                    let waiting = work.jobs.filter { $0.state == "waiting" }, over = work.jobs.filter { !$0.busy && $0.state != "waiting" }
                    if !waiting.isEmpty { list("Next", waiting) }
                    if !over.isEmpty { list("Results", over) }
                }.padding(.horizontal, 22).padding(.top, 10).padding(.bottom, 30).frame(maxWidth: .infinity, alignment: .leading)
            }
            .scrollDismissesKeyboard(.interactively)
            .background { Plain() }
            .safeAreaInset(edge: .bottom) { give }
            .navigationTitle("Cauta's computer").navigationBarTitleDisplayMode(.inline)
            .toolbar { ToolbarItem(placement: .topBarTrailing) { Button("Close", systemImage: "xmark") { Touch.tap(); dismiss() }.tint(.primary) } }
            .navigationDestination(for: Int.self) { id in if let job = work.jobs.first(where: { $0.id == id }) { ResultView(job: job) } }
            .refreshable { await work.load(cauta.pi) }
        }
        .opensFiles()
        .animation(.silk, value: work.now)
        .task { await work.load(cauta.pi) }
        .task(id: "\(work.now?.id ?? 0) \(phase == .active)") { // its screen, only while you look and it works
            guard work.now != nil, phase == .active else { picture = nil; return }
            while !Task.isCancelled {
                if let data = try? await cauta.pi.data("/own/picture"), let new = UIImage(data: data) { withAnimation(.smooth) { picture = new } }
                try? await Task.sleep(for: .seconds(3))
            }
        }
    }

    /// The job of this minute: its screen, the steps, and what you can do.
    private func active(_ job: Job) -> some View {
        VStack(alignment: .leading, spacing: 20) {
            VStack(alignment: .leading, spacing: 6) {
                Text(job.title).font(.grand(28)).fixedSize(horizontal: false, vertical: true)
                HStack(spacing: 9) {
                    Pulse(asks: job.state == "asks")
                    Text(job.state == "asks" ? "Needs your answer" : "Working")
                    if let start = job.start { Text(start, style: .timer).monospacedDigit() }
                    Text("\(job.steps) steps").contentTransition(.numericText())
                }.font(.small).foregroundStyle(Color.soft)
            }
            if let picture {
                Image(uiImage: picture).resizable().scaledToFit().clipShape(RoundedRectangle(cornerRadius: 20, style: .continuous))
                    .overlay(RoundedRectangle(cornerRadius: 20, style: .continuous).stroke(.primary.opacity(0.08))).accessibilityLabel("Its screen now").transition(.opacity)
            }
            if job.state == "asks" {
                VStack(alignment: .leading, spacing: 14) {
                    Text(job.doing).font(.read)
                    HStack(spacing: 10) {
                        TextField("Your answer", text: $said, axis: .vertical).font(.read).lineLimit(1...4).padding(.horizontal, 18).padding(.vertical, 13).background(Color.page, in: RoundedRectangle(cornerRadius: 22, style: .continuous))
                        round("arrow.up", "Send", !said.trimmingCharacters(in: .whitespaces).isEmpty) { let words = said; said = ""; Task { await work.answer(job, words) } }
                    }
                }.padding(18).background(Color.card, in: RoundedRectangle(cornerRadius: 26, style: .continuous))
            }
            Steps(way: Array(job.way.suffix(6)), alive: true)
            Button { Task { await work.stop(job) } } label: { Text("Stop").font(.read).padding(.horizontal, 26).padding(.vertical, 12).background(Color.primary.opacity(0.07), in: Capsule()) }.buttonStyle(Soft()).accessibilityLabel("Stop this job")
        }.frame(maxWidth: .infinity, alignment: .leading)
    }

    private var rest: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text(work.here ? "Nothing to do" : "No connection").font(.grand(28))
            Text(work.here ? "Give it a job below. It works by itself, and tells you when it is done." : "Your results are still here\(work.since.map { ", as of \($0.formatted(.relative(presentation: .named)))" } ?? "").")
                .font(.read).foregroundStyle(Color.soft).fixedSize(horizontal: false, vertical: true)
        }
    }

    private func list(_ name: String, _ jobs: [Job]) -> some View {
        VStack(alignment: .leading, spacing: 0) {
            Text(name).font(.small).foregroundStyle(Color.soft).padding(.bottom, 6).accessibilityAddTraits(.isHeader)
            ForEach(jobs) { job in
                NavigationLink(value: job.id) {
                    HStack(alignment: .top, spacing: 14) {
                        VStack(alignment: .leading, spacing: 5) {
                            Text(job.title).font(.grand(19)).lineLimit(2).multilineTextAlignment(.leading)
                            Text(line(job)).font(.cauta(.body, .regular)).foregroundStyle(Color.soft).lineLimit(2).multilineTextAlignment(.leading)
                            if !job.files.isEmpty { Label(job.files.map(\.name).joined(separator: ", "), systemImage: "doc").font(.cauta(.footnote)).foregroundStyle(Color.accent).lineLimit(1).padding(.top, 2) }
                        }
                        Spacer(minLength: 0)
                        if let end = job.end { Text(end, format: Calendar.current.isDateInToday(end) ? .dateTime.hour().minute() : .dateTime.day().month()).font(.cauta(.footnote, .regular)).foregroundStyle(Color.soft).padding(.top, 3) }
                    }.padding(.vertical, 16).contentShape(Rectangle())
                }.buttonStyle(Soft())
                if job.id != jobs.last?.id { Divider().opacity(0.6) }
            }
        }
    }
    private func line(_ job: Job) -> String {
        switch job.state {
        case "waiting": "Waits for its turn"
        case "stopped": "Stopped"
        case "failed": job.short.isEmpty ? "Did not work" : "Did not work: \(plain(job.short))"
        default: plain(job.short)
        }
    }
    private func plain(_ text: String) -> String { ((try? AttributedString(markdown: text)).map { String($0.characters) } ?? text).replacingOccurrences(of: "\n", with: " ") }

    private var give: some View {
        HStack(alignment: .bottom, spacing: 2) {
            TextField("Give it a job", text: $task, prompt: Text("Give it a job").foregroundStyle(Color.soft), axis: .vertical).font(.read).lineLimit(1...5).focused($typing).padding(.vertical, 15).padding(.leading, 22)
            round("arrow.up", "Start", !task.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty) { let words = task; task = ""; typing = false; Task { await work.give(words) } }.padding(7)
        }.glass(RoundedRectangle(cornerRadius: 29, style: .continuous)).modifier(Lit()).padding(.horizontal, 14).padding(.bottom, 8).padding(.top, 26)
            .background { LinearGradient(colors: [.page.opacity(0), .page.opacity(0.92)], startPoint: .top, endPoint: .center).ignoresSafeArea() } // what is under it fades out
    }
    private func round(_ icon: String, _ name: String, _ ready: Bool, _ act: @escaping () -> Void) -> some View {
        Button(action: act) { Image(systemName: icon).font(.title3.weight(.bold)).frame(width: 44, height: 44).foregroundStyle(ready ? Color.page : Color.soft).background(ready ? Color.accent : Color.primary.opacity(0.07), in: Circle()) }
            .buttonStyle(Soft()).disabled(!ready).accessibilityLabel(name)
    }
}

/// The way it went, the newest step last.
private struct Steps: View {
    let way: [String]
    var alive = false
    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            ForEach(Array(way.enumerated()), id: \.offset) { number, what in
                let last = number == way.count - 1
                HStack(alignment: .firstTextBaseline, spacing: 14) {
                    Circle().fill(last && alive ? Color.brand[1] : Color.primary.opacity(0.18)).frame(width: 8, height: 8).alignmentGuide(.firstTextBaseline) { $0[.bottom] + 3 }
                    Text(what).font(.cauta(.body, .regular)).foregroundStyle(last && alive ? .primary : Color.soft).fixedSize(horizontal: false, vertical: true)
                }.padding(.bottom, last ? 0 : 14)
                    .background(alignment: .topLeading) { if !last { Rectangle().fill(.primary.opacity(0.1)).frame(width: 1).padding(.leading, 3.5).padding(.top, 20) } }
            }
        }
    }
}

/// One result, to read and to pass on.
private struct ResultView: View {
    let job: Job
    @State private var work = Work.shared
    @State private var how = false
    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 18) {
                VStack(alignment: .leading, spacing: 6) {
                    Text(job.title).font(.grand(28)).fixedSize(horizontal: false, vertical: true)
                    Text(facts).font(.small).foregroundStyle(Color.soft)
                }.padding(.bottom, 4)
                ForEach(job.files, id: \.path) { file in
                    Button { Task { await work.open(file.path) } } label: {
                        HStack(spacing: 14) {
                            Image(systemName: "doc.text").font(.title3).foregroundStyle(Color.accent).frame(width: 30)
                            Text(file.name).font(.read).lineLimit(2).multilineTextAlignment(.leading)
                            Spacer(minLength: 0)
                            Image(systemName: "arrow.down.circle").foregroundStyle(Color.soft)
                        }.padding(18).background(Color.card, in: RoundedRectangle(cornerRadius: 22, style: .continuous))
                    }.buttonStyle(Soft()).accessibilityLabel("Open \(file.name)")
                }
                if !work.trouble.isEmpty { Text(work.trouble).font(.small).foregroundStyle(.orange) }
                Prose(text: job.short, writing: false)
                if job.screen == true { LastScreen(job: job.id) }
                Prose(text: Rules.split((job.result ?? "").components(separatedBy: "\n---").dropFirst().joined(separator: "\n---")).words, writing: false)
                if job.private == 1 { Label("It read files from your Mac. Its internet was closed meanwhile, and it kept nothing.", systemImage: "lock").font(.cauta(.footnote, .regular)).foregroundStyle(Color.soft) }
                if !job.way.isEmpty {
                    DisclosureGroup("How it did it", isExpanded: $how) { Steps(way: job.way).padding(.top, 16).frame(maxWidth: .infinity, alignment: .leading) }.font(.small).tint(Color.soft).padding(.top, 10)
                }
            }.padding(22).frame(maxWidth: .infinity, alignment: .leading)
        }
        .background { Plain() }.navigationBarTitleDisplayMode(.inline)
        .toolbar { if let words = job.result { ToolbarItem(placement: .topBarTrailing) { ShareLink(item: words) } } }
    }
    private var facts: String {
        let names = ["done": "Done", "failed": "Did not work", "stopped": "Stopped", "waiting": "Waiting"]
        let took = job.start.flatMap { start in job.end.map { Duration.seconds($0.timeIntervalSince(start)).formatted(.units(allowed: [.hours, .minutes, .seconds], width: .wide, maximumUnitCount: 1)) } }
        return [names[job.state], took, "\(job.steps) steps"].compactMap { $0 }.joined(separator: ", ")
    }
}
