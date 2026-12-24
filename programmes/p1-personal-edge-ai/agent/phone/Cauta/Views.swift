import SwiftUI

extension View {
    /// Apple's own glass where it exists, else a soft material.
    @ViewBuilder func glass(_ shape: some Shape) -> some View {
        if #available(iOS 26, *) { glassEffect(.regular.interactive(), in: shape) }
        else { background(.ultraThinMaterial, in: shape).overlay(shape.stroke(.primary.opacity(0.1))) }
    }
}

extension View {
    /// A table wider than the phone goes out softly on the right while there is more of it.
    @ViewBuilder func fadesAtEnd() -> some View { if #available(iOS 18, *) { modifier(FadeAtEnd()) } else { self } }
}
@available(iOS 18, *)
private struct FadeAtEnd: ViewModifier {
    @State private var more = false
    func body(content: Content) -> some View {
        content.onScrollGeometryChange(for: Bool.self) { $0.contentSize.width - $0.contentOffset.x > $0.containerSize.width + 6 } action: { more = $1 }
            .mask { HStack(spacing: 0) { Color.black; LinearGradient(colors: [.black, .black.opacity(more ? 0 : 1)], startPoint: .leading, endPoint: .trailing).frame(width: 44) }.animation(.smooth, value: more) }
    }
}

/// Behind everything: one plain, quiet colour.
struct Plain: View {
    var beam = false // one light from the corner, on the start page. It stands still, so it costs no battery
    @Environment(\.colorScheme) private var scheme
    @Environment(\.accessibilityReduceMotion) private var still
    var body: some View {
        ZStack {
            Color.page
            // Soft lights behind the glass. They drift only on the start page and while you talk, five pictures a second.
            TimelineView(.animation(minimumInterval: 1 / 5, paused: !beam || still || ProcessInfo.processInfo.isLowPowerModeEnabled)) { now in
                let at = now.date.timeIntervalSinceReferenceDate / 60 * .pi, strong = scheme == .dark ? 0.17 : 0.13
                Canvas { pen, size in
                    for (n, (x, y, colour)) in [(0.05, 0.12, Color.brand[1]), (0.95, 0.62, Color.brand[2]), (0.3, 0.98, Color.brand[0])].enumerated() {
                        let r = size.width * 0.85, turn = at + Double(n) * 2.1
                        let c = CGPoint(x: size.width * (x + 0.22 * sin(turn)), y: size.height * (y + 0.1 * cos(turn * 0.8)))
                        pen.fill(Path(ellipseIn: CGRect(x: c.x - r, y: c.y - r, width: r * 2, height: r * 2)), with: .radialGradient(Gradient(colors: [colour.opacity(strong), colour.opacity(0)]), center: c, startRadius: 0, endRadius: r))
                    }
                }
            }
            AngularGradient(stops: [(85, 0), (98, 0.5), (107, 0.05), (119, 1), (131, 0.08), (143, 0.6), (160, 0)].map { .init(color: Color.brand[1].opacity($0.1 * (scheme == .dark ? 0.6 : 0.36)), location: $0.0 / 360) }, center: UnitPoint(x: 1.02, y: -0.03))
                .blur(radius: 16).mask { RadialGradient(colors: [.black, .black.opacity(0.4), .clear], center: .topTrailing, startRadius: 0, endRadius: 620) }
                .opacity(beam ? 1 : 0).animation(.smooth(duration: 0.8), value: beam)
        }.ignoresSafeArea()
    }
}

/// Something that breathes, ten pictures a second: as smooth to the eye as sixty when it is this slow, and the glass above
/// it is blurred again only that often. An endless animation of SwiftUI runs at the full speed of the screen.
struct Breath<Content: View>: View {
    var seconds = 5.2
    @ViewBuilder let content: (Double) -> Content // 0 to 1
    @Environment(\.accessibilityReduceMotion) private var still
    var body: some View {
        TimelineView(.animation(minimumInterval: 1 / 10, paused: still || ProcessInfo.processInfo.isLowPowerModeEnabled)) { now in
            content(still ? 0.7 : 0.5 - 0.5 * cos(now.date.timeIntervalSinceReferenceDate * 2 * .pi / seconds))
        }
    }
}

/// The message box is lit from the left, softly, and the light comes and goes.
struct Lit: ViewModifier {
    func body(content: Content) -> some View {
        let shape = RoundedRectangle(cornerRadius: 29, style: .continuous), green = Color.brand[1]
        content
            .overlay(shape.strokeBorder(LinearGradient(stops: [.init(color: green, location: 0), .init(color: green.opacity(0.3), location: 0.3), .init(color: .clear, location: 0.6), .init(color: green.opacity(0.2), location: 1)], startPoint: .leading, endPoint: .trailing), lineWidth: 1.3).allowsHitTesting(false))
            .background(alignment: .bottomLeading) {
                Breath { on in EllipticalGradient(colors: [green, green.opacity(0.45), green.opacity(0)], center: .center).frame(width: 290, height: 100).opacity(0.14 + 0.24 * on) }.offset(x: -30, y: 42)
            }
    }
}

// MARK: The first time

struct SignIn: View {
    @Environment(Cauta.self) private var cauta
    @State private var address = Cauta.shared.pi.base.absoluteString
    @State private var password = ""
    @State private var trouble = ""
    @State private var busy = false
    @State private var line: (good: Bool, words: String)?
    @FocusState private var typing: Bool

