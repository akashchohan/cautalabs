// What Cauta does on this phone: listen, ask the Pi, speak the answer. It goes on with the phone locked.
import ActivityKit
import AVFoundation
import Foundation
import Observation
import UIKit

struct Turn: Identifiable, Equatable {
    var id = UUID()
    var number = 0
    var question: String
    var answer = ""
    var photo: Data?
    var fromCauta = false // it took the photo, not you
    var time = Date.now
    var done: Date? // when the answer was complete
    var writing = false
    var lost: Bool? // it never reached the Pi
    var work: Int? // the job on Cauta's own computer whose result this is
    /// Not your question: a job on Cauta's own computer came to an end, and this is its name.
    var job: String? { question.hasPrefix("(From my own computer) ") ? String(question.dropFirst(23)) : nil }
    static func == (a: Turn, b: Turn) -> Bool { a.id == b.id && a.lost == b.lost && a.answer == b.answer && a.writing == b.writing && a.photo == b.photo && a.time == b.time && a.done == b.done && a.work == b.work }
}

struct Question: Identifiable, Equatable {
    let id: Int
    let text: String
    let detail: String
}

@MainActor @Observable
final class Cauta {
    static let shared = Cauta()

    enum Mood: String { case off, waiting, listening, home, cloud, speaking }

    let pi = Pi()
    var signedIn: Bool
    var turns: [Turn] = []
    var note = "Ready"
    @ObservationIgnored var chats: [Chat]? // the last list, so it is there at once
    var state: String { playing > 0 && note == "Listening" ? "Speaking" : note }
    var hears = ""
    var tells = ""
    var question: Question?
    var loud: Float = 0
    var busy = false
    var muted = false
    var talking = false // the voice window is open
    var looking = false // the camera is open
    var sight: Turn? // the last answer in the camera view. It stays until you close it or ask again
    var trouble = ""
    private(set) var glance = "" // the weather and what comes next, in one line
    private(set) var listens = false
    private(set) var waiting = false // only for its name
    private(set) var playing = 0 // sentences still to be heard
    private var cloud = false
    /// Go on listening for "Cauta" after a quiet minute, also with the phone locked. Off unless you switch it on: then
    /// Cauta is fully closed whenever you are not looking at it or talking with it.
    var stays: Bool { didSet {
        UserDefaults.standard.set(stays, forKey: "background")
        if stays { Task { await waitForName() } } else if waiting { endTalk() }
    } }

    /// Answers are only written, on the glasses and here: nothing is said aloud.
    var onGlasses = UserDefaults.standard.bool(forKey: "glasses") { didSet { UserDefaults.standard.set(onGlasses, forKey: "glasses"); if onGlasses { hush() } } }

    var mood: Mood {
        if playing > 0 { return .speaking }
        if busy { return cloud ? .cloud : .home }
        if listens { return waiting ? .waiting : .listening }
        return .off
    }

    @ObservationIgnored private let sound = Sound()
    @ObservationIgnored private let gate = Gate()
    @ObservationIgnored private var line: URLSessionWebSocketTask?
    @ObservationIgnored private var knowsVoice = false
    private(set) var choices: [String: String] = [:] // shared with the Mac app and every browser
    @ObservationIgnored private var lastTalk = Date.distantPast
    @ObservationIgnored private var cutInAt = Date.distantPast
    @ObservationIgnored private var sentAt = Date.distantPast
    @ObservationIgnored private var sentText = ""
    @ObservationIgnored private var sentOverheard: Int?
    @ObservationIgnored private var cutAt = "" // where you interrupted it
    @ObservationIgnored private var nowSaying = ""
    @ObservationIgnored private var answered = ""
    @ObservationIgnored private var spokenLately: [String] = [] // its own words, so it does not answer itself
    @ObservationIgnored private var fromButton = false
    @ObservationIgnored private var notForMe = 0 // sentences in a row that were not meant for it
    @ObservationIgnored private let calls = Calls()
    @ObservationIgnored private var starting = false
    @ObservationIgnored private var refused = ""
    @ObservationIgnored private var tookSpeaking = ""
    @ObservationIgnored private var over = 0 // tenths of a second in which somebody talked over Cauta
    @ObservationIgnored private var queue: [Speech] = []
    @ObservationIgnored private var cutter = Cutter()
    @ObservationIgnored private var stopped = false // you stopped this answer, so what still comes is only shown
    @ObservationIgnored private var held: [String]? // cut off by a voice: if that voice did not mean Cauta, this is said after all
    @ObservationIgnored private var holding: Task<Void, Never>?
    @ObservationIgnored private var asking = false
    @ObservationIgnored private var heardAt = Date.distantPast
    @ObservationIgnored private var heldTimes = 0 // a television must not make it begin for ever
    @ObservationIgnored private var macIsSilent = false // the rest of this answer comes in the iPhone's own voice
    @ObservationIgnored private var spoke = (sentences: 0, own: 0, mended: 0)
    @ObservationIgnored private var answering: Task<Void, Never>?
    @ObservationIgnored private var speaking: Task<Void, Never>?
    @ObservationIgnored private var almost: Task<Void, Never>?
    @ObservationIgnored private var louder: Task<Void, Never>?
    @ObservationIgnored private var newsLine: Task<Void, Never>?
    @ObservationIgnored private var clock: Task<Void, Never>?

