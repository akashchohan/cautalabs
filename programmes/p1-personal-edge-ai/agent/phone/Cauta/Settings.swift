// What you change often: the voice, how it listens, who answers. The Mac app and every browser follow the shared ones.
import AVFoundation
import SwiftUI

struct Speaker: Identifiable, Hashable {
    let id: String, name: String, about: String
    static let all = [
        Speaker(id: "natural-turbo-5", name: "Deep, quick", about: "A calm, deep man. Starts the soonest."),
        Speaker(id: "natural-vox-3", name: "Deep, studio", about: "The same man in studio sound."),
        Speaker(id: "natural-vox-4", name: "Warm, studio", about: "A younger man, easygoing."),
        Speaker(id: "natural-vox-5", name: "Indian woman, soft", about: "Young and warm, says hmm and umm."),
        Speaker(id: "natural-vox-6", name: "Indian woman, low", about: "Calm and close, says hmm and umm."),
        Speaker(id: "natural-vox-7", name: "Indian woman, lively", about: "Playful, says hmm and umm."),
        Speaker(id: "natural-vox-8", name: "Indian woman, gentle", about: "Rich and caring, says hmm and umm."),
        Speaker(id: "natural-vox-1", name: "Woman, studio", about: "Natural pauses."),
        Speaker(id: "natural-vox-me", name: "My voice", about: "The copy of your own voice."),
        Speaker(id: "natural", name: "Simple", about: "Quick and plain."),
    ]
}

struct SettingsView: View {
    @Environment(Cauta.self) private var cauta
    @Environment(\.dismiss) private var dismiss
    @State private var touch = Touch.on
    @State private var loud = 1.0
    @State private var pace = 1.0
    @State private var status: [String: Any] = [:]
    @State private var name = ""
    @State private var town = ""
    @State private var all = false
    @State private var note = ""
    @State private var sample = Sample()
    @State private var devices: [Device] = []

    var body: some View {
        @Bindable var cauta = cauta
        NavigationStack {
            List {
                Group {
                Section {
                    ForEach([Device.phone] + devices) { DeviceRow(device: $0) }
                    EarRows()
                } header: { head("Your devices") }
                Section {
                    ForEach(Speaker.all) { speaker in
                        HStack(spacing: 14) {
                            Button { Touch.step(); cauta.choose("voice", speaker.id) } label: {
                                HStack(spacing: 14) {
                                    Image(systemName: voice == speaker.id ? "checkmark.circle.fill" : "circle").font(.title2).foregroundStyle(voice == speaker.id ? Color.brand[1] : Color.soft)
                                    VStack(alignment: .leading, spacing: 2) { Text(speaker.name).font(.read); Text(speaker.about).font(.cauta(.subheadline, .regular)).foregroundStyle(Color.soft) }
                                    Spacer(minLength: 0)
                                }.contentShape(Rectangle())
                            }.buttonStyle(.plain).accessibilityAddTraits(voice == speaker.id ? .isSelected : [])
                            Button { Touch.tap(); Task { await sample.play(speaker, cauta) } } label: { Image(systemName: sample.playing == speaker.id ? "waveform" : "play.fill").symbolEffect(.variableColor.iterative, isActive: sample.playing == speaker.id).font(.headline).frame(width: 44, height: 44).background(.primary.opacity(0.08), in: Circle()) }.buttonStyle(.plain).disabled(cauta.listens && !cauta.waiting).accessibilityLabel("Hear \(speaker.name)")
                        }.padding(.vertical, 4)
                    }
                    slide("Loudness", "\(Int((loud * 100).rounded()))%", $loud, 0.4...2.5, 0.1, "loud")
                    slide("Pace", pace == 1 ? "normal" : String(format: "%.2f×", pace), $pace, 0.7...1.5, 0.05, "pace")
                } header: { head("Voice") } footer: { Text(sample.trouble.isEmpty ? "Tap the triangle to hear a voice. The first time takes a few seconds." : sample.trouble).font(.cauta(.footnote, .regular)) }
                Section {
                    Toggle("Keep listening for “Cauta”", isOn: $cauta.stays)
                    Toggle("Answers only on my glasses", isOn: $cauta.onGlasses)
                    Toggle("Feel taps and answers", isOn: $touch).onChange(of: touch) { _, now in Touch.on = now; Touch.go() }
                } header: { head("On this iPhone") }
                Section {
                    choice("Model", status["models"] as? [String] ?? [], "model")
                    choice("Thinking", (status["efforts"] as? [String: [String]])?[status["model"] as? String ?? "auto"] ?? [], "effort")
                } header: { head("Who answers") } footer: { if !cauta.spent.isEmpty { Text(cauta.spent).font(.cauta(.footnote, .regular)) } }
                Section {
                    field("Your name", "What Cauta calls you", $name, "name")
                    field("Your town", "For the weather", $town, "town")
                } header: { head("You") } footer: { if !note.isEmpty { Text(note).font(.cauta(.footnote, .regular)) } }
                Section { Button { Touch.tap(); all = true } label: { Label("Friends, diary, accounts and more", systemImage: "ellipsis.circle") }.tint(.primary) }
                }.listRowBackground(Color.primary.opacity(0.07))
            }
            .font(.read)
            .scrollContentBackground(.hidden).background { Aurora(mood: .off) }.tint(Color.brand[1])
            .navigationTitle("Settings").navigationBarTitleDisplayMode(.inline)
            .toolbar { ToolbarItem(placement: .topBarTrailing) { Button("Close", systemImage: "xmark") { Touch.tap(); dismiss() }.tint(.primary) } }
            .fullScreenCover(isPresented: $all) { WebCorner(corner: .settings).environment(cauta) }
        }
        .task {
            loud = Double(cauta.choices["loud"] ?? "") ?? 1
            pace = Double(cauta.choices["pace"] ?? "") ?? 1
            let pi = cauta.pi
            async let mine = try? pi.ask("devices")
            let list = Device.list(await mine)
            withAnimation(.silk) { devices = list }
            guard let now = try? await cauta.pi.ask("status") as? [String: Any] else { note = "Your Pi doesn't answer. Is Tailscale switched on?"; return }
            status = now
            name = now["name"] as? String ?? ""
            town = now["town"] as? String ?? ""
        }
        .onDisappear { sample.stop() }
    }

