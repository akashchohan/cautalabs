// Learn: questions from your lessons come back at the right moment, one card at a time. And drawings with sliders to play with.
import SwiftUI

struct School: Decodable, Equatable {
    struct Card: Decodable, Equatable, Identifiable { let id: Int; let question: String, answer: String, topic: String }
    struct Topic: Decodable, Equatable, Identifiable { let name: String; let cards: Int, known: Int; var id: String { name } }
    var due: [Card], next: String?, topics: [Topic]
}

struct LearnView: View {
    @Environment(Cauta.self) private var cauta
    @Environment(\.dismiss) private var dismiss
    @Environment(\.accessibilityReduceMotion) private var still
    @State private var school: School?
    @State private var trouble = ""
    @State private var wish = ""
    @State private var open = false
    @State private var gone: CGFloat = 0 // the card on its way out: right when you knew it
    @FocusState private var typing: Bool

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 26) {
                    if let card = school?.due.first { question(card) } else if let school { rest(school) }
                    if !trouble.isEmpty { Text(trouble).font(.small).foregroundStyle(.orange) }
                    if let topics = school?.topics, !topics.isEmpty {
                        VStack(alignment: .leading, spacing: 6) {
                            Text("Your subjects").font(.small).foregroundStyle(Color.soft).accessibilityAddTraits(.isHeader)
                            ForEach(topics) { subject($0) }
                        }
                    }
                }.padding(.horizontal, 22).padding(.top, 10).padding(.bottom, 30)
            }
            .scrollDismissesKeyboard(.interactively)
            .background { Plain() }
            .safeAreaInset(edge: .bottom) { teach }
            .navigationTitle("Learn").navigationBarTitleDisplayMode(.inline)
            .toolbar { ToolbarItem(placement: .topBarTrailing) { Button("Close", systemImage: "xmark") { Touch.tap(); dismiss() }.tint(.primary) } }
            .refreshable { await load() }
        }
        .task { await load() }
    }

    private func question(_ card: School.Card) -> some View {
        VStack(spacing: 20) {
            Button { Touch.tap(); withAnimation(still ? nil : .spring(duration: 0.6, bounce: 0.18)) { open.toggle() } } label: {
                ZStack {
                    face(small: card.topic, large: card.question, hint: "Say it to yourself, then tap").opacity(open ? 0 : 1)
                    face(small: card.question, large: card.answer, hint: "").opacity(open ? 1 : 0).rotation3DEffect(.degrees(180), axis: (0, 1, 0))
                }.rotation3DEffect(.degrees(open ? 180 : 0), axis: (0, 1, 0), perspective: 0.4)
            }
            .buttonStyle(.plain).offset(x: gone).opacity(gone == 0 ? 1 : 0)
            .accessibilityLabel(open ? card.answer : card.question).accessibilityHint(open ? "" : "Shows the answer")
            HStack(spacing: 12) {
                answer("Not yet", main: false) { await say(card, knew: false) }
                answer("I knew it", main: true) { await say(card, knew: true) }
            }.opacity(open ? 1 : 0).disabled(!open)
            if let left = school?.due.count, left > 1 { Text("\(left) to go").font(.small).foregroundStyle(Color.soft).contentTransition(.numericText()) }
        }.frame(maxWidth: .infinity)
    }
    private func face(small: String, large: String, hint: String) -> some View {
        VStack(spacing: 16) {
            Text(small).font(.small).foregroundStyle(Color.soft)
            Text(large).font(.cauta(.title2)).foregroundStyle(.primary)
            if !hint.isEmpty { Text(hint).font(.small).foregroundStyle(Color.soft) }
        }
        .multilineTextAlignment(.center).padding(26).frame(maxWidth: .infinity, minHeight: 270)
        .background(LinearGradient(colors: [.accent.opacity(0.2), .tile.opacity(0.6)], startPoint: .topLeading, endPoint: .center), in: RoundedRectangle(cornerRadius: 32, style: .continuous))
        .overlay { RoundedRectangle(cornerRadius: 32, style: .continuous).stroke(LinearGradient(colors: [.accent.opacity(0.5), .primary.opacity(0.06)], startPoint: .topLeading, endPoint: .bottomTrailing)) }
    }
    private func answer(_ name: String, main: Bool, _ act: @escaping () async -> Void) -> some View {
        Button { Task { await act() } } label: {
            Text(name).font(.read).frame(maxWidth: .infinity).padding(.vertical, 16).foregroundStyle(main ? Color.page : Color.primary).background(main ? Color.accent : Color.tile, in: Capsule())
        }.buttonStyle(Soft())
    }
    private func rest(_ school: School) -> some View {
        VStack(spacing: 12) {
            Image(systemName: school.topics.isEmpty ? "book" : "checkmark").font(.system(size: 34, weight: .light)).foregroundStyle(Color.accent)
            Text(school.topics.isEmpty ? "Ask me to teach you something. The questions at its end wait here and come back after 1, 3, 7 and more days, just before you would forget them." : "Nothing to repeat now.")
            if let next = school.next.flatMap({ Reminders.time($0) }) { Text("The next cards come on \(next.formatted(.dateTime.weekday(.wide).day().month(.wide))).").font(.small).foregroundStyle(Color.soft) }
        }.font(.read).multilineTextAlignment(.center).frame(maxWidth: .infinity).padding(.vertical, 44)
    }
    private func subject(_ topic: School.Topic) -> some View {
        Button { go("Let's go on with \(topic.name). Take me one step further.") } label: {
            VStack(alignment: .leading, spacing: 10) {
                HStack { Text(topic.name).font(.read).lineLimit(2); Spacer(); Text("\(topic.known) of \(topic.cards)").font(.small).foregroundStyle(Color.soft).monospacedDigit() }
                GeometryReader { room in
                    Capsule().fill(.primary.opacity(0.08))
                    Capsule().fill(Color.accent).frame(width: room.size.width * CGFloat(topic.known) / CGFloat(max(1, topic.cards)))
                }.frame(height: 4)
            }.multilineTextAlignment(.leading).padding(.vertical, 12).contentShape(Rectangle())
        }.buttonStyle(Soft()).accessibilityLabel("\(topic.name), \(topic.known) of \(topic.cards) learned").accessibilityHint("Goes on with this subject")
    }
    private var teach: some View {
        HStack(spacing: 2) {
            TextField("What do you want to understand?", text: $wish, prompt: Text("What do you want to understand?").foregroundStyle(Color.soft)).font(.read).focused($typing).submitLabel(.go).onSubmit(start)
                .padding(.vertical, 15).padding(.leading, 22)
            Button(action: start) { Image(systemName: "arrow.up").font(.title3.weight(.bold)).frame(width: 44, height: 44).foregroundStyle(wish.isEmpty ? Color.soft : Color.page).background(wish.isEmpty ? Color.primary.opacity(0.07) : Color.accent, in: Circle()) }
                .buttonStyle(Soft()).disabled(wish.isEmpty).accessibilityLabel("Teach me").padding(7)
        }.glass(RoundedRectangle(cornerRadius: 29, style: .continuous)).modifier(Lit()).padding(.horizontal, 14).padding(.bottom, 8).padding(.top, 26)
            .background { LinearGradient(colors: [.page.opacity(0), .page.opacity(0.92)], startPoint: .top, endPoint: .center).ignoresSafeArea() }
    }

    private func start() {
        let what = wish.trimmingCharacters(in: .whitespacesAndNewlines)
        if !what.isEmpty { go("Teach me: \(what)") }
    }
    private func go(_ words: String) { dismiss(); cauta.ask(words) }
    private func load() async {
        do { school = try JSONDecoder().decode(School.self, from: await cauta.pi.data("/learn")); trouble = "" } catch { trouble = error.localizedDescription }
    }
    private func say(_ card: School.Card, knew: Bool) async {
        knew ? Touch.good() : Touch.step()
        withAnimation(.easeIn(duration: 0.22)) { gone = knew ? 420 : -420 }
        do { try await cauta.pi.ask("learn/\(card.id)/\(knew ? "knew" : "again")", "POST") } catch { trouble = error.localizedDescription }
        try? await Task.sleep(for: .milliseconds(220))
        await load()
        open = false
        gone = 0
    }
}