    var body: some View {
        ZStack {
            Plain()
            ScrollView {
                VStack(spacing: 22) {
                    Ring(mood: busy ? .cloud : .waiting).frame(width: 210).padding(.top, 40)
                    Wordmark(high: 46).padding(.bottom, 6)
                    Text("Your own agent, on your own Pi.\nSwitch Tailscale on, then sign in.").font(.read).foregroundStyle(Color.soft).multilineTextAlignment(.center)
                    VStack(spacing: 14) {
                        TextField("Address of your Pi", text: $address).textInputAutocapitalization(.never).autocorrectionDisabled().keyboardType(.URL).field()
                        SecureField("Cauta's password", text: $password).textContentType(.password).focused($typing).submitLabel(.go).onSubmit(go).field()
                    }.padding(.top, 10)
                    Label(line?.words ?? "Looking for your Pi", systemImage: line == nil ? "ellipsis" : line!.good ? "checkmark.circle.fill" : "exclamationmark.circle").font(.small)
                        .foregroundStyle(line?.good == true ? Color.brand[1] : line == nil ? Color.soft : .orange).multilineTextAlignment(.center).contentTransition(.opacity).animation(.smooth, value: line?.words)
                    if !trouble.isEmpty { Text(trouble).foregroundStyle(.red).font(.small).multilineTextAlignment(.center) }
                    Button(action: go) { Text(busy ? "Signing in" : "Sign in").font(.grand(20)).frame(maxWidth: .infinity).padding(.vertical, 17) }
                        .foregroundStyle(Color.page).background(Color.accent, in: Capsule())
                        .disabled(busy || password.isEmpty).opacity(password.isEmpty ? 0.5 : 1)
                    Text("Your password goes only to your Pi and is not kept on this phone.").font(.cauta(.footnote, .regular)).foregroundStyle(Color.soft).multilineTextAlignment(.center)
                }.padding(26)
            }.scrollDismissesKeyboard(.interactively)
        }
        .task(id: address) { // looks again when you change the address, and every few seconds until your Pi answers
            try? await Task.sleep(for: .milliseconds(line == nil ? 0 : 600))
            while !Task.isCancelled {
                async let known = address == Pi.usual ? "" : cauta.pi.trouble(at: Pi.usual)
                let wrong = await cauta.pi.trouble(at: address)
                if Task.isCancelled { return }
                if wrong != nil, await known == nil, !Task.isCancelled { address = Pi.usual; return } // a wrong digit: the number this app was built with answers
                line = (wrong == nil, wrong ?? "Your Pi answers")
                try? await Task.sleep(for: .seconds(wrong == nil ? 30 : 3))
            }
        }
    }

