// The talk on the lock screen and in the Dynamic Island, and a button for the lock screen and Control Center.
import ActivityKit
import AppIntents
import SwiftUI
import WidgetKit

@main
struct Widgets: WidgetBundle {
    var body: some Widget {
        TalkActivity()
        TalkButton()
    }
}

struct Mark: View {
    let mood: String
    var size: CGFloat = 26
    var body: some View {
        ZStack {
            Circle().stroke(AngularGradient(colors: Color.brand + [Color.brand[0]], center: .center), lineWidth: size * 0.14)
            Circle().fill(Color.mood(mood)).padding(size * 0.32)
        }.frame(width: size, height: size)
    }
}

struct TalkActivity: Widget {
    var body: some WidgetConfiguration {
        ActivityConfiguration(for: TalkLook.self) { talk in
            HStack(spacing: 16) {
                Mark(mood: talk.state.mood, size: 46)
                VStack(alignment: .leading, spacing: 3) {
                    Text(talk.state.note).font(.headline)
                    if !talk.state.words.isEmpty { Text(talk.state.words).font(.subheadline).foregroundStyle(.secondary).lineLimit(3) }
                }
                Spacer(minLength: 0)
            }
            .padding(18).activityBackgroundTint(.black.opacity(0.55)).activitySystemActionForegroundColor(.white).foregroundStyle(.white)
            .widgetURL(URL(string: "cauta://talk"))
        } dynamicIsland: { talk in
            DynamicIsland {
                DynamicIslandExpandedRegion(.leading) { Mark(mood: talk.state.mood, size: 40).padding(6) }
                DynamicIslandExpandedRegion(.center) { Text(talk.state.note).font(.headline).lineLimit(1) }
                DynamicIslandExpandedRegion(.bottom) { Text(talk.state.words).font(.subheadline).foregroundStyle(.secondary).lineLimit(3) }
            } compactLeading: { Mark(mood: talk.state.mood, size: 22) } compactTrailing: {
                Image(systemName: talk.state.mood == "speaking" ? "waveform" : talk.state.mood == "waiting" ? "ear" : "mic.fill").foregroundStyle(Color.mood(talk.state.mood))
            } minimal: { Mark(mood: talk.state.mood, size: 20) }
            .widgetURL(URL(string: "cauta://talk"))
        }
    }
}

struct TalkButton: ControlWidget {
    var body: some ControlWidgetConfiguration {
        StaticControlConfiguration(kind: "cauta.talk") { ControlWidgetButton(action: TalkIntent()) { Label("Talk to Cauta", systemImage: "waveform.circle") } }
            .displayName("Talk to Cauta")
    }
}