/// A formula from a model is read here, never run as a program: numbers, the inputs' names, + - * / ^ ( ) and a few functions.
struct Formula {
    typealias Work = ([String: Double]) -> Double
    let work: Work
    private static let one: [String: (Double) -> Double] = ["sqrt": { $0.squareRoot() }, "exp": exp, "log": log, "sin": sin, "cos": cos, "abs": abs]

    init?(_ text: String, names: Set<String>) {
        guard text.count < 300 else { return nil }
        var reader = Reader(parts: text.matches(of: /\d+\.?\d*(?:[eE][+-]?\d+)?|\.\d+|[A-Za-z_]\w*|\S/).map { String($0.output) }, names: names)
        guard let whole = reader.sum(), reader.at == reader.parts.count else { return nil }
        work = whole
    }

    private struct Reader {
        let parts: [String], names: Set<String>
        var at = 0
        mutating func next(_ sign: String) -> Bool { if at < parts.count, parts[at] == sign { at += 1; return true }; return false }
        mutating func sum() -> Work? {
            guard var left = product() else { return nil }
            while true {
                let a = left
                if next("+") { guard let b = product() else { return nil }; left = { a($0) + b($0) } } else if next("-") { guard let b = product() else { return nil }; left = { a($0) - b($0) } } else { return left }
            }
        }
        mutating func product() -> Work? {
            guard var left = signed() else { return nil }
            while true {
                let a = left
                if next("*") { guard let b = signed() else { return nil }; left = { a($0) * b($0) } } else if next("/") { guard let b = signed() else { return nil }; left = { a($0) / b($0) } } else { return left }
            }
        }
        mutating func signed() -> Work? {
            if next("-") { guard let it = signed() else { return nil }; return { -it($0) } }
            _ = next("+")
            guard let base = atom() else { return nil }
            guard next("^") else { return base }
            guard let by = signed() else { return nil }
            return { pow(base($0), by($0)) }
        }
        mutating func atom() -> Work? {
            guard at < parts.count else { return nil }
            let part = parts[at]
            at += 1
            if part == "(" { guard let inside = sum(), next(")") else { return nil }; return inside }
            if let value = Double(part), part.first!.isNumber || part.first == "." { return { _ in value } }
            if names.contains(part) { return { $0[part] ?? .nan } }
            if part == "pi" { return { _ in .pi } }
            guard next("("), let first = sum() else { return nil }
            if let work = Formula.one[part] { return next(")") ? { work(first($0)) } : nil }
            guard part == "min" || part == "max" else { return nil }
            var all = [first]
            while next(",") { guard let more = sum() else { return nil }; all.append(more) }
            let many = all, small = part == "min"
            return next(")") ? { now in let values = many.map { $0(now) }; return (small ? values.min() : values.max()) ?? .nan } : nil
        }
    }
}