    private func go() {
        guard !busy, !password.isEmpty else { return }
        busy = true
        trouble = ""
        Task {
            do { try await cauta.pi.signIn(address: address, password: password); password = ""; cauta.signedIn = true; await cauta.open() }
            catch { trouble = error.localizedDescription }
            busy = false
        }
    }
}

private extension View {
    func field() -> some View { font(.read).padding(.horizontal, 20).padding(.vertical, 16).glass(Capsule()) }
}

// MARK: The conversation

struct Home: View {
    @Environment(Cauta.self) private var cauta
    @State private var text = ""
    @State private var place: Spot?
    @State private var panel = false
    @State private var shown = 12 // so many turns are on the page
    @State private var talks = Talks.shared
    @State private var work = Work.shared
    @FocusState private var typing: Bool
    @Namespace private var space

    var body: some View {
        @Bindable var cauta = cauta
        ZStack {
            Plain(beam: fresh || cauta.talking)
            if cauta.talking { TalkView(space: space).transition(.opacity) } else {
                Drawer(open: $panel, go: go) {
                    VStack(spacing: 0) {
                        top
                        if fresh { welcome } else { talk }
                        bottom
                    }
                }.transition(.opacity)
            }
        }
        .animation(.glide, value: cauta.talking) // the ring glides from one place to the other
        .animation(.silk, value: fresh)
        .fullScreenCover(isPresented: $cauta.looking) { LiveView().environment(cauta) }
        .fullScreenCover(item: $place) { place in
            Group {
                switch place {
                case .room: WebCorner(corner: .camera)
                case .write: TalksView()
                case .learn: LearnView()
                case .work: WorkView()
                case .memory: MemoryView()
                case .light: LightView()
                default: SettingsView()
                }
            }.environment(cauta)
        }
        .opensFiles()
        .onChange(of: panel) { typing = false }
        .onChange(of: cauta.mood) { old, new in feel(old, new) }
        .onChange(of: cauta.question?.id) { _, new in if new != nil { Touch.ask() } }
        .onChange(of: cauta.trouble) { _, new in if !new.isEmpty { Touch.bad() } }
    }

    /// Your hand knows what Cauta does without looking: it listens, it thinks, it speaks.
    private func feel(_ old: Cauta.Mood, _ new: Cauta.Mood) {
        switch new {
        case .listening where old != .speaking: Touch.go()
        case .cloud, .speaking: if cauta.listens { Touch.breath() }
        default: break
        }
    }

    private func go(_ to: Spot) { if to == .camera { cauta.looking = true } else { place = to } }

    private var top: some View {
        HStack(spacing: 10) {
            Button { withAnimation(.panel) { panel = true } } label: { Image(systemName: "line.3.horizontal").font(.title3.weight(.medium)).frame(width: 48, height: 48).glass(Circle()) }.accessibilityLabel("Side panel")
            Button { typing = false; Task { await cauta.pressRing() } } label: {
                HStack(spacing: 9) {
                    Ring(mood: cauta.mood, loud: cauta.loud, rests: fresh).matchedGeometryEffect(id: fresh ? "small" : "ring", in: space).frame(width: 46, height: 46)
                    VStack(alignment: .leading, spacing: 5) {
                        Wordmark(high: quiet ? 22 : 17)
                        if !quiet { Text(cauta.trouble.isEmpty ? cauta.state : cauta.trouble).font(.cauta(.footnote)).foregroundStyle(cauta.trouble.isEmpty ? Color.soft : .orange).lineLimit(2).multilineTextAlignment(.leading).contentTransition(.opacity).transition(.opacity) }
                    }
                }.contentShape(Rectangle())
            }.foregroundStyle(.primary).accessibilityLabel("Talk to Cauta").accessibilityValue(cauta.state)
            Spacer(minLength: 0)
            if talks.going { Button { place = .write } label: { Label(Talks.clock(talks.seconds), systemImage: "record.circle").font(.small).monospacedDigit().padding(.horizontal, 15).frame(height: 48).glass(Capsule()) }.accessibilityLabel("The talk I write down") }
            if !fresh { Button { Task { await cauta.newChat() } } label: { Image(systemName: "square.and.pencil").font(.title3).frame(width: 48, height: 48).glass(Circle()) }.accessibilityLabel("New chat") }
        }
        .buttonStyle(Soft()).padding(.horizontal, 16).padding(.vertical, 8).animation(.silk, value: quiet)
    }
    /// Nothing to report: then the name stands alone.
    private var quiet: Bool { cauta.trouble.isEmpty && cauta.mood == .off && cauta.state == "Ready" }

