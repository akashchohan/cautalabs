// Cauta's reminders are also set on this phone, so they ring even when the app is closed and the Pi is far away.
import UIKit
import UserNotifications

enum Reminders {
    static func allowed() async -> Bool { (try? await UNUserNotificationCenter.current().requestAuthorization(options: [.alert, .sound, .badge])) ?? false }

    static func sync(with pi: Pi) async {
        guard let list = try? await pi.ask("reminders") as? [[String: Any]] else { return }
        let center = UNUserNotificationCenter.current()
        guard await center.notificationSettings().authorizationStatus != .denied else { return }
        if !list.isEmpty { _ = await allowed() }
        var wanted: Set<String> = []
        for item in list {
            guard let number = item["id"] as? Int, let text = item["text"] as? String, let due = (item["due"] as? String).flatMap({ time($0) }) else { continue }
            let name = "cauta-\(number)-\(item["due"] ?? "")"
            wanted.insert(name)
            guard due > .now else { continue }
            let when = Calendar.current.dateComponents([.year, .month, .day, .hour, .minute, .second], from: due)
            try? await center.add(UNNotificationRequest(identifier: name, content: words(text), trigger: UNCalendarNotificationTrigger(dateMatching: when, repeats: false)))
        }
        let old = await center.pendingNotificationRequests().map(\.identifier).filter { $0.hasPrefix("cauta-") && !wanted.contains($0) }
        center.removePendingNotificationRequests(withIdentifiers: old)
    }

    /// Reminders carry your own clock time, everything else the Pi writes down is world time.
    static func time(_ words: String, world: Bool = false) -> Date? {
        let plan = DateFormatter()
        if world { plan.timeZone = .gmt }
        plan.locale = Locale(identifier: "en_US_POSIX")
        plan.dateFormat = "yyyy-MM-dd'T'HH:mm:ss"
        return plan.date(from: String(words.prefix(19)))
    }

    static func tell(_ text: String) async {
        try? await UNUserNotificationCenter.current().add(UNNotificationRequest(identifier: UUID().uuidString, content: words(text), trigger: nil))
    }

    private static func words(_ text: String) -> UNMutableNotificationContent {
        let content = UNMutableNotificationContent()
        content.title = "Cauta"
        content.body = text
        #if !targetEnvironment(simulator)
        content.sound = .default
        #endif
        return content
    }
}

/// Shows them also while the app is open.
final class Notices: NSObject, UNUserNotificationCenterDelegate {
    static let shared = Notices()
    func userNotificationCenter(_ center: UNUserNotificationCenter, willPresent notification: UNNotification) async -> UNNotificationPresentationOptions { [.banner, .sound, .list] }
    func userNotificationCenter(_ center: UNUserNotificationCenter, didReceive response: UNNotificationResponse) async {
        guard let address = response.notification.request.content.userInfo["open"] as? String, let url = URL(string: address) else { return }
        _ = await UIApplication.shared.open(url)
    }
}