/// Move a slider and see at once what it changes. The curve shows the whole way of the slider you touched last.
struct PlayView: View {
    struct Input: Identifiable { let id: String, name: String, unit: String, from: Double, to: Double, value: Double }
    let inputs: [Input], name: String, unit: String, formula: Formula
    let tell: (Double, String) -> String
    @State private var now: [String: Double] = [:]
    @State private var moved = ""

    var body: some View {
        let one = inputs.first { $0.id == moved } ?? inputs[0], values = Dictionary(uniqueKeysWithValues: inputs.map { ($0.id, now[$0.id] ?? $0.value) }), here = formula.work(values)
        let ys = (0...80).map { step in var try_ = values; try_[one.id] = one.from + (one.to - one.from) * Double(step) / 80; return formula.work(try_) }
        VStack(alignment: .leading, spacing: 18) {
            VStack(alignment: .leading, spacing: 2) {
                Text(name).font(.small).foregroundStyle(Color.soft)
                Text(here.isFinite ? tell(here, unit) : "Not possible").font(.system(size: 38, weight: .medium)).monospacedDigit().contentTransition(.numericText())
                Text("while you move “\(one.name)”").font(.small).foregroundStyle(Color.soft)
            }.accessibilityElement(children: .combine)
            Curve(ys: ys, here: here, part: (values[one.id]! - one.from) / (one.to - one.from)).frame(height: 130).accessibilityHidden(true)
            ForEach(inputs) { input in
                VStack(spacing: 4) {
                    HStack { Text(input.name); Spacer(); Text(tell(values[input.id]!, input.unit)).monospacedDigit() }.font(.cauta(.body, .regular))
                    Slider(value: Binding { values[input.id]! } set: { now[input.id] = whole(input) ? $0.rounded() : $0; if moved != input.id { moved = input.id; Touch.step() } }, in: input.from...input.to).tint(.accent).accessibilityLabel(input.name)
                }
            }
        }
    }
    private func whole(_ input: Input) -> Bool { input.to - input.from >= 20 && input.from == input.from.rounded() && input.to == input.to.rounded() }
}

private struct Curve: View {
    let ys: [Double], here: Double, part: Double
    var body: some View {
        Canvas { pen, size in
            let real = ys.filter(\.isFinite), low = min(0, real.min() ?? 0), high = max(real.max() ?? 1, 1e-9), tall = size.height - 16
            let up = { (y: Double) in 8 + tall * (1 - ((y.isFinite ? y : high) - low) / max(high - low, 1e-9)) }
            var line = Path()
            for (step, y) in ys.enumerated() { let point = CGPoint(x: size.width * Double(step) / Double(ys.count - 1), y: up(y)); if step == 0 { line.move(to: point) } else { line.addLine(to: point) } }
            var wash = line
            wash.addLine(to: CGPoint(x: size.width, y: size.height)); wash.addLine(to: CGPoint(x: 0, y: size.height)); wash.closeSubpath()
            pen.fill(wash, with: .linearGradient(Gradient(colors: [.accent.opacity(0.3), .accent.opacity(0.03)]), startPoint: .zero, endPoint: CGPoint(x: 0, y: size.height)))
            pen.stroke(line, with: .color(.accent), style: StrokeStyle(lineWidth: 2.6, lineCap: .round, lineJoin: .round))
            let dot = CGRect(x: size.width * part - 9, y: up(here) - 9, width: 18, height: 18)
            pen.fill(Path(ellipseIn: dot.insetBy(dx: -7, dy: -7)), with: .color(.accent.opacity(0.22)))
            pen.fill(Path(ellipseIn: dot), with: .color(.accent)); pen.fill(Path(ellipseIn: dot.insetBy(dx: 3.5, dy: 3.5)), with: .color(.white))
        }
    }
}