    private var welcome: some View {
        VStack(spacing: 20) {
            Spacer()
            Button { Task { await cauta.pressRing() } } label: { Ring(mood: cauta.mood, loud: cauta.loud).matchedGeometryEffect(id: "ring", in: space).frame(maxWidth: 330) }.buttonStyle(Soft()).accessibilityLabel("Talk to Cauta")
            Text(greeting).font(.grand(38))
            Text(cauta.glance.isEmpty ? "Tap the ring and talk." : cauta.glance).font(.read).foregroundStyle(Color.soft).multilineTextAlignment(.center).contentTransition(.opacity).animation(.smooth, value: cauta.glance)
            Spacer()
        }.padding(.horizontal, 30)
    }
    private var fresh: Bool { cauta.turns.isEmpty }
    private var greeting: String {
        switch Calendar.current.component(.hour, from: .now) { case 5..<12: "Good morning"; case 12..<18: "Good afternoon"; case 18..<23: "Good evening"; default: "Still up?" }
    }

    private var talk: some View {
        ScrollViewReader { page in ScrollView {
            // The last ones, all really there: a lazy list went blank when a picture arrived late and it had to stay at its end.
            VStack(alignment: .leading, spacing: 24) {
                let turns = Array(cauta.turns.suffix(shown))
                if cauta.turns.count > shown {
                    Button { let first = turns.first?.id; shown += 12; Task { page.scrollTo(first, anchor: .top) } } label: { Text("Earlier").font(.small).foregroundStyle(Color.soft).padding(.horizontal, 18).padding(.vertical, 9).background(Color.tile, in: Capsule()) }
                        .buttonStyle(Soft()).frame(maxWidth: .infinity)
                }
                ForEach(Array(turns.enumerated()), id: \.element.id) { number, turn in
                    if number == 0 || !Calendar.current.isDate(turn.time, inSameDayAs: turns[number - 1].time) { Text(day(turn.time)).font(.cauta(.footnote)).foregroundStyle(Color.soft).padding(.horizontal, 14).padding(.vertical, 7).background(.primary.opacity(0.06), in: Capsule()).frame(maxWidth: .infinity) }
                    TurnView(turn: turn, newest: turn.id == cauta.turns.last?.id).equatable()
                }
            }.padding(.horizontal, 14).padding(.vertical, 14)
        }
        .defaultScrollAnchor(.bottom)
        .scrollDismissesKeyboard(.interactively)
        .onChange(of: cauta.turns.first?.id) { shown = 12 } } // another chat
        .mask { VStack(spacing: 0) { LinearGradient(colors: [.clear, .black], startPoint: .top, endPoint: .bottom).frame(height: 22); Color.black; LinearGradient(colors: [.black, .clear], startPoint: .top, endPoint: .bottom).frame(height: 16) }.padding(.horizontal, -30) }
    }
    private func day(_ time: Date) -> String {
        Calendar.current.isDateInToday(time) ? "Today" : Calendar.current.isDateInYesterday(time) ? "Yesterday" : time.formatted(.dateTime.weekday(.wide).day().month(.wide))
    }

