// What Cauta may do on this iPhone when you ask for it. iOS itself asks you before the calendar, the place and a call.
import CoreLocation
import EventKit
import UIKit
import UserNotifications

@MainActor
enum Hands {
    static func work(_ job: [String: Any]) async -> [String: Any] {
        let words = job["words"] as? String ?? ""
        do {
            switch job["do"] as? String {
            case "look":
                guard UIApplication.shared.applicationState == .active else { throw Problem(words: "The iPhone is locked or in another app, so its camera is off. Ask the user to open Cauta") }
                guard let picture = await Eyes.shared.glance() else { throw Problem(words: "The camera is not allowed. The user can allow it in Settings > Apps > Cauta") }
                return ["picture": picture.base64EncodedString()]
            case "open": return ["text": try await open(words)]
            case "shortcut":
                var link = URLComponents(string: "shortcuts://run-shortcut")!
                link.queryItems = [URLQueryItem(name: "name", value: words)]
                return ["text": try await open(link.url!.absoluteString)]
            case "location": return ["text": try await Place().now()]
            case "calendar": return ["text": try await events(days: job["days"] as? Double ?? 2)]
            case "add_event": return ["text": try await add(words, at: job["when"] as? String ?? "", minutes: job["minutes"] as? Double ?? 60)]
            case "battery":
                let phone = UIDevice.current
                return ["text": "\(Int(phone.batteryLevel * 100))%\(phone.batteryState == .unplugged ? "" : ", charging")\(ProcessInfo.processInfo.isLowPowerModeEnabled ? ", Low Power Mode" : "")", "ear": await Ear.shared.short]
            case "copy": UIPasteboard.general.string = words; return ["text": "It is on the iPhone's clipboard."]
            default: throw Problem(words: "This version of the app cannot do that yet")
            }
        } catch { return ["error": error.localizedDescription] }
    }

    /// iOS opens another app only from an open one. In your pocket you get a notice instead; a tap on it does it.
    private static func open(_ address: String) async throws -> String {
        guard let url = URL(string: address), let kind = url.scheme?.lowercased(), !["cauta", "file", "javascript", "data"].contains(kind) else { throw Problem(words: "That address does not work") }
        guard UIApplication.shared.applicationState == .active else {
            let notice = UNMutableNotificationContent()
            notice.title = "Cauta"
            notice.body = "Tap to open \(url.host() ?? kind)"
            notice.sound = .default
            notice.userInfo = ["open": address]
            try await UNUserNotificationCenter.current().add(UNNotificationRequest(identifier: UUID().uuidString, content: notice, trigger: nil))
            return "The iPhone is locked or in another app, so there is a notification; the user taps it to open this."
        }
        guard await UIApplication.shared.open(url) else { throw Problem(words: "No app on the iPhone opens \(kind)") }
        return "Opened on the iPhone."
    }

    private static let store = EKEventStore()
    private static func calendar() async throws {
        guard (try? await store.requestFullAccessToEvents()) == true else { throw Problem(words: "The calendar is not allowed. The user can allow it in Settings > Apps > Cauta") }
    }
    private static func events(days: Double) async throws -> String {
        try await calendar()
        let from = Calendar.current.startOfDay(for: .now), found = store.events(matching: store.predicateForEvents(withStart: from, end: from.addingTimeInterval(max(1, days) * 86_400), calendars: nil))
        let rows = found.prefix(60).map { "\($0.startDate.formatted(.dateTime.weekday().day().month().hour().minute()))\($0.isAllDay ? " all day" : " to \($0.endDate.formatted(.dateTime.hour().minute()))"): \($0.title ?? "")\($0.location.map { $0.isEmpty ? "" : " (\($0))" } ?? "")" }
        return rows.isEmpty ? "Nothing in the calendar." : rows.joined(separator: "\n")
    }
    private static func add(_ title: String, at when: String, minutes: Double) async throws -> String {
        let reads = DateFormatter()
        reads.locale = Locale(identifier: "en_US_POSIX")
        reads.dateFormat = "yyyy-MM-dd'T'HH:mm"
        guard !title.isEmpty, let start = reads.date(from: String(when.prefix(16))) else { throw Problem(words: "An event needs a title and a time like 2026-12-31T18:30") }
        try await calendar()
        let event = EKEvent(eventStore: store)
        event.title = title
        event.startDate = start
        event.endDate = start.addingTimeInterval(max(5, minutes) * 60)
        event.calendar = store.defaultCalendarForNewEvents
        try store.save(event, span: .thisEvent)
        return "Added: \(title), \(start.formatted(date: .abbreviated, time: .shortened))."
    }
}

/// Where the phone is now, asked once.
@MainActor
private final class Place: NSObject, @preconcurrency CLLocationManagerDelegate {
    private let manager = CLLocationManager()
    private var done: CheckedContinuation<CLLocation, Error>?

    func now() async throws -> String {
        manager.delegate = self
        manager.desiredAccuracy = kCLLocationAccuracyHundredMeters
        let place: CLLocation = try await withCheckedThrowingContinuation { done = $0; locationManagerDidChangeAuthorization(manager) }
        let known = try? await CLGeocoder().reverseGeocodeLocation(place).first
        return [known?.name, known?.locality, known?.country].compactMap(\.self).joined(separator: ", ") + " (\(place.coordinate.latitude.formatted(.number.precision(.fractionLength(4)))), \(place.coordinate.longitude.formatted(.number.precision(.fractionLength(4)))))"
    }
    func locationManagerDidChangeAuthorization(_ manager: CLLocationManager) {
        guard done != nil else { return }
        switch manager.authorizationStatus {
        case .notDetermined: manager.requestWhenInUseAuthorization()
        case .denied, .restricted: finish(.failure(Problem(words: "The place is not allowed. The user can allow it in Settings > Apps > Cauta")))
        default: manager.requestLocation()
        }
    }
    func locationManager(_ manager: CLLocationManager, didUpdateLocations found: [CLLocation]) { if let last = found.last { finish(.success(last)) } }
    func locationManager(_ manager: CLLocationManager, didFailWithError error: Error) { finish(.failure(Problem(words: "The iPhone doesn't know where it is just now"))) }
    private func finish(_ result: Result<CLLocation, Error>) { done?.resume(with: result); done = nil }
}