    private init() {
        _ = Ear.shared // it connects by itself when it is near
        _ = Pendant.shared
        signedIn = pi.isSignedIn
        UIDevice.current.isBatteryMonitoringEnabled = true
        stays = UserDefaults.standard.bool(forKey: "background")
        if signedIn { turns = Kept.read() } // the last talk is there at once, before the Pi answers
        sound.onPiece = { [gate, weak self] piece, loud in
            Level.shared.hear(gate.muted ? 0 : loud, ear: !Mix.shared.takesPhone)
            switch gate.send(piece, loud) {
            case .talk: Task { @MainActor in self?.heardSound(loud) }
            case .someoneSpeaks: Task { @MainActor in self?.someoneSpeaks() }
            case .quiet: break // the phone rests
            }
        }
        NotificationCenter.default.addObserver(forName: .endTalk, object: nil, queue: .main) { [weak self] _ in Task { @MainActor in self?.endTalk() } }
        sound.onPause = { [weak self] paused in Task { @MainActor in self?.paused(paused) } }
    }

    // MARK: Opening

    func open() async {
        guard signedIn else { return }
        calls.tell()
        follow()
        Task { await lookAhead() }
        Task { await Work.shared.load(pi) }
        do {
            let chosen = try await pi.ask("page") as? [String: String]
            choices = chosen ?? [:]
            let status = try await pi.ask("status") as? [String: Any]
            knowsVoice = status?["knows_voice"] as? Bool ?? false
            try await refresh()
            trouble = ""
            useChoices()
        } catch { failed(error) }
        await Reminders.sync(with: pi)
    }

    func refresh() async throws {
        guard !busy, playing == 0, let list = try await pi.ask("commands") as? [[String: Any]] else { return }
        let unsent = turns.filter { $0.lost == true && $0.photo == nil }, old = Dictionary(turns.filter { $0.number > 0 }.map { ($0.number, $0) }, uniquingKeysWith: { a, _ in a })
        turns = list.reversed().compactMap { item in
            guard let number = item["id"] as? Int, let text = item["text"] as? String else { return nil }
            var turn = old[number] ?? Turn(number: number, question: text)
            turn.answer = (item["result"] as? [String: Any])?["text"] as? String ?? ""
            turn.work = ((item["result"] as? [String: Any])?["reason"] as? String).flatMap { $0.firstMatch(of: /^Job (\d+) on Cauta/).flatMap { Int($0.output.1) } }
            if let at = item["received_at"] as? String, let time = Reminders.time(at, world: true) {
                turn.time = time
                let took = (item["steps"] as? [[String: Any]])?.reduce(0) { $0 + ($1["ms"] as? Double ?? 0) } ?? 0
                turn.done = turn.done ?? time.addingTimeInterval(took / 1000)
            }
            return turn
        } + unsent
        Kept.write(turns)
    }

    /// The voice, how loud, how fast: at once here, and through the Pi on every other device.
    func choose(_ name: String, _ value: String) {
        choices[name] = value
        useChoices()
        Task { do { try await pi.tell("page", "PUT", [name: value]) } catch { failed(error) } }
    }
    private func useChoices() {
        sound.speed(Float(choices["pace"].flatMap(Double.init) ?? 1))
        turnTo(1)
    }

    private func lookAhead() async {
        guard let day = try? await pi.ask("glance") as? [String: Any] else { return }
        var parts: [String] = []
        if let weather = day["weather"] as? [String: Any], let now = weather["now"] as? Double { parts.append("\(Int(now.rounded()))°, \(weather["sky"] as? String ?? "")") }
        if let next = day["reminder"] as? [String: Any], let text = next["text"] as? String, let due = (next["due"] as? String).flatMap({ Reminders.time($0) }) {
            parts.append("\(text)  ·  \(due.formatted(Calendar.current.isDateInToday(due) ? .dateTime.hour().minute() : .dateTime.weekday().hour().minute()))")
        }
        if let glasses = Device.list(try? await pi.ask("devices")).first(where: { $0.kind == "glasses" }), let percent = glasses.percent {
            parts.append(["Glasses \(percent)%", glasses.about].filter { !$0.isEmpty }.joined(separator: ", "))
        }
        glance = parts.joined(separator: "\n")
    }

    private func failed(_ error: Error) {
        if error is CancellationError || (error as? URLError)?.code == .cancelled { return }
        if !pi.isSignedIn || (error as? Problem)?.words == "Please sign in again." { pi.signOut(); signedIn = false; turns = []; Kept.write([]); Work.shared.forget(); endTalk() }
        #if PROBE
        Probe.say("failed: \(error)")
        #endif
        trouble = error is Problem ? error.localizedDescription : "Your Pi doesn't answer. Is Tailscale switched on?"
    }

    /// Reminders and answers from the other devices.
    private func follow() {
        guard newsLine == nil else { return }
        newsLine = Task { [weak self] in
            var first = true
            while !Task.isCancelled {
                if let news = try? await self?.pi.news() {
                    if !first || self?.trouble.isEmpty == false { await self?.open() } // the Pi is back: what did I miss?
                    first = false
                    do {
                        for try await row in news.lines where row.hasPrefix("data: {") {
                            guard let item = try? JSONSerialization.jsonObject(with: Data(row.dropFirst(6).utf8)) as? [String: Any] else { continue }
                            await self?.heardNews(item)
                        }
                    } catch {}
                }
                try? await Task.sleep(for: .seconds(4))
            }
        }
    }