    private var bottom: some View {
        VStack(spacing: 12) {
            if let question = cauta.question { Ask(question: question) }
            if let job = work.now { WorkStrip(job: job) { typing = false; place = .work }.transition(.opacity.combined(with: .move(edge: .bottom))) }
            if cauta.listens { Hearing().transition(.opacity) }
            HStack(alignment: .bottom, spacing: 2) {
                Button { typing = false; cauta.looking = true } label: { Image(systemName: "camera.fill").font(.title3).frame(width: 44, height: 44).contentShape(Rectangle()) }.buttonStyle(Soft()).foregroundStyle(Color.soft).padding(.vertical, 7).padding(.leading, 7).accessibilityLabel("Live camera")
                TextField("Ask Cauta", text: $text, prompt: Text("Ask Cauta").foregroundStyle(Color.soft), axis: .vertical).font(.read).lineLimit(1...6).focused($typing).padding(.vertical, 15)
                Button(action: act) {
                    Image(systemName: icon).font(.title3.weight(.bold)).contentTransition(.symbolEffect(.replace)).frame(width: 44, height: 44)
                        .foregroundStyle(Color.page).background(Color.accent, in: Circle())
                }.buttonStyle(Soft()).padding(7).accessibilityLabel(icon == "stop.fill" ? "Stop" : icon == "waveform" ? "Talk" : "Send")
            }.glass(RoundedRectangle(cornerRadius: 29, style: .continuous)).modifier(Lit())
        }.padding(.horizontal, 14).padding(.bottom, 8).padding(.top, 6).animation(.silk, value: work.now)
    }
    private var words: String { text.trimmingCharacters(in: .whitespacesAndNewlines) }
    /// One button: send what you wrote, stop an answer, or talk.
    private var icon: String { !words.isEmpty ? "arrow.up" : cauta.busy ? "stop.fill" : "waveform" }
    private func act() {
        let words = words
        text = ""
        if !words.isEmpty { Touch.go(); cauta.ask(words) } else if cauta.busy { Task { await cauta.stopAnswer() } } else { typing = false; Task { await cauta.beginTalk() } }
    }
}

/// A picture as wide as its bubble, with corners that fit it. Tall ones are cut to fit the chat; a tap shows all of it.
struct Photo: View {
    let data: Data
    @State private var image: UIImage?
    @State private var whole = false
    var body: some View {
        Color.primary.opacity(0.06)
            .aspectRatio(image.map { max(0.82, $0.size.width / $0.size.height) } ?? 0.82, contentMode: .fit)
            .overlay { if let image { Image(uiImage: image).resizable().scaledToFill() } }
            .clipShape(RoundedRectangle(cornerRadius: 20, style: .continuous)).contentShape(Rectangle())
            .onTapGesture { Touch.tap(); whole = true }
            .task(id: data) { image = await UIImage(data: data)?.byPreparingForDisplay() } // once, not again with every new word
            .accessibilityElement().accessibilityLabel("Picture").accessibilityAddTraits(.isButton)
            .fullScreenCover(isPresented: $whole) {
                ZStack(alignment: .topTrailing) {
                    Color.black.ignoresSafeArea()
                    if let image { Image(uiImage: image).resizable().scaledToFit().clipShape(RoundedRectangle(cornerRadius: 30, style: .continuous)).padding(10).frame(maxWidth: .infinity, maxHeight: .infinity) }
                    Button { whole = false } label: { Image(systemName: "xmark").font(.headline).frame(width: 48, height: 48).glass(Circle()) }.buttonStyle(Soft()).padding(18).accessibilityLabel("Close")
                }.environment(\.colorScheme, .dark).onTapGesture { whole = false }
            }
    }
}

/// A question on the right, the answer on the left, each in its bubble with its time.
struct TurnView: View, Equatable {
    let turn: Turn
    var newest = false
    @Environment(Cauta.self) private var cauta
    @State private var whole = false
    nonisolated static func == (a: TurnView, b: TurnView) -> Bool { a.turn == b.turn && a.newest == b.newest }

