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
            Circle().fill(RadialGradient(colors: [Color.mood(mood).opacity(0.75), .clear], center: .center, startRadius: 0, endRadius: size * 0.5))
            Thread(phase: 0).stroke(LinearGradient(colors: [Color(red: 0.74, green: 1, blue: 0.88), Color.brand[0], Color.brand[2]], startPoint: .topLeading, endPoint: .bottomTrailing), lineWidth: size * 0.075)
            Thread(phase: 1.9).stroke(LinearGradient(colors: [Color(red: 0.92, green: 1, blue: 0.7), Color.brand[3], Color.brand[1]], startPoint: .topLeading, endPoint: .bottomTrailing), lineWidth: size * 0.06)
            Thread(phase: 3.9).stroke(.white, lineWidth: size * 0.03)
        }.frame(width: size, height: size)
    }
}

/// One thread of Cauta's ring, standing still.
struct Thread: Shape {
    let phase: Double
    func path(in place: CGRect) -> Path {
        let radius = place.width * 0.4
        var path = Path()
        for i in 0...90 {
            let at = Double(i) / 90 * 2 * .pi, far = radius * (1 + 0.15 * sin(3 * at + phase) * (0.6 + 0.4 * cos(at - phase)))
            let point = CGPoint(x: place.midX + far * cos(at), y: place.midY + far * sin(at))
            if i == 0 { path.move(to: point) } else { path.addLine(to: point) }
        }
        path.closeSubpath()
        return path
    }
}

/// Ends the talk without opening the app.
private struct Stop: View {
    var body: some View {
        Button(intent: EndIntent()) { Image(systemName: "xmark").font(.headline).frame(width: 42, height: 42).background(.white.opacity(0.16), in: Circle()) }.buttonStyle(.plain).accessibilityLabel("End the talk")
    }
}

struct TalkActivity: Widget {
    var body: some WidgetConfiguration {
        ActivityConfiguration(for: TalkLook.self) { talk in
            HStack(spacing: 16) {
                Mark(mood: talk.state.mood, size: 46)
                VStack(alignment: .leading, spacing: 3) {
                    Text(talk.state.note).font(.system(.headline, design: .rounded))
                    if !talk.state.words.isEmpty { Text(talk.state.words).font(.subheadline).fontDesign(.rounded).foregroundStyle(.secondary).lineLimit(3) }
                }
                Spacer(minLength: 0)
                Stop()
            }
            .padding(18).activityBackgroundTint(.black.opacity(0.55)).activitySystemActionForegroundColor(.white).foregroundStyle(.white)
            .widgetURL(URL(string: "cauta://talk"))
        } dynamicIsland: { talk in
            DynamicIsland {
                DynamicIslandExpandedRegion(.leading) { Mark(mood: talk.state.mood, size: 40).padding(6) }
                DynamicIslandExpandedRegion(.center) { Text(talk.state.note).font(.headline).fontDesign(.rounded).lineLimit(1) }
                DynamicIslandExpandedRegion(.trailing) { Stop().padding(6) }
                DynamicIslandExpandedRegion(.bottom) { Text(talk.state.words).font(.subheadline).fontDesign(.rounded).foregroundStyle(.secondary).lineLimit(3) }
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
