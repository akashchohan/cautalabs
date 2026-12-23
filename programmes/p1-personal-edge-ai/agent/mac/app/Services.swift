// Runs Cauta's three programs on this Mac (voice, ears, Mac control), and looks up what is ready and allowed.
import AVFoundation
import AppKit
import ServiceManagement
import SwiftUI

enum Ready: Equatable { case yes, no, waiting, unknown }

let support = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/Application Support/Cauta")
let logs = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/Logs")
let inside = Bundle.main.resourceURL!.appendingPathComponent("cauta")
let handsApp = URL(fileURLWithPath: "/Applications/Cauta Hands.app")
let page = URL(string: "http://localhost:8420/")!

/// Runs a program and gives back what it printed. nil: it failed or took too long.
func output(_ program: String, _ words: [String], input: String? = nil, seconds: Double = 15) async -> String? {
    await withCheckedContinuation { done in
        DispatchQueue.global().async {
            let task = Process(), out = Pipe(), into = Pipe()
            task.executableURL = URL(fileURLWithPath: program)
            task.arguments = words
            task.standardOutput = out
            task.standardError = FileHandle.nullDevice
            task.standardInput = input == nil ? FileHandle.nullDevice : into
            guard (try? task.run()) != nil else { return done.resume(returning: nil) }
            if let input {
                into.fileHandleForWriting.write(Data(input.utf8))
                try? into.fileHandleForWriting.close()
            }
            let late = DispatchWorkItem { task.terminate() }
            DispatchQueue.global().asyncAfter(deadline: .now() + seconds, execute: late)
            let data = out.fileHandleForReading.readDataToEndOfFile()
            task.waitUntilExit()
            late.cancel()
            done.resume(returning: task.terminationStatus == 0 ? String(decoding: data, as: UTF8.self) : nil)
        }
    }
}

@MainActor
final class Cauta: ObservableObject {
    static let shared = Cauta()
    enum Part: String, CaseIterable { case helper, voice, ears }

    @Published private(set) var on = false
    @Published private(set) var reached = false // the Pi's page answers
    @Published private(set) var running: Set<Part> = []
    @Published private(set) var ready: [String: Ready] = [:] // by the name of a check
    @Published private(set) var checking = false
    @Published var problem = ""
    @AppStorage("pi") var pi = "cauta@rasp5"
    @AppStorage("wanted") private var wanted = true // was it on when it was closed?

    private var tasks: [Part: Process] = [:]
    private var beat: Timer?
    private var note: URL { support.appendingPathComponent("running.json") }

    var piHost: String { pi.split(separator: "@").last.map(String.init) ?? pi }
    var loginItem: Bool { SMAppService.mainApp.status == .enabled }

    private var ending: DispatchSourceSignal?
    private(set) var leaving = false // really quit, not only close the windows
    func leave() { leaving = true; NSApp.terminate(nil) }

    func begin() {
        signal(SIGTERM, SIG_IGN) // asked to stop from outside: leave as with Quit, so no program stays behind
        ending = DispatchSource.makeSignalSource(signal: SIGTERM, queue: .main)
        ending?.setEventHandler { MainActor.assumeIsolated { Cauta.shared.leave() } }
        ending?.resume()
        for name in ["pointer", "english"] { // the small sign beside the cursor, and what turns Hindi into English
            let program = support.appendingPathComponent(name)
            if FileManager.default.fileExists(atPath: program.path) { continue }
            try? FileManager.default.createDirectory(at: support, withIntermediateDirectories: true)
            try? FileManager.default.copyItem(at: inside.appendingPathComponent(name), to: program)
        }
        if wanted && ProcessInfo.processInfo.environment["CAUTA_APP_STAY_OFF"] == nil { turn(on: true) }
        beat = Timer.scheduledTimer(withTimeInterval: 4, repeats: true) { _ in Task { @MainActor in await Cauta.shared.look() } }
        Task { await look(); await check() }
    }

    // ---- On and off ----

    func turn(on wish: Bool) {
        guard wish != on else { return }
        on = wish
        wanted = wish
        stayAwake(wish)
        if wish {
            Task {
                await endOldOnes()
                for part in Part.allCases where on { start(part) }
            }
        } else {
            stopAll()
        }
    }

    private var awake: NSObjectProtocol?
    /// macOS slows down programs in the background. One that listens for its name must not be; the Mac itself may still sleep.
    private func stayAwake(_ wish: Bool) {
        if let awake { ProcessInfo.processInfo.endActivity(awake) }
        awake = wish ? ProcessInfo.processInfo.beginActivity(options: [.userInitiatedAllowingIdleSystemSleep, .latencyCritical], reason: "Listening for its name") : nil
    }