    private func heardNews(_ item: [String: Any]) async {
        if let new = item["choices"] as? [String: String] { choices.merge(new) { $1 }; return useChoices() }
        if let job = item["phone"] as? [String: Any], let number = job["id"] as? Int { return await pi.answer(number, await Hands.work(job)) }
        if let job = item["job"] as? [String: Any] { return Work.shared.heard(job) }
        if item["chat"] != nil { try? await refresh(); return }
        guard let text = item["text"] as? String else { return }
        await Reminders.sync(with: pi)
        if item["id"] as? Int == 0 || item["missed"] as? Bool == true { await Reminders.tell(text) } // the others are set on this phone already
        if listens, !waiting, item["missed"] == nil { lastTalk = .now; sound.save(false); say(text) }
    }

    // MARK: Listening

    func beginTalk() async {
        if Talks.shared.going { trouble = "I'm writing a talk down. Stop that first."; return }
        trouble = ""
        fromButton = true
        talking = true
        hears = ""; tells = ""
        if listens {
            let asleep = waiting
            waiting = false
            lastTalk = .now
            awake()
            if line == nil { connect() } else { gate.text("mine"); wakeVoice() }
            if asleep { sound.save(false) }
            return setNote("Listening")
        }
        guard await Sound.allowed() else { return setNote("Allow the microphone in Settings > Apps > Cauta") }
        guard !starting else { return }
        starting = true
        defer { starting = false }
        setNote("One moment")
        do { try await sound.start() } catch { return setNote("The microphone didn't start: \(error.localizedDescription)") }
        guard starting else { return sound.stop() } // you closed it meanwhile
        listens = true
        waiting = false
        muted = false
        gate.muted = false
        awake()
        lastTalk = .now
        useChoices()
        connect()
        watchClock()
        setNote("Listening")
        Live.shared.begin(mood.rawValue, note)
    }

    /// The app is open, so it listens for its name without a tap. Only if you allowed the microphone before.
    func waitForName() async {
        guard stays, signedIn, !listens, !starting, !Talks.shared.going, !batteryIsLow, AVAudioApplication.shared.recordPermission == .granted else { return }
        starting = true
        defer { starting = false }
        do { try await sound.start(calm: true) } catch { return } // in a call, for example. The ring still works
        guard starting else { return sound.stop() }
        listens = true
        waiting = true
        muted = false
        gate.muted = false
        gate.saving = true
        Mix.shared.rest(true)
        watchClock()
        setNote("Say “Hey Cauta”")
        Live.shared.begin(mood.rawValue, note)
        if talking { await beginTalk() } // you tapped the ring meanwhile
    }

    /// The End button: back to waiting for the name. If you muted it, or want no waiting, the microphone goes off.
    func closeTalk() {
        guard stays, !muted else { return endTalk() }
        rest()
        talking = false
    }

    func endTalk() {
        gate.text("free")
        letGo()
        hush()
        starting = false
        listens = false
        waiting = false
        talking = false
        almost?.cancel()
        clock?.cancel()
        gate.open(nil)
        line?.cancel(with: .goingAway, reason: nil)
        line = nil
        sound.stop()
        loud = 0
        setNote("Ready")
        Live.shared.end()
        if UIApplication.shared.applicationState == .background { wentToPocket() }
    }

    /// A call begins on this phone, so Cauta stops listening. The ring starts it again.
    func hangUp() { if listens { endTalk(); setNote("You're in a call, so I'm not listening") } }

    func toggleMute() {
        muted.toggle()
        gate.muted = muted
        setNote(muted ? "Muted" : "Listening")
        if !muted { lastTalk = .now }
    }

    /// The ring: starts, interrupts, or wakes it.
    func pressRing() async {
        if playing > 0 || busy { await stopAnswer(); setNote(listens ? "Listening" : "Ready") }
        else if !listens || waiting { await beginTalk() }
        else { talking = true }
    }

    private func connect() {
        let line = pi.listen(onlyName: waiting)
        self.line = line
        line.resume()
        gate.open(line)
        if !waiting { gate.text("mine"); wakeVoice() }
        tookSpeaking = ""
        tellMood()
        line.sendPing { [weak self] error in if error == nil { Task { @MainActor in self?.lineWorks(line) } } } // the Pi answers once it hears us
        Task { [weak self] in
            do {
                while true {
                    if case .string(let words) = try await line.receive(), let news = try? JSONSerialization.jsonObject(with: Data(words.utf8)) as? [String: Any] {
                        self?.heardLine(news)
                    }
                }
            } catch {
        #if PROBE
        Probe.say("line ended: \((error as NSError).domain) \((error as NSError).code), closed \(line.closeCode.rawValue)")
        #endif
                self?.lostLine(line)
            }
        }
        Task { [weak self] in // a dead line is noticed within seconds, also when Wi-Fi becomes 5G
            while !Task.isCancelled, self?.line === line {
                try? await Task.sleep(for: .seconds(8))
                if self?.waiting != false { continue }
                let answer = Answered()
                line.sendPing { if $0 == nil { answer.set() } }
                try? await Task.sleep(for: .seconds(6))
                if self?.line === line, !answer.came { return line.cancel() }
            }
        }
    }