    var body: some View {
        let parts = Rules.split(turn.answer)
        VStack(alignment: .leading, spacing: 16) {
            if let job = turn.job { Label(job, systemImage: "desktopcomputer").font(.small).foregroundStyle(Color.soft).padding(.leading, 6) } else { mine }
            VStack(alignment: .leading, spacing: 7) {
                VStack(alignment: .leading, spacing: 14) {
                    if let photo = turn.photo, turn.fromCauta { Photo(data: photo).padding(.horizontal, -11).padding(.top, -8) }
                    if turn.answer.isEmpty, turn.writing { Dots().padding(.vertical, 7) }
                    if let work = turn.work { // what it found, how its screen looked, then the details
                        let whole = Rules.readable(parts.words).components(separatedBy: "\n---")
                        Prose(text: whole[0], writing: false)
                        LastScreen(job: work)
                        if whole.count > 1 { Prose(text: whole.dropFirst().joined(separator: "\n---"), writing: false) }
                    } else { Prose(text: Rules.readable(parts.words), writing: turn.writing) }
                }
                .padding(.horizontal, 17).padding(.vertical, 14)
                .background(Color.card, in: bubble(left: true)).overlay(bubble(left: true).stroke(.primary.opacity(0.07)))
                .contextMenu {
                    Button("Copy answer", systemImage: "doc.on.doc") { UIPasteboard.general.string = Rules.readable(parts.words); Touch.good() }
                    Button("Show on my glasses", systemImage: "eyeglasses") { cauta.pass(parts.words, to: "glasses") }
                    Button("Put on my Mac", systemImage: "laptopcomputer") { cauta.pass(parts.words, to: "mac") }
                    ShareLink(item: Rules.readable(parts.words))
                }
                if !turn.writing, let done = turn.done { stamp(done).padding(.leading, 14) }
            }.frame(maxWidth: .infinity, alignment: .leading).padding(.trailing, 14)
            if turn.lost == true, newest, turn.photo == nil {
                Button { cauta.again(turn) } label: { Label("Try again", systemImage: "arrow.clockwise").font(.read).padding(.horizontal, 18).padding(.vertical, 12).glass(Capsule()) }.buttonStyle(Soft())
            }
            if !parts.sources.isEmpty {
                ScrollView(.horizontal) {
                    HStack(spacing: 10) {
                        ForEach(Array(parts.sources.enumerated()), id: \.offset) { number, source in
                            Link(destination: source.url) {
                                VStack(alignment: .leading, spacing: 3) {
                                    Text(source.name).font(.small).lineLimit(1)
                                    Text(verbatim: "\(number + 1)  " + (source.url.host() ?? "")).font(Font.cauta(.caption1, .regular)).foregroundStyle(Color.soft).lineLimit(1)
                                }.frame(width: 190, alignment: .leading).padding(14).glass(RoundedRectangle(cornerRadius: 20, style: .continuous))
                            }.buttonStyle(Soft())
                        }
                    }.padding(.vertical, 2)
                }.scrollIndicators(.hidden).scrollClipDisabled()
            }
            if newest, !turn.writing, !parts.next.isEmpty {
                Wrap { ForEach(parts.next, id: \.self) { words in Button { cauta.ask(words) } label: { Text(words).font(.cauta(.body, .regular)).multilineTextAlignment(.leading).padding(.horizontal, 17).padding(.vertical, 11).background(Color.card, in: RoundedRectangle(cornerRadius: 23, style: .continuous)).overlay(RoundedRectangle(cornerRadius: 23, style: .continuous).stroke(.primary.opacity(0.08))) }.buttonStyle(Soft()) } }
                    .transition(.opacity.combined(with: .move(edge: .bottom)))
            }
        }
        .transition(.opacity.combined(with: .move(edge: .bottom)))
    }

    private var mine: some View {
        VStack(alignment: .trailing, spacing: 7) {
            VStack(alignment: .leading, spacing: 0) {
                if let photo = turn.photo, !turn.fromCauta { Photo(data: photo).padding(5) }
                Text(turn.question).font(.read).lineLimit(whole ? nil : 9).padding(.horizontal, 17).padding(.vertical, 12)
            }
            .frame(maxWidth: turn.photo != nil && !turn.fromCauta ? 270 : nil, alignment: .leading)
            .background(Color.bubble, in: bubble(left: false)).onTapGesture { withAnimation(.silk) { whole.toggle() } }
            stamp(turn.time).padding(.trailing, 14)
        }.frame(maxWidth: .infinity, alignment: .trailing).padding(.leading, 46)
    }
    private func stamp(_ time: Date) -> some View { Text(time, format: .dateTime.hour().minute()).font(.cauta(.caption1, .regular)).monospacedDigit().foregroundStyle(Color.soft) }
    /// Round, with one small corner at the side of who speaks.
    private func bubble(left: Bool) -> UnevenRoundedRectangle {
        UnevenRoundedRectangle(topLeadingRadius: 25, bottomLeadingRadius: left ? 8 : 25, bottomTrailingRadius: left ? 25 : 8, topTrailingRadius: 25, style: .continuous)
    }
}

/// Text with titles, lists, tables and drawings.
struct Prose: View {
    let text: String
    let writing: Bool
    var body: some View { ForEach(Array(paragraphs(text).enumerated()), id: \.offset) { _, words in Paragraph(words: words, writing: writing) } }

