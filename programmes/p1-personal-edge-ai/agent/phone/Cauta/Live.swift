// The talk on the lock screen and in the Dynamic Island.
import ActivityKit
import Foundation

@MainActor
final class Live {
    static let shared = Live()
    private var talk: Activity<TalkLook>?
    private var last = TalkLook.ContentState(mood: "", note: "", words: "")
    private var update: Task<Void, Never>?

    func begin(_ mood: String, _ note: String) {
        guard talk == nil, ActivityAuthorizationInfo().areActivitiesEnabled else { return }
        for old in Activity<TalkLook>.activities { Task { await old.end(nil, dismissalPolicy: .immediate) } } // left from a crash
        last = .init(mood: mood, note: note, words: "")
        talk = try? Activity.request(attributes: TalkLook(), content: .init(state: last, staleDate: nil))
    }

    /// At most about three times a second, always with the newest words.
    func show(_ mood: String, _ note: String, _ words: String) {
        let state = TalkLook.ContentState(mood: mood, note: note, words: String(words.suffix(140)))
        guard state != last, talk != nil else { return }
        last = state
        guard update == nil else { return }
        update = Task {
            try? await Task.sleep(for: .milliseconds(300))
            update = nil
            await talk?.update(.init(state: last, staleDate: nil))
        }
    }

    func end() {
        let old = talk
        talk = nil
        Task { await old?.end(nil, dismissalPolicy: .immediate) }
    }
}