    /// The Pi hears this phone again, so an old message about the line must go.
    private func lineWorks(_ now: URLSessionWebSocketTask) {
        guard line === now, listens else { return }
        if note == refused || note.hasPrefix("Lost the line") { setNote(waiting ? "Say “Hey Cauta”" : "Listening") }
        refused = ""
    }

    private func lostLine(_ old: URLSessionWebSocketTask) {
        guard line === old, listens else { return }
        gate.open(nil)
        if waiting { // it opens again as soon as somebody speaks
            line = nil
            let reason = refused
            if !reason.isEmpty { Task { try? await Task.sleep(for: .seconds(5)); if waiting, note == reason { setNote("Say “Hey Cauta”") } } }
            return
        }
        setNote(refused.isEmpty ? "Lost the line. Trying again" : refused) // the Pi's own reason, if it gave one
        Task {
            try? await Task.sleep(for: .seconds(2))
            if self.line === old, self.listens { self.connect() }
        }
    }

    private func paused(_ paused: Bool) {
        guard listens else { return }
        if paused { hush() }
        setNote(paused ? "iOS needs the microphone elsewhere" : waiting ? "Say “Hey Cauta”" : "Listening")
    }

    /// While it waits for its name there is no line to the Pi, until somebody near the phone speaks.
    private func someoneSpeaks() {
        guard listens, line == nil, Date.now.timeIntervalSince(lastTry) > 1.5 else { return } // the sound is kept meanwhile
        lastTry = .now
        connect()
    }
    @ObservationIgnored private var lastTry = Date.distantPast

    private func awake() {
        gate.saving = false
        news(true)
        spentPercent()
    }

    /// How much battery the waiting has used, measured by this phone itself.
    private(set) var spent = ""
    @ObservationIgnored private var since: (level: Float, time: Date)?
    private func spentPercent() {
        guard let since else { return }
        self.since = nil
        let level = UIDevice.current.batteryLevel, hours = Date.now.timeIntervalSince(since.time) / 3600
        guard hours > 0.5, level > 0, level < since.level else { return }
        spent = "Waiting used \(Int(((since.level - level) * 100).rounded()))% in \(hours.formatted(.number.precision(.fractionLength(1)))) h"
    }

    private var batteryIsLow: Bool {
        let phone = UIDevice.current
        return phone.batteryState == .unplugged && (ProcessInfo.processInfo.isLowPowerModeEnabled || (phone.batteryLevel >= 0 && phone.batteryLevel <= 0.2))
    }

    /// The news line is open while you look at the app or talk. In the pocket it is closed; reminders ring without it.
    func news(_ on: Bool) {
        if on { follow() } else { newsLine?.cancel(); newsLine = nil }
    }
    /// You left the app. A live talk or a long recording goes on; otherwise nothing does: no microphone, no line to the Pi,
    /// no Bluetooth. Then iOS puts the app to sleep, and it uses no battery.
    func wentToPocket() {
        if !listens || waiting { news(false) }
        guard !stays, !Talks.shared.going else { return }
        if waiting { return endTalk() }
        if !listens { Ear.shared.sleep(true); Pendant.shared.sleep(true) }
    }
    func cameBack() { Ear.shared.sleep(false); Pendant.shared.sleep(false) }

    private func heardSound(_ now: Float) {
        let level = playing > 0 || muted || waiting ? 0 : min(1, now * 8)
        if abs(level - loud) > 0.02 || level == 0 { loud = level }
        guard playing > 0 else { over = 0; return }
        over = now > 0.03 ? over + 1 : max(0, over - 1)
        if over >= 3 { turnTo(0.3, for: 0.9) } // it may be you: quieter at once, and back if it was not
    }

    private func heardLine(_ news: [String: Any]) {
        #if PROBE
        Probe.say("ears: \(news.map { "\($0.key)=\(($0.value as? String).map { "\($0.split(separator: " ").count) words" } ?? "\($0.value)")" }.joined(separator: ", "))")
        #endif
        if let error = news["error"] as? String { refused = error; return setNote(error) }
        refused = ""
        if news["interrupt"] != nil { return cutIn() }
        if news["perhaps"] != nil { if playing > 0 { turnTo(0.15, for: 0.9) }; return }
        if news["other"] != nil { goOn(); if !busy, !waiting { hears = ""; setNote("Someone else spoke, so I ignored it") }; return }
        guard news["partial"] != nil || news["final"] != nil else { return }
        if note.hasPrefix("Lost the line") { setNote("Listening") }
        heard(news["partial"] as? String ?? "", news["final"] as? String, sure: (news["alike"] as? Double ?? 1) >= 0.3)
    }