    private var voice: String { cauta.choices["voice"] ?? "natural-vox-3" }
    private func head(_ words: String) -> some View { Text(words).font(.small) }

    private func slide(_ name: String, _ shown: String, _ value: Binding<Double>, _ range: ClosedRange<Double>, _ step: Double, _ key: String) -> some View {
        VStack(spacing: 6) {
            HStack { Text(name); Spacer(); Text(shown).foregroundStyle(Color.soft).monospacedDigit() }
            Slider(value: value, in: range, step: step) { Text(name) } onEditingChanged: { if !$0 { cauta.choose(key, String(format: "%g", (value.wrappedValue * 100).rounded() / 100)) } }
                .onChange(of: value.wrappedValue) { Touch.step() }
        }.padding(.vertical, 6)
    }
    private func choice(_ words: String, _ offered: [String], _ key: String) -> some View {
        Picker(words, selection: Binding { status[key] as? String ?? "auto" } set: { new in
            Touch.step()
            Task {
                do { try await cauta.pi.ask("choice/\(key)/\(new)", "PUT"); status = try await cauta.pi.ask("status") as? [String: Any] ?? status } catch { note = error.localizedDescription; Touch.bad() }
            }
        }) { ForEach(offered.isEmpty ? ["auto"] : offered, id: \.self) { Text($0 == "auto" ? "Cauta decides" : $0 == "xhigh" ? "Very high" : $0.capitalized).tag($0) } }
    }
    private func field(_ words: String, _ hint: String, _ value: Binding<String>, _ key: String) -> some View {
        HStack { Text(words); TextField(hint, text: value).multilineTextAlignment(.trailing).submitLabel(.done).onSubmit { keep(key, value.wrappedValue) } }
    }
    private func keep(_ key: String, _ value: String) {
        Task { do { try await cauta.pi.tell("owner", "PUT", [key: value]); note = "Saved."; Touch.good() } catch { note = "I couldn't save that. Use up to 40 letters."; Touch.bad() } }
    }
}

/// One sentence in a voice, to compare them.
@MainActor @Observable
final class Sample {
    private(set) var playing = ""
    private(set) var trouble = ""
    @ObservationIgnored private var player: AVAudioPlayer?
    @ObservationIgnored private var speech: Speech?

    func play(_ speaker: Speaker, _ cauta: Cauta) async {
        stop()
        (playing, trouble) = (speaker.id, "")
        let speech = cauta.speech("Hmm, let me think... umm, yeah. I'm Cauta, and this is how I sound when we talk.", in: speaker.id)
        self.speech = speech
        do {
            var sound = Data(), rate = 24_000.0
            for try await piece in speech.pieces { sound.append(piece.sound); rate = piece.rate }
            guard playing == speaker.id else { return }
            if !cauta.listens { try? AVAudioSession.sharedInstance().setCategory(.playback, options: .mixWithOthers) }
            player = try AVAudioPlayer(data: Sample.file(sound, Int(rate)))
            player?.play()
            try? await Task.sleep(for: .seconds(player?.duration ?? 0))
        } catch { trouble = "That voice doesn't answer. Is your Mac on?" }
        if playing == speaker.id { playing = "" }
    }
    func stop() { speech?.cancel(); player?.stop(); playing = "" }

    /// Bare sound with the 44 letters in front that make it a WAV file.
    private static func file(_ sound: Data, _ rate: Int) -> Data {
        var file = Data()
        func text(_ words: String) { file.append(Data(words.utf8)) }
        func number(_ n: Int, _ size: Int) { for i in 0..<size { file.append(UInt8(n >> (i * 8) & 255)) } }
        text("RIFF"); number(36 + sound.count, 4); text("WAVEfmt "); number(16, 4); number(1, 2); number(1, 2)
        number(rate, 4); number(rate * 2, 4); number(2, 2); number(16, 2); text("data"); number(sound.count, 4)
        return file + sound
    }
}
