import AppIntents
import BackgroundTasks
import SwiftUI
import UserNotifications

@main
struct CautaApp: App {
    @State private var cauta = Cauta.shared
    @Environment(\.scenePhase) private var phase

    init() {
        UNUserNotificationCenter.current().delegate = Notices.shared
        roundLetters()
    }

    var body: some Scene {
        WindowGroup {
            Group { if cauta.signedIn { Home() } else { SignIn() } }
                .environment(cauta)
                .tint(Color.brand[1]).font(.read)
                .onReceive(NotificationCenter.default.publisher(for: .talk)) { _ in Task { await cauta.beginTalk() } }
                .onOpenURL { if $0.host() == "talk" { Task { await cauta.beginTalk() } } }
        }
        .onChange(of: phase, initial: true) { _, now in
            #if PROBE
            Probe.say("app \(now)"); if now == .active { Probe.shared.begin() }
            #endif
            Level.shared.seen = now == .active
            if now == .active { cauta.cameBack(); Talks.shared.send(); Task { await cauta.open() }; Task { await cauta.waitForName() } }
            if now == .background {
                BGTaskScheduler.shared.cancelAllTaskRequests()
                if cauta.stays { // fetch new reminders now and then, whenever iOS allows it
                    let later = BGAppRefreshTaskRequest(identifier: "refresh")
                    later.earliestBeginDate = .now + 1800
                    try? BGTaskScheduler.shared.submit(later)
                }
                cauta.wentToPocket()
            }
        }
        .backgroundTask(.appRefresh("refresh")) { await Reminders.sync(with: Cauta.shared.pi) }
    }
}

/// "Hey Siri, talk to Cauta", the Shortcuts app, a double tap on the back of the phone.
struct Phrases: AppShortcutsProvider {
    static var appShortcuts: [AppShortcut] {
        AppShortcut(intent: TalkIntent(), phrases: ["Talk to \(.applicationName)", "Open \(.applicationName)", "Start \(.applicationName)"], shortTitle: "Talk", systemImageName: "waveform")
    }
}