    /// The same order of questions as in the page: is it an answer to a yes or no, is it for me, is it "stop", is it a goodbye?
    private func heard(_ partial: String, _ whole: String?, sure: Bool) {
        let broke = Date.now.timeIntervalSince(cutInAt) < 15
        var final = whole
        if broke, let said = final { final = withoutEcho(said) }
        let words = Rules.plain(final ?? partial), text = words.joined(separator: " ")
        guard !words.isEmpty else { return }
        heardAt = .now
        let hasName = Rules.fits(Rules.named, text), asks = Rules.fits(Rules.asks, text)
        if waiting {
            guard Rules.fits(Rules.wakes, text) || broke || (hasName && (Rules.fits(Rules.calls, final ?? "") || asks)) else { return }
            waiting = false
            awake()
            lastTalk = .now
            hears = ""; tells = ""
            talking = !looking
            setNote("Listening")
            wakeVoice()
        }
        almost?.cancel()
        let halts = Rules.fits(Rules.halt, text), speaksNow = playing > 0
        if speaksNow, halts ? spokenLately.suffix(40).contains(words.last!) : isEcho(words) { return }
        if question != nil {
            if final != nil, Rules.fits(Rules.no, text) { answer(yes: false); return }
            if final != nil, Rules.fits(Rules.yes, text), sure {
                if knowsVoice { answer(yes: true) } else { setNote("Press Yes. By voice it works once I know your voice") }
                return
            }
            if final != nil || Rules.fits(Rules.yes, text) || Rules.fits(Rules.no, text) { return }
        }
        // Is it meant for Cauta? nil: surely. A number: not sure, this many seconds since you last talked.
        let since = Int(min(9_999, max(0, Date.now.timeIntervalSince(lastTalk))))
        let together = busy || speaksNow || since < 90, way = choices["answer-when"] ?? "smart"
        var unsure: Int?
        if !(hasName || way == "always" || fromButton) {
            if way == "name" ? !(busy || speaksNow || since < 60) : !(together || asks) {
                if final != nil { setNote(way == "name" ? "Say “Cauta” first" : "That wasn't for me"); goOn() }
                hears = ""
                return
            }
            if way != "name" { unsure = together ? min(since, 89) : since }
        }
        if speaksNow {
            turnTo(0.25, for: 1.2)
            if words.count > 1 || halts || final != nil { cutIn() }
        }
        hears = final ?? partial
        show()
        if halts, busy || speaksNow || broke {
            letGo()
            if final != nil { cutInAt = .distantPast; Task { await stopAnswer(); setNote("Listening") } }
            return
        }
        guard let final else { return }
        if broke, Rules.fits(Rules.starting, text) {
            setNote("Go on, I'm listening")
            almost = Task { try? await Task.sleep(for: .seconds(3)); if !Task.isCancelled { ask(final, spoken: true) } }
            return
        }
        if Rules.fits(Rules.bye, text) { return rest() }
        if Rules.fits(Rules.noted, text), !busy, !answered.hasSuffix("?") { lastTalk = .now; setNote("Listening"); return goOn() }
        let goesOn = !sentText.isEmpty && ((busy && Date.now.timeIntervalSince(sentAt) < 2.5) || (broke && cutInAt.timeIntervalSince(sentAt) < 3.5))
        if goesOn { cutAt = "" }
        if goesOn && sentOverheard == nil { unsure = nil } // talking over it is not enough: you may go on with a call
        fromButton = false
        cutInAt = .distantPast
        if unsure == nil { lastTalk = .now }
        if Rules.fits(Rules.justName, text) { letGo(); setNote("Listening"); tells = "Yes? I'm listening."; Touch.go(); return sound.chime() }
        ask(goesOn ? "\(sentText) \(final)" : final, spoken: true, overheard: unsure)
    }

    private func isEcho(_ words: [String]) -> Bool {
        let mine = Set(spokenLately)
        return Double(words.filter(mine.contains).count) > Double(words.count) * 0.7
    }

    private func withoutEcho(_ text: String) -> String {
        let parts = text.split(separator: " ").map(String.init), mine = " \(spokenLately.joined(separator: " ")) "
        for n in stride(from: min(8, parts.count - 1), to: 1, by: -1) where mine.contains(" \(Rules.plain(parts.prefix(n).joined(separator: " ")).joined(separator: " ")) ") {
            return parts.dropFirst(n).joined(separator: " ")
        }
        return text
    }

    private func cutIn() {
        guard playing > 0 else { return }
        cutInAt = .now
        cutAt = nowSaying
        let rest = ([nowSaying] + queue.map(\.words)).filter { !$0.isEmpty }
        hush()
        if heldTimes < 3 { hold(rest) }
        hears = ""
        setNote("Go on, I'm listening")
    }

    /// Keep what was not said yet. When nobody goes on talking for four seconds, it was only a noise.
    private func hold(_ rest: [String]) {
        (held, heardAt) = (rest, .now)
        heldTimes += 1
        holding?.cancel()
        holding = Task { [weak self] in
            while !Task.isCancelled, let self, self.held != nil {
                if Date.now.timeIntervalSince(self.heardAt) > 4, self.question == nil, !self.asking { return self.goOn() }
                try? await Task.sleep(for: .seconds(0.5))
            }
        }
    }
    /// The voice was not for Cauta: it says the sentence again in which it was cut off, and the rest.
    private func goOn() {
        guard let rest = held else { return }
        letGo()
        guard listens, !waiting, !rest.isEmpty else { return }
        cutInAt = .distantPast
        setNote("Going on")
        rest.forEach(say)
    }
    private func letGo() { held = nil; asking = false; holding?.cancel() }