    private func paragraphs(_ text: String) -> [String] {
        var found: [String] = [], code = false, table = false
        for line in text.components(separatedBy: "\n") {
            if line.hasPrefix("```") { code.toggle(); if code { found.append(line.contains(/^```(chart|map|quiz|try|steps|stats|line|bar|donut)\s*$/) ? "```chart" : "```") }; continue }
            if code { found[found.count - 1] += "\n\(line)"; continue }
            let row = line.hasPrefix("|")
            defer { table = row }
            if row, table { found[found.count - 1] += "\n\(line)" } else if !line.trimmingCharacters(in: .whitespaces).isEmpty { found.append(line) }
        }
        return found
    }
}

private struct Paragraph: View {
    let words: String
    let writing: Bool
    var body: some View {
        if words.hasPrefix("```chart") {
            DrawingView(text: String(words.dropFirst(9)), writing: writing)
        } else if words.hasPrefix("```") {
            ScrollView(.horizontal) { Text(words.dropFirst(4)).font(.callout.monospaced()).textSelection(.enabled).padding(16) }
                .background(.quaternary.opacity(0.6), in: RoundedRectangle(cornerRadius: 18, style: .continuous))
        } else if words.hasPrefix("|"), words.contains("\n") {
            table
        } else if let found = words.firstMatch(of: /^#{1,4}\s+(.*)/) {
            Flowing(words: tidy("\(found.1)"), writing: writing).font(.grand(24)).padding(.top, 8)
        } else if words.firstMatch(of: /^\s*-{3,}\s*$/) != nil {
            Divider().padding(.vertical, 4)
        } else if let found = words.firstMatch(of: /^(\s*)([-*•]|\d+[.)])\s+(.*)/) {
            HStack(alignment: .firstTextBaseline, spacing: 12) {
                Text(mark("\(found.2)")).foregroundStyle(Color.soft).monospacedDigit()
                Flowing(words: tidy("\(found.3)"), writing: writing)
            }.font(.read).lineSpacing(6).padding(.leading, CGFloat(found.1.count) * 6)
        } else { Flowing(words: tidy(words), writing: writing).font(.read).lineSpacing(7).textSelection(.enabled) }
    }
    private var table: some View {
        let rows = words.split(separator: "\n").filter { $0.contains { !"|-: ".contains($0) } }.map { row in
            row.trimmingCharacters(in: CharacterSet(charactersIn: "| ")).split(separator: "|", omittingEmptySubsequences: false).map { $0.trimmingCharacters(in: .whitespaces) }
        }
        let grid = Grid(alignment: .topLeading, horizontalSpacing: 20, verticalSpacing: 12) {
            ForEach(Array(rows.enumerated()), id: \.offset) { number, row in
                GridRow { ForEach(Array(row.enumerated()), id: \.offset) { _, cell in Text(tidy(cell)).font(number == 0 ? .small : .cauta(.body, .regular)).foregroundStyle(number == 0 ? Color.soft : .primary) } }
                if number < rows.count - 1 { Divider() }
            }
        }.padding(18)
        return Group { if (rows.first?.count ?? 0) > 3 { ScrollView(.horizontal) { grid }.fadesAtEnd() } else { grid.frame(maxWidth: .infinity, alignment: .leading) } }
            .background(.primary.opacity(0.05), in: RoundedRectangle(cornerRadius: 18, style: .continuous))
    }
    private func mark(_ sign: String) -> String { sign.first?.isNumber == true ? sign : "•" }
    private func tidy(_ text: String) -> AttributedString {
        (try? AttributedString(markdown: text, options: .init(interpretedSyntax: .inlineOnlyPreservingWhitespace))) ?? AttributedString(text)
    }
}

private struct Dots: View {
    @State private var on = false
    var body: some View {
        HStack(spacing: 8) { ForEach(0..<3) { i in Circle().frame(width: 10, height: 10).opacity(on ? 1 : 0.25).animation(.easeInOut(duration: 0.6).repeatForever().delay(Double(i) * 0.18), value: on) } }
            .foregroundStyle(LinearGradient(colors: Color.brand, startPoint: .leading, endPoint: .trailing)).onAppear { on = true }.accessibilityLabel("Thinking")
    }
}

/// Something that needs your yes.
struct Ask: View {
    let question: Question
    @Environment(Cauta.self) private var cauta
    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            Label(question.text, systemImage: "hand.raised.fill").font(.grand(20))
            if !question.detail.isEmpty { ScrollView { Text(question.detail).font(.callout.monospaced()).frame(maxWidth: .infinity, alignment: .leading) }.frame(maxHeight: 130).fixedSize(horizontal: false, vertical: true) }
            HStack(spacing: 12) {
                Button { cauta.answer(yes: false) } label: { Text("No").frame(maxWidth: .infinity).padding(.vertical, 14) }.background(.quaternary, in: Capsule())
                Button { cauta.answer(yes: true) } label: { Text("Yes").frame(maxWidth: .infinity).padding(.vertical, 14) }.foregroundStyle(.black).background(.orange, in: Capsule())
            }.font(.grand(20)).buttonStyle(Soft())
        }
        .padding(20).glass(RoundedRectangle(cornerRadius: 28, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: 28, style: .continuous).stroke(.orange.opacity(0.5)))
    }
}

// MARK: Talking

struct TalkView: View {
    let space: Namespace.ID
    @Environment(Cauta.self) private var cauta