    /// The same programs may still run: started at login by the older setup, or left by an app that crashed.
    private func endOldOnes() async {
        for part in Part.allCases {
            let name = "com.cauta.\(part.rawValue)"
            _ = await output("/bin/launchctl", ["bootout", "gui/\(getuid())/\(name)"])
            let file = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/LaunchAgents/\(name).plist")
            try? FileManager.default.removeItem(at: file)
        }
        if let data = try? Data(contentsOf: note), let old = try? JSONDecoder().decode([Int32].self, from: data) {
            for id in old {
                let line = await output("/bin/ps", ["-o", "command=", "-p", "\(id)"]) ?? ""
                if line.contains("voice.py") || line.contains("ears.py") || line.contains("helper.py") { kill(id, SIGTERM) }
            }
        }
        try? await Task.sleep(for: .seconds(1))
    }

    /// The programs inside the app, or newer ones that deploy.sh put on this Mac. So most updates need no new app, and
    /// macOS does not ask for the permissions again.
    private var programs: URL {
        let newer = support.appendingPathComponent("programs")
        let own = Bundle.main.infoDictionary?["CFBundleVersion"] as? String ?? ""
        return version(in: newer) > own ? newer : inside
    }
    private func version(in folder: URL) -> String {
        (try? String(contentsOf: folder.appendingPathComponent("version"), encoding: .utf8))?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
    }
    private var runningVersion = ""

    /// New programs have arrived: start again with them.
    private func update() {
        let now = version(in: programs)
        defer { runningVersion = now }
        guard on, !tasks.isEmpty, now != runningVersion else { return }
        stopAll()
        Task {
            try? await Task.sleep(for: .seconds(2))
            for part in Part.allCases where on && tasks[part] == nil { start(part) }
        }
    }

    private func start(_ part: Part) {
        let task = Process(), log = logs.appendingPathComponent("com.cauta.\(part.rawValue).log")
        task.executableURL = URL(fileURLWithPath: "/bin/bash")
        task.arguments = [programs.appendingPathComponent("mac/\(part.rawValue).sh").path]
        var around = ProcessInfo.processInfo.environment
        around["PATH"] = "\(inside.path)/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
        around["CAUTA_PI"] = pi
        around["UV_PROJECT_ENVIRONMENT"] = support.appendingPathComponent("voice-python").path
        around["PYTHONDONTWRITEBYTECODE"] = "1" // nothing may be written into the app, or its seal breaks
        task.environment = around
        if !FileManager.default.fileExists(atPath: log.path) { FileManager.default.createFile(atPath: log.path, contents: nil) }
        if let file = try? FileHandle(forWritingTo: log) {
            _ = try? file.seekToEnd()
            task.standardError = file
        }
        task.standardOutput = FileHandle.nullDevice
        task.terminationHandler = { _ in
            Task { @MainActor in
                let me = Cauta.shared
                guard me.tasks[part] === task else { return }
                me.running.remove(part)
                me.tasks[part] = nil
                try? await Task.sleep(for: .seconds(8)) // it ended by itself, so try again
                if me.on && me.tasks[part] == nil { me.start(part) }
            }
        }
        do {
            try task.run()
            tasks[part] = task
            running.insert(part)
            remember()
        } catch {
            problem = "\(part.rawValue) did not start: \(error.localizedDescription)"
        }
    }

    func stopAll() {
        guard !tasks.isEmpty else { return } // the list may belong to another copy of the app
        let old = tasks.values
        tasks = [:]
        running = []
        old.forEach { $0.terminate() }
        reached = false
        remember()
    }

    private func remember() {
        try? FileManager.default.createDirectory(at: support, withIntermediateDirectories: true)
        try? JSONEncoder().encode(tasks.values.map(\.processIdentifier)).write(to: note)
    }

    // ---- What is ready ----

    func look() async {
        update()
        var question = URLRequest(url: page.appendingPathComponent("ping"))
        question.timeoutInterval = 3
        let answer = try? await URLSession.shared.data(for: question)
        // Without a sign-in it answers "sign in first", which is an answer too.
        reached = (answer?.1 as? HTTPURLResponse) != nil
        ready["microphone"] = microphone()
        ready["login"] = loginItem ? .yes : .no
    }

    func check() async {
        guard !checking else { return }
        checking = true
        defer { checking = false }
        async let far = output("/usr/bin/ssh", ["-o", "BatchMode=yes", "-o", "ConnectTimeout=6", pi, "cd cauta && .venv/bin/python -m core.check"], seconds: 25)
        async let hands = handsMay(ask: false)
        async let apps = automation(ask: false)
        let (may, robots) = (await hands, await apps)
        ready["accessibility"] = may.0
        ready["screen"] = may.1
        ready["apps"] = robots
        ready["models"] = modelsHere()
        await look()
        let told = (await far).flatMap { try? JSONSerialization.jsonObject(with: Data($0.utf8)) as? [String: Bool] }
        for name in ["service", "claude", "gemini", "codex", "camera"] { ready[name] = told.map { $0[name] == true ? .yes : .no } ?? .unknown }
    }