    /// The talk is over: listen only for the name, or not at all.
    private func rest() {
        letGo()
        hush()
        gate.text("free")
        fromButton = false
        guard stays else { return endTalk() }
        if batteryIsLow { return stopForBattery() }
        waiting = true
        hears = ""; tells = ""
        sound.save(true)
        gate.saving = true
        since = UIDevice.current.batteryState == .unplugged ? (UIDevice.current.batteryLevel, .now) : nil
        if UIApplication.shared.applicationState == .background { news(false) }
        setNote("Say “Hey Cauta”")
    }

    private func stopForBattery() {
        endTalk()
        Task { await Reminders.tell("I stopped listening to save your battery. Open me when you need me.") }
    }

    private func watchClock() {
        clock?.cancel()
        clock = Task { [weak self] in
            while !Task.isCancelled {
                try? await Task.sleep(for: .seconds(5))
                guard let self, self.listens else { return }
                if self.waiting {
                    if self.line != nil, self.gate.quietFor > 15 { self.gate.open(nil); self.line?.cancel(with: .goingAway, reason: nil); self.line = nil }
                    if self.batteryIsLow { self.stopForBattery() }
                    try? await Task.sleep(for: .seconds(15)) // look seldom while it rests
                    continue
                }
                if !self.waiting, !self.busy, !self.muted, self.playing == 0, self.question == nil, Date.now.timeIntervalSince(self.lastTalk) > 60 { self.rest() }
            }
        }
    }

    // MARK: Asking

    func ask(_ text: String, spoken: Bool = false, overheard: Int? = nil, picture: Data? = nil) {
        let old = answering
        if overheard == nil { letGo() } // surely for Cauta, so the old answer is over
        asking = held != nil // now a model decides whether that voice meant Cauta
        answering = Task {
            await silence(waitFor: old)
            if !Task.isCancelled { await send(text, spoken: spoken, overheard: overheard, picture: picture) }
        }
    }