    var body: some View {
        VStack(spacing: 0) {
                top
                Spacer(minLength: 0)
                Button { Task { await cauta.pressRing() } } label: { Ring(mood: cauta.mood, loud: cauta.loud).matchedGeometryEffect(id: "ring", in: space).frame(maxWidth: 380) }.buttonStyle(Soft()).accessibilityLabel("Interrupt")
                state
                if cauta.listens { Hearing().padding(.horizontal, 26).padding(.top, 20) }
                words
                Spacer(minLength: 0)
                if let question = cauta.question { Ask(question: question).padding(.horizontal, 18).padding(.bottom, 14) }
                HStack(spacing: 30) {
                    big(cauta.muted ? "mic.slash.fill" : "mic.fill", cauta.muted ? "Unmute" : "Mute", cauta.muted ? .orange : .primary) { cauta.toggleMute() }
                    big("camera.fill", "Look", .primary) { cauta.talking = false; cauta.looking = true }
                    big("xmark", "End", .red) { cauta.closeTalk() }
                }.padding(.bottom, 22)
        }
    }

    private var top: some View {
        HStack {
            Text(cauta.stays ? "You can lock your phone" : "Goes on when locked, ends after a quiet minute").font(.small).foregroundStyle(Color.soft)
            Spacer()
            Button { cauta.talking = false } label: { Image(systemName: "chevron.down").font(.title3.weight(.semibold)).frame(width: 48, height: 48).glass(Circle()) }
                .buttonStyle(Soft()).accessibilityLabel("Back to the conversation")
        }.padding(.horizontal, 22)
    }

    private var state: some View {
        HStack(spacing: 9) {
            Circle().fill(Color.mood(cauta.mood.rawValue)).frame(width: 10, height: 10)
            Text(cauta.state).font(.grand(20)).multilineTextAlignment(.center).id(cauta.state).transition(.blurReplace)
        }.padding(.horizontal, 24).animation(.silk, value: cauta.state)
    }

    private var words: some View {
        VStack(spacing: 16) {
            if !cauta.hears.isEmpty { Text(cauta.hears).font(.read).foregroundStyle(Color.soft).lineLimit(3).truncationMode(.head).transition(.blurReplace) }
            if !cauta.tells.isEmpty { Text(cauta.tells).font(.grand(27)).lineSpacing(5).lineLimit(7).minimumScaleFactor(0.7).id(cauta.tells).transition(.blurReplace) }
        }
        .multilineTextAlignment(.center).padding(.horizontal, 28).padding(.top, 24).frame(maxWidth: .infinity, minHeight: 190, alignment: .top)
        .animation(.silk, value: cauta.tells).animation(.silk, value: cauta.hears.isEmpty)
    }

    private func big(_ icon: String, _ name: String, _ colour: Color, _ act: @escaping () -> Void) -> some View {
        Button(action: act) {
            VStack(spacing: 9) {
                Image(systemName: icon).font(.system(size: 27, weight: .semibold)).foregroundStyle(colour).frame(width: 78, height: 78).glass(Circle())
                Text(name).font(.small)
            }
        }.buttonStyle(Soft())
    }
}