    private func modelsHere() -> Ready {
        let hub = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent(".cache/huggingface/hub")
        let all = [hub.appendingPathComponent("models--mlx-community--chatterbox-turbo-fp16/snapshots"),
                   hub.appendingPathComponent("models--mlx-community--Qwen3-ASR-1.7B-8bit/snapshots"),
                   support.appendingPathComponent("ears/turn.onnx")]
        return all.allSatisfy { FileManager.default.fileExists(atPath: $0.path) } ? .yes : .no
    }

    // ---- Permissions. macOS asks each question itself; the app only brings you to it ----

    private func microphone() -> Ready {
        switch AVCaptureDevice.authorizationStatus(for: .audio) {
        case .authorized: .yes
        case .notDetermined: .waiting
        default: .no
        }
    }

    func allowMicrophone() async {
        if AVCaptureDevice.authorizationStatus(for: .audio) == .notDetermined {
            _ = await AVCaptureDevice.requestAccess(for: .audio)
        } else if microphone() != .yes {
            openSettings("Privacy_Microphone")
        }
        await look()
    }

    func handsMay(ask: Bool) async -> (Ready, Ready) {
        let program = handsApp.appendingPathComponent("Contents/MacOS/CautaHands").path
        guard FileManager.default.isExecutableFile(atPath: program) else { return (.no, .no) }
        let told = await output(program, [], input: "{\"id\":1,\"do\":\"\(ask ? "ask" : "may")\"}\n", seconds: 8)
        let facts = told.flatMap { try? JSONSerialization.jsonObject(with: Data($0.utf8)) as? [String: Any] } ?? [:]
        return (facts["accessibility"] as? Bool == true ? .yes : .no, facts["screen"] as? Bool == true ? .yes : .no)
    }

    func allowHands(_ pane: String) async {
        if !FileManager.default.fileExists(atPath: handsApp.path) {
            try? FileManager.default.copyItem(at: inside.appendingPathComponent("Cauta Hands.app"), to: handsApp)
            _ = await output("/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister", ["-f", handsApp.path])
        }
        _ = await handsMay(ask: true)
        openSettings(pane)
    }

    nonisolated static let robots = [("Safari", "com.apple.Safari"), ("Chrome", "com.google.Chrome"), ("Finder", "com.apple.finder"), ("System Events", "com.apple.systemevents")]

    /// May Cauta steer these apps? Only programs that run can be asked about.
    func automation(ask: Bool) async -> Ready {
        await withCheckedContinuation { done in
            DispatchQueue.global().async {
                var answers: [Ready] = []
                for (_, id) in Cauta.robots {
                    guard let where_ = NSWorkspace.shared.urlForApplication(withBundleIdentifier: id) else { continue }
                    if ask, NSRunningApplication.runningApplications(withBundleIdentifier: id).isEmpty {
                        let quietly = NSWorkspace.OpenConfiguration()
                        quietly.activates = false
                        let opened = DispatchSemaphore(value: 0)
                        NSWorkspace.shared.openApplication(at: where_, configuration: quietly) { _, _ in opened.signal() }
                        _ = opened.wait(timeout: .now() + 5)
                    }
                    let target = NSAppleEventDescriptor(bundleIdentifier: id)
                    switch AEDeterminePermissionToAutomateTarget(target.aeDesc, typeWildCard, typeWildCard, ask) {
                    case noErr: answers.append(.yes)
                    case OSStatus(errAEEventNotPermitted): answers.append(.no)
                    default: answers.append(.waiting) // not asked yet, or not open
                    }
                }
                done.resume(returning: answers.contains(.no) ? .no : answers.contains(.waiting) ? .waiting : .yes)
            }
        }
    }

    func allowApps() async {
        if await automation(ask: true) == .no { openSettings("Privacy_Automation") }
        await check()
    }

    func setLogin(_ wish: Bool) {
        do { wish ? try SMAppService.mainApp.register() : try SMAppService.mainApp.unregister() } catch { problem = error.localizedDescription }
        ready["login"] = loginItem ? .yes : .no
    }

    func openSettings(_ pane: String) {
        NSWorkspace.shared.open(URL(string: "x-apple.systempreferences:com.apple.preference.security?\(pane)")!)
    }

    /// Sign-ins happen in the company's own program, in Terminal. Cauta never sees them.
    func inTerminal(_ command: String) {
        let file = support.appendingPathComponent("sign-in.command")
        let words = "#!/bin/bash\nclear\n\(command)\necho\necho 'You can close this window now.'\n"
        guard (try? words.write(to: file, atomically: true, encoding: .utf8)) != nil else { return }
        try? FileManager.default.setAttributes([.posixPermissions: 0o700], ofItemAtPath: file.path)
        NSWorkspace.shared.open(file)
    }
}