    /// An answer goes to another of your devices.
    func pass(_ words: String, to device: String) {
        let plain = Rules.readable(words).replacingOccurrences(of: #"```[\s\S]*?(```|$)"#, with: "", options: .regularExpression)
        Task {
            do { try await pi.pass(plain, to: device); Touch.good() } catch { trouble = error.localizedDescription; Touch.bad() }
        }
    }

    func again(_ turn: Turn) {
        trouble = ""
        turns.removeAll { $0.id == turn.id }
        ask(turn.question)
    }

    func stopAnswer() async { letGo(); await silence(waitFor: answering) }
    private func silence(waitFor old: Task<Void, Never>?) async {
        stopped = true
        hush()
        if busy { _ = try? await pi.ask("stop", "POST") }
        await old?.value
    }

    private func send(_ text: String, spoken: Bool, overheard: Int?, picture: Data?) async {
        busy = true
        cloud = false
        sentAt = .now
        sentText = spoken ? text : ""
        sentOverheard = overheard
        cutter = Cutter()
        (stopped, macIsSilent) = (false, false)
        let doubt = held != nil
        if !doubt { heldTimes = 0 }
        tells = ""
        setNote(overheard == nil ? "Working" : "Is that for me?")
        let aloud = listens && !waiting
        if aloud, sound.saving { sound.save(false) } // now it will speak, so the echo must go
        var turn = Turn(question: text, writing: true), soFar = "", shown = overheard == nil, ignored = false, over = false
        if shown { turns.append(turn) }
        func update() {
            if Eyes.shared.open { sight = turn }
            if !shown { shown = true; turns.append(turn) } else if let i = turns.lastIndex(where: { $0.id == turn.id }) { turns[i] = turn }
        }
        do {
            var wish: [String: Any] = ["text": text, "spoken": spoken, "page": pi.page, "cut": cutAt]
            if let overheard { wish["overheard"] = overheard }
            if let picture = picture ?? Eyes.shared.picture() { wish["picture"] = picture.base64EncodedString(); turn.photo = picture; if shown { update() } }
            for try await row in try await pi.send(wish).lines {
                guard let item = try? JSONSerialization.jsonObject(with: Data(row.utf8)) as? [String: Any], let kind = item["type"] as? String else { continue }
                switch kind {
                case "ignored": ignored = true; over = true
                case "started":
                    trouble = ""
                    turn.number = item["id"] as? Int ?? 0
                    if item["node"] as? String == "model" { cloud = true; if overheard == nil { setNote("Thinking") } }
                case "choice": cloud = true; if shown { setNote("\((item["model"] as? String ?? "Cauta").capitalized) is thinking") }
                case "working": setNote(item["text"] as? String ?? "Working"); update()
                case "approve":
                    if doubt { letGo() }
                    question = Question(id: item["id"] as? Int ?? 0, text: item["text"] as? String ?? "", detail: item["detail"] as? String ?? "")
                    setNote("Waiting for your Yes or No")
                    update()
                    if aloud { say(question!.text) }
                    if UIApplication.shared.applicationState != .active { await Reminders.tell("Yes or no? \(question!.text)") }
                case "approved": question = nil
                case "photo": turn.fromCauta = true; turn.photo = (item["data"] as? String).flatMap { Data(base64Encoded: $0) }; update()
                case "words":
                    if doubt { letGo() } // it was for Cauta, so the old answer is over
                    soFar += item["text"] as? String ?? ""
                    let words = Rules.split(soFar).words
                    turn.answer = soFar
                    update()
                    if aloud { read(words) } else if shown { Touch.word() }
                case "done":
                    over = true
                    if soFar.isEmpty { soFar = ((item["command"] as? [String: Any])?["result"] as? [String: Any])?["text"] as? String ?? "" }
                    turn.answer = soFar
                    if doubt { letGo() }
                    if aloud { read(Rules.split(soFar).words, last: true) }
                default: break
                }
            }
            if !over { throw Problem(words: "The connection closed early. The answer is saved on your Pi.") }
        } catch {
            if (error as? Problem)?.words == "Please sign in again." { failed(error) }
            turn.lost = turn.number == 0 && turn.answer.isEmpty
            turn.answer += turn.answer.isEmpty ? "I couldn't reach your Pi. Is Tailscale switched on?" : "\n\nThe connection broke off here."
        }
        turn.writing = false
        turn.done = .now
        busy = false
        question = nil
        cutAt = ""
        asking = false
        notForMe = ignored ? notForMe + 1 : 0
        if ignored { turns.removeAll { $0.id == turn.id }; hears = "" } else {
            update()
            if !aloud, turn.lost != true { Touch.breath() }
            lastTalk = .now
            answered = Rules.readable(Rules.split(soFar).words)
            if !aloud { tells = "" }
        }
        if stays, notForMe >= 2, listens, !waiting, choices["answer-when"] != "always" { // you talk to somebody else: now only its name counts
            notForMe = 0
            rest()
            return
        }
        defer { if ignored { goOn() } }
        setNote(ignored ? "That wasn't for me" : listens ? (waiting ? "Say “Hey Cauta”" : "Listening") : "Ready")
        await Reminders.sync(with: pi)
    }

    func answer(yes: Bool) {
        guard let open = question else { return }
        question = nil
        Task { _ = try? await pi.ask("approve/\(open.id)/\(yes ? "yes" : "no")", "POST") }
    }

    func newChat() async {
        await stopAnswer()
        do { try await pi.ask("conversations", "POST"); turns = []; Kept.write([]) } catch { failed(error) }
    }

    func openChat(_ number: Int) async {
        await stopAnswer()
        do { try await pi.ask("conversations/\(number)", "POST"); try await refresh() } catch { failed(error) }
    }

    // MARK: Speaking

    private var voice: (kind: String, speaker: String) { Cauta.voice(choices["voice"] ?? "natural-vox-3") }
    /// One sentence in any voice, to compare them.
    func speech(_ words: String, in name: String) -> Speech { let voice = Cauta.voice(name); return pi.speech(words, voice: voice.kind, speaker: voice.speaker) }
    private static func voice(_ name: String) -> (kind: String, speaker: String) {
        let parts = name.split(separator: "-").map(String.init)
        guard parts.first == "natural" else { return ("vox", "3") }
        return (parts.count > 1 ? parts[1] : "", parts.count > 2 ? parts[2] : "")
    }

    private func wakeVoice() { gate.text("awake \(voice.kind.isEmpty ? "turbo" : voice.kind)") }

    /// A friend came into the picture.
    func greet(_ name: String) { if listens, !waiting, !busy, playing == 0 { sound.save(false); say(["Hey \(name)!", "\(name), good to see you.", "Oh, hi \(name)!"].randomElement()!) } }

    /// The next sentences of an answer that is still being written.
    private func read(_ words: String, last: Bool = false) {
        if !stopped || held != nil { cutter.next(in: words, last: last).forEach(say) }
    }

    private func say(_ words: String) {
        guard listens, !onGlasses, !Rules.readable(words).isEmpty else { return }
        if held != nil { held?.append(words); return }
        spokenLately = Array((spokenLately + Rules.plain(Rules.readable(words))).suffix(120))
        queue.append(pi.speech(words, voice: voice.kind, speaker: voice.speaker))
        playing += 1
        if speaking == nil { speaking = Task { await speakQueue() } }
    }

    private func speakQueue() async {
        while !queue.isEmpty, !Task.isCancelled {
            let speech = queue.removeFirst()
            nowSaying = speech.words
            tells = Rules.readable(speech.words).replacingOccurrences(of: "[*`#]", with: "", options: .regularExpression)
            tellMood()
            // Pieces are handed over ahead of time, so there is no gap between them.
            var first = true
            func play(_ piece: (rate: Double, sound: Data)) {
                if first { sound.prepare(rate: piece.rate); sound.add(Data(count: Int(piece.rate * 0.12) * 2)); first = false }
                sound.add(piece.sound)
            }
            if macIsSilent { speech.cancel() } else {
                let late = Task { try? await Task.sleep(for: .seconds(7)); if !Task.isCancelled { speech.cancel() } }
                defer { late.cancel() }
                do {
                    for try await piece in speech.pieces {
                        if Task.isCancelled { return }
                        late.cancel()
                        play(piece)
                    }
                } catch {}
                if Task.isCancelled { return }
            }
            if first { // asleep, busy or not reachable: better another voice than none
                macIsSilent = true
                spoke.own += 1
                for await piece in OwnVoice.pieces(tells) { if Task.isCancelled { return }; play(piece) }
            }
            await sound.silence(0.02)
            if Task.isCancelled { return }
            spoke.sentences += 1
            playing = max(0, playing - 1)
        }
        speaking = nil
        nowSaying = ""
        lastTalk = .now
        tellMood()
        if spoke.own > 0, !busy { setNote("Your Mac's voice didn't come, so I used this iPhone's") }
        gate.text("sound out \(Sound.outlet), \(spoke.sentences) sentences, \(spoke.own) by the iPhone, \(sound.mended - spoke.mended) restarts")
        spoke = (0, 0, sound.mended)
    }

    private func hush() {
        speaking?.cancel()
        speaking = nil
        queue.forEach { $0.cancel() }
        queue = []
        cutter = Cutter()
        playing = 0
        sound.hush()
        turnTo(1)
        tellMood()
    }

    private func turnTo(_ part: Float, for seconds: Double = 0) {
        louder?.cancel()
        sound.volume(part * Float(choices["loud"].flatMap(Double.init) ?? 1))
        if seconds > 0 { louder = Task { try? await Task.sleep(for: .seconds(seconds)); if !Task.isCancelled { turnTo(1) } } }
    }

    // MARK: Showing

    private func setNote(_ words: String) {
        #if PROBE
        Probe.say("note: \(words), waiting \(waiting), playing \(playing)")
        #endif
        note = words; show()
    }
    private func show() { tellMood(); if listens { Live.shared.show(mood.rawValue, waiting ? "Say “Hey Cauta”" : state, playing > 0 ? tells : hears) } }

    /// The ears must know when Cauta speaks, above all with a copy of your voice.
    private func tellMood() {
        Mix.shared.speaking(playing > 0)
        let speaks = playing > 0 ? (voice == ("vox", "me") ? "speaking mine" : "speaking") : "quiet"
        if speaks != tookSpeaking, listens { tookSpeaking = speaks; gate.text(speaks) }
    }
}

/// The last talk, on this phone only and locked with it, so the app opens without waiting.
private enum Kept {
    private static let file = URL.cachesDirectory.appending(path: "talk.json")
    static func read() -> [Turn] {
        func at(_ row: [String], _ n: Int) -> Date? { row.count > n ? Double(row[n]).map(Date.init(timeIntervalSince1970:)) : nil }
        guard let data = try? Data(contentsOf: file), let rows = try? JSONDecoder().decode([[String]].self, from: data) else { return [] }
        return rows.compactMap { $0.count > 3 ? Turn(number: Int($0[0]) ?? 0, question: $0[1], answer: $0[2], time: at($0, 3) ?? .now, done: at($0, 4)) : nil }
    }
    static func write(_ turns: [Turn]) {
        let data = try? JSONEncoder().encode(turns.suffix(12).map { ["\($0.number)", $0.question, $0.answer, "\($0.time.timeIntervalSince1970)", "\(($0.done ?? $0.time).timeIntervalSince1970)"] })
        try? data?.write(to: file, options: [.atomic, .completeFileProtection])
    }
}

/// The way from the microphone to the Pi. The sound thread and the page both use it.
final class Gate: @unchecked Sendable {
    enum News { case talk, someoneSpeaks, quiet }
    private let lock = NSLock()
    private var line: URLSessionWebSocketTask?
    private var off = false, rests = false
    // While it rests: the usual noise around, how many loud pieces in a row, and the last second, so no word is lost.
    private var floor: Float = 0.004, loudPieces = 0, flows = false, still = 0
    private var kept: [Data] = []

    var muted: Bool {
        get { lock.withLock { off } }
        set { lock.withLock { off = newValue } }
    }
    var saving: Bool {
        get { lock.withLock { rests } }
        set { lock.withLock { rests = newValue; flows = !newValue; still = 0; loudPieces = 0; if newValue { kept = [] } } }
    }
    var quietFor: Double { lock.withLock { Double(still) / 10 } }

    func open(_ new: URLSessionWebSocketTask?) {
        lock.withLock {
            line = new
            if let new { kept.forEach { new.send(.data($0)) { _ in } }; kept = [] }
        }
    }

    func send(_ sound: Data, _ loud: Float) -> News {
        lock.withLock {
            if off { return rests ? .quiet : .talk }
            if rests {
                floor += (loud - floor) * (loud < floor ? 0.3 : 0.01)
                let speech = loud > max(0.006, floor * 2.5)
                loudPieces = speech ? loudPieces + 1 : 0
                still = speech ? 0 : still + 1
                if flows, still > 20 { flows = false } // two seconds of silence: the sentence is over
                if !flows, loudPieces >= 2 { flows = true }
                if !flows { kept.append(sound); if kept.count > 10 { kept.removeFirst() }; return .quiet }
            }
            guard let line else { kept.append(sound); if kept.count > 60 { kept.removeFirst() }; return rests ? .someoneSpeaks : .talk }
            kept.forEach { line.send(.data($0)) { _ in } }
            kept = []
            line.send(.data(sound)) { _ in }
            return rests ? .quiet : .talk
        }
    }
    func text(_ words: String) { lock.withLock { line }?.send(.string(words)) { _ in } }
}

private final class Answered: @unchecked Sendable {
    private let lock = NSLock()
    private var yes = false
    var came: Bool { lock.withLock { yes } }
    func set() { lock.withLock { yes = true } }
}
