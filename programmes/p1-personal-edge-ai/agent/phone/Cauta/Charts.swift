// What an answer can draw in the chat, in Cauta's own look. The same blocks as in core/web/charts.js.
import Charts
import SwiftUI

struct Drawing: Decodable {
    struct Series: Decodable { var name: String?; var y: [Loose?] }
    struct Item: Decodable { var name: Loose?; var value: Loose?; var note: Loose?; var text: Loose?; var when: Loose? }
    var kind: String, title: String?, unit: String?, note: String?, center: Loose?
    var x: [Loose]?, series: [Series]?, items: [Item]?, inputs: [Input]?, output: Output?
    struct Input: Decodable { var id: Loose; var name: Loose; var unit: Loose?; var from: Loose; var to: Loose; var value: Loose }
    struct Output: Decodable { var name: Loose; var unit: Loose?; var formula: Loose }

    /// A drawing with sliders, when all of it can be understood.
    var play: PlayView? {
        guard kind == "try", let output, let inputs, !inputs.isEmpty else { return nil }
        let all = inputs.prefix(4).compactMap { one -> PlayView.Input? in
            guard let from = one.from.number, let to = one.to.number, let value = one.value.number, from < to else { return nil }
            return .init(id: one.id.text, name: one.name.text, unit: one.unit?.text ?? "", from: from, to: to, value: min(max(value, from), to))
        }
        guard all.count == min(4, inputs.count), Set(all.map(\.id)).count == all.count, let formula = Formula(output.formula.text, names: Set(all.map(\.id))) else { return nil }
        return PlayView(inputs: all, name: output.name.text, unit: output.unit?.text ?? "", formula: formula) { value, unit in var one = self; one.unit = unit; return one.tell(value) }
    }

    /// Models write 12, "12" and "£1,200". All of it is understood.
    struct Loose: Decodable {
        var text = "", number: Double?
        init(from decoder: Decoder) throws {
            let box = try decoder.singleValueContainer()
            if let value = try? box.decode(Double.self) { number = value; text = value.formatted(.number.grouping(.never)) } else if let words = try? box.decode(String.self) {
                text = words; number = Double(words.replacingOccurrences(of: #"[^\d.eE+-]"#, with: "", options: .regularExpression))
            }
        }
    }
    struct Point: Identifiable { let id: Int; let place: Int; let x: String; let y: Double; let name: String; let colour: Int }

    static func read(_ text: String) -> Drawing? {
        guard let found = try? JSONDecoder().decode(Drawing.self, from: Data(text.utf8)) else { return nil }
        if found.kind == "try" { return found.play == nil ? nil : found }
        if ["stats", "steps", "map", "quiz"].contains(found.kind) { return found.items?.isEmpty == false ? found : nil }
        return ["line", "bar", "donut"].contains(found.kind) && !found.points.isEmpty ? found : nil
    }
    var names: [String] { (series ?? []).prefix(4).map { $0.name ?? "" } }
    var places: [String] { (x ?? []).prefix(400).map(\.text) }
    var points: [Point] {
        var all: [Point] = []
        for (colour, one) in (series ?? []).prefix(4).enumerated() {
            for (place, x) in places.enumerated() where place < one.y.count { if let y = one.y[place]?.number { all.append(Point(id: all.count, place: place, x: x, y: y, name: one.name ?? "", colour: colour)) } }
        }
        return all
    }
    func tell(_ value: Double) -> String {
        let said = abs(value) >= 1_000_000 ? value.formatted(.number.notation(.compactName).precision(.fractionLength(0...1))) : value.formatted(.number.precision(.fractionLength(0...(abs(value) < 10 ? 2 : abs(value) < 1000 ? 1 : 0))))
        let unit = (unit ?? "").trimmingCharacters(in: .whitespaces)
        return unit.isEmpty ? said : "€$£¥₹".contains(unit.first!) ? unit + said : unit == "%" ? said + "%" : "\(said) \(unit)"
    }
}

/// Four colours that everybody can tell apart, also colour-blind readers. Green comes first.
private func colour(_ number: Int) -> Color {
    let pairs: [(light: UInt32, dark: UInt32)] = [(0x0A8A55, 0x22A86C), (0x1F6FC4, 0x3C93DC), (0x8F7A00, 0xB3921A), (0xB04A68, 0xC4667F)]
    let pair = pairs[min(number, 3)]
    return Color(UIColor { looks in
        let hex = looks.userInterfaceStyle == .dark ? pair.dark : pair.light
        return UIColor(red: CGFloat(hex >> 16) / 255, green: CGFloat(hex >> 8 & 255) / 255, blue: CGFloat(hex & 255) / 255, alpha: 1)
    })
}

struct DrawingView: View {
    let text: String
    let writing: Bool
    @State private var touched: Int?
    @State private var numbers = false

    var body: some View {
        if let drawing = Drawing.read(text) {
            VStack(alignment: .leading, spacing: 16) {
                if let title = drawing.title, !title.isEmpty { Text(title).font(.cauta(.title3)) }
                if drawing.names.count > 1, drawing.kind != "donut" { Names(names: drawing.names) }
                switch drawing.kind {
                case "line": line(drawing)
                case "bar": bars(drawing)
                case "donut": donut(drawing)
                case "stats": stats(drawing)
                case "map": map(drawing)
                case "try": drawing.play
                case "quiz": VStack(spacing: 10) { ForEach(Array((drawing.items ?? []).prefix(8).enumerated()), id: \.offset) { _, item in Recall(question: item.name?.text ?? "", answer: item.text?.text ?? "") } }
                default: steps(drawing)
                }
                if let note = drawing.note, !note.isEmpty { Text(note).font(.cauta(.footnote, .regular)).foregroundStyle(Color.soft) }
                if drawing.series != nil {
                    Button { withAnimation(.silk) { numbers.toggle() } } label: { Label(numbers ? "Hide numbers" : "Numbers", systemImage: numbers ? "chevron.up" : "chevron.down").font(.cauta(.footnote)).foregroundStyle(Color.soft).frame(minHeight: 32).contentShape(Rectangle()) }.buttonStyle(Soft())
                    if numbers { table(drawing) }
                }
            }
            .padding(16).frame(maxWidth: .infinity, alignment: .leading).background(.primary.opacity(0.05), in: RoundedRectangle(cornerRadius: 18, style: .continuous))
            .transition(.opacity.combined(with: .scale(0.97)))
        } else if writing {
            Label("Drawing", systemImage: "chart.xyaxis.line").font(.small).foregroundStyle(Color.soft).symbolEffect(.pulse)
                .frame(maxWidth: .infinity, minHeight: 150).background(.primary.opacity(0.05), in: RoundedRectangle(cornerRadius: 18, style: .continuous))
        } else {
            ScrollView(.horizontal) { Text(text).font(.callout.monospaced()).textSelection(.enabled).padding(16) }.background(.quaternary.opacity(0.6), in: RoundedRectangle(cornerRadius: 18, style: .continuous))
        }
    }

    private func line(_ drawing: Drawing) -> some View {
        let points = drawing.points, places = drawing.places, low = points.map(\.y).min() ?? 0, high = points.map(\.y).max() ?? 1
        let from = low > 0 && low < high * 0.6 ? 0 : low - (high - low) * 0.08
        return VStack(alignment: .leading, spacing: 10) {
            if let touched, places.indices.contains(touched) {
                HStack(spacing: 14) {
                    Text(places[touched]).font(.small)
                    ForEach(points.filter { $0.place == touched }) { point in HStack(spacing: 6) { Circle().fill(colour(point.colour)).frame(width: 9, height: 9); Text(drawing.tell(point.y)).monospacedDigit() } }
                }.font(.cauta(.subheadline, .regular)).lineLimit(1).minimumScaleFactor(0.7).transition(.opacity)
            }
            Chart {
                ForEach(points) { point in
                    if drawing.names.count == 1 { AreaMark(x: .value("Place", point.place), yStart: .value("From", from), yEnd: .value("Value", point.y)).foregroundStyle(LinearGradient(colors: [colour(0).opacity(0.28), colour(0).opacity(0)], startPoint: .top, endPoint: .bottom)).interpolationMethod(.monotone) }
                    LineMark(x: .value("Place", point.place), y: .value("Value", point.y), series: .value("Name", point.colour)).foregroundStyle(colour(point.colour)).lineStyle(StrokeStyle(lineWidth: 2.6, lineCap: .round, lineJoin: .round)).interpolationMethod(.monotone)
                    if point.place == (touched ?? places.count - 1) { PointMark(x: .value("Place", point.place), y: .value("Value", point.y)).foregroundStyle(colour(point.colour)).symbolSize(75) }
                }
                if let touched { RuleMark(x: .value("Place", touched)).foregroundStyle(.secondary.opacity(0.4)).lineStyle(StrokeStyle(lineWidth: 1)) }
            }
            .chartXScale(domain: 0...max(1, places.count - 1), range: .plotDimension(padding: 6))
            .chartYScale(domain: from...(high > from ? high + (high - from) * 0.04 : from + 1))
            .chartXAxis { AxisMarks(values: marks(places)) { mark in AxisValueLabel(anchor: mark.index == 0 ? .topLeading : mark.as(Int.self) == places.count - 1 ? .topTrailing : .top) { if let place = mark.as(Int.self), places.indices.contains(place) { Text(places[place]).font(.cauta(.caption1, .regular)).lineLimit(1).fixedSize() } } } }
            .chartYAxis { AxisMarks(position: .leading, values: .automatic(desiredCount: 4)) { mark in AxisGridLine().foregroundStyle(.secondary.opacity(0.18)); AxisValueLabel { if let value = mark.as(Double.self) { Text(drawing.tell(value)).font(.cauta(.caption1, .regular)) } } } }
            .chartXSelection(value: $touched.animation(.snappy))
            .onChange(of: touched) { Touch.step() }
            .frame(height: 220)
        }
    }
    /// So many names under the line that none touches another.
    private func marks(_ places: [String]) -> [Int] {
        let longest = places.map(\.count).max() ?? 1, fit = max(2, min(places.count, 30 / max(4, longest + 1)))
        guard places.count > 1 else { return [0] }
        return Array(stride(from: 0, to: places.count, by: (places.count - 2) / (fit - 1) + 1)) // the same distance between all of them
    }

    private func bars(_ drawing: Drawing) -> some View { // lying bars: long names always fit
        let points = drawing.points, low = min(0, points.map(\.y).min() ?? 0), wide = max(0, points.map(\.y).max() ?? 1) - low
        return VStack(alignment: .leading, spacing: 15) {
            ForEach(Array(drawing.places.prefix(30).enumerated()), id: \.offset) { place, name in
                VStack(alignment: .leading, spacing: 7) {
                    Text(name).font(.cauta(.body, .regular)).fixedSize(horizontal: false, vertical: true)
                    ForEach(points.filter { $0.place == place }) { point in
                        HStack(spacing: 12) {
                            Bar(from: (min(0, point.y) - low) / max(wide, 1e-9), long: abs(point.y) / max(wide, 1e-9), colour: colour(point.colour))
                            Text(drawing.tell(point.y)).font(.cauta(.subheadline)).monospacedDigit().fixedSize().frame(minWidth: 48, alignment: .trailing)
                        }
                    }
                }.accessibilityElement(children: .combine)
            }
        }
    }

    private func donut(_ drawing: Drawing) -> some View {
        var parts = drawing.points.filter { $0.colour == 0 && $0.y > 0 }.sorted { $0.y > $1.y }.map { (name: $0.x, value: $0.y) }
        if parts.count > 4 { parts = parts.prefix(3) + [(name: "Other", value: parts.dropFirst(3).reduce(0) { $0 + $1.value })] }
        let total = max(parts.reduce(0) { $0 + $1.value }, 1e-9), counted = drawing.unit != "%" && drawing.unit?.isEmpty == false
        return VStack(spacing: 20) {
            Chart(Array(parts.enumerated()), id: \.offset) { number, part in
                SectorMark(angle: .value("Value", part.value), innerRadius: .ratio(0.7), angularInset: 1.6).cornerRadius(4).foregroundStyle(colour(number))
            }.frame(width: 190, height: 190).accessibilityHidden(true)
            VStack(spacing: 11) {
                ForEach(Array(parts.enumerated()), id: \.offset) { number, part in
                    HStack(alignment: .firstTextBaseline, spacing: 10) {
                        Circle().fill(colour(number)).frame(width: 10, height: 10)
                        Text(part.name).font(.cauta(.body, .regular))
                        Spacer(minLength: 12)
                        Text("\(Int((part.value / total * 100).rounded()))%\(counted ? "  ·  \(drawing.tell(part.value))" : "")").font(.cauta(.subheadline)).monospacedDigit().fixedSize()
                    }.accessibilityElement(children: .combine)
                }
            }
        }.frame(maxWidth: .infinity)
    }

    private func stats(_ drawing: Drawing) -> some View {
        LazyVGrid(columns: [GridItem(.adaptive(minimum: 132), spacing: 10, alignment: .top)], alignment: .leading, spacing: 10) {
            ForEach(Array((drawing.items ?? []).prefix(8).enumerated()), id: \.offset) { _, item in
                VStack(alignment: .leading, spacing: 4) {
                    Text(item.name?.text ?? "").font(.cauta(.footnote, .regular)).foregroundStyle(Color.soft)
                    Text(item.value?.text ?? "").font(.grand(26)).minimumScaleFactor(0.6).lineLimit(2)
                    if let note = item.note?.text, !note.isEmpty { Text(note).font(.cauta(.footnote, .regular)).foregroundStyle(Color.soft) }
                }.fixedSize(horizontal: false, vertical: true).padding(15).frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading).background(Color.brand[1].opacity(0.12), in: RoundedRectangle(cornerRadius: 20, style: .continuous))
            }
        }
    }

    /// One thing, and what belongs to it.
    private func map(_ drawing: Drawing) -> some View {
        VStack(spacing: 0) {
            Text(drawing.center?.text ?? "").font(.cauta(.body)).foregroundStyle(.white).multilineTextAlignment(.center).padding(.horizontal, 20).padding(.vertical, 10).background(Color(red: 0.04, green: 0.49, blue: 0.3), in: Capsule())
            Capsule().fill(colour(0).opacity(0.5)).frame(width: 1.5, height: 20)
            LazyVGrid(columns: [GridItem(.adaptive(minimum: 132), spacing: 10, alignment: .top)], spacing: 10) {
                ForEach(Array((drawing.items ?? []).prefix(8).enumerated()), id: \.offset) { _, item in
                    VStack(alignment: .leading, spacing: 4) {
                        Text(item.name?.text ?? "").font(.cauta(.body))
                        if let text = item.text?.text, !text.isEmpty { Text(text).font(.cauta(.subheadline, .regular)).foregroundStyle(Color.soft) }
                    }.fixedSize(horizontal: false, vertical: true).padding(14).frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
                        .background(Color.tile, in: RoundedRectangle(cornerRadius: 16, style: .continuous))
                        .overlay(alignment: .top) { Capsule().fill(colour(0)).frame(height: 2).padding(.horizontal, 16) }
                        .accessibilityElement(children: .combine)
                }
            }
        }.frame(maxWidth: .infinity)
    }

    private func steps(_ drawing: Drawing) -> some View {
        let items = drawing.items ?? []
        return VStack(alignment: .leading, spacing: 0) {
            ForEach(Array(items.enumerated()), id: \.offset) { number, item in
                HStack(alignment: .top, spacing: 14) {
                    VStack(spacing: 4) {
                        Circle().strokeBorder(colour(0), lineWidth: 2.6).frame(width: 14, height: 14).padding(.top, 5)
                        if number < items.count - 1 { Capsule().fill(.primary.opacity(0.14)).frame(width: 1.5).frame(maxHeight: .infinity) }
                    }
                    VStack(alignment: .leading, spacing: 3) {
                        if let when = item.when?.text, !when.isEmpty { Text(when).font(.cauta(.footnote)).foregroundStyle(colour(0)) }
                        Text(item.name?.text ?? "").font(.cauta(.body))
                        if let text = item.text?.text, !text.isEmpty { Text(text).font(.cauta(.body, .regular)).foregroundStyle(Color.soft) }
                    }.padding(.bottom, number < items.count - 1 ? 18 : 0).frame(maxWidth: .infinity, alignment: .leading)
                }.fixedSize(horizontal: false, vertical: true)
            }
        }
    }

    private func table(_ drawing: Drawing) -> some View {
        ScrollView(.horizontal) {
            Grid(alignment: .leading, horizontalSpacing: 20, verticalSpacing: 9) {
                if drawing.names.count > 1 { GridRow { Text(""); ForEach(drawing.names, id: \.self) { Text($0).foregroundStyle(Color.soft) } } }
                ForEach(Array(drawing.places.enumerated()), id: \.offset) { place, name in
                    GridRow { Text(name); ForEach(Array((drawing.series ?? []).prefix(4).enumerated()), id: \.offset) { _, one in Text(place < one.y.count ? one.y[place]?.number.map(drawing.tell) ?? "–" : "–").monospacedDigit().gridColumnAlignment(.trailing) } }
                }
            }.font(.cauta(.subheadline, .regular))
        }.scrollIndicators(.hidden)
    }
}

/// A question to test yourself. A tap shows the answer.
private struct Recall: View {
    let question: String, answer: String
    @State private var open = false
    var body: some View {
        Button { Touch.tap(); withAnimation(.silk) { open.toggle() } } label: {
            VStack(alignment: .leading, spacing: 9) {
                HStack(alignment: .firstTextBaseline) { Text(question).font(.cauta(.body)); Spacer(minLength: 12); Text(open ? "Hide" : "Show").font(.cauta(.footnote, .regular)).foregroundStyle(Color.soft) }
                if open { Text(answer).font(.cauta(.body, .regular)).transition(.opacity) }
            }.multilineTextAlignment(.leading).foregroundStyle(.primary).padding(15).frame(maxWidth: .infinity, alignment: .leading).background(Color.tile, in: RoundedRectangle(cornerRadius: 16, style: .continuous))
        }.buttonStyle(Soft()).accessibilityValue(open ? answer : "Answer hidden")
    }
}

private struct Bar: View {
    let from: Double, long: Double, colour: Color
    @State private var grown = false
    var body: some View {
        GeometryReader { room in
            Capsule().fill(.primary.opacity(0.08))
            Capsule().fill(colour).frame(width: max(4, room.size.width * long * (grown ? 1 : 0.02))).offset(x: room.size.width * from)
        }.frame(height: 12).onAppear { withAnimation(.smooth(duration: 0.9)) { grown = true } }
    }
}

private struct Names: View {
    let names: [String]
    var body: some View {
        Wrap(gap: 16) { ForEach(Array(names.enumerated()), id: \.offset) { number, name in HStack(spacing: 7) { Circle().fill(colour(number)).frame(width: 10, height: 10); Text(name).foregroundStyle(Color.soft) } } }.font(.cauta(.subheadline, .regular))
    }
}

/// Puts things side by side, and on the next line when there is no room.
struct Wrap: Layout {
    var gap: CGFloat = 10
    private func place(_ views: Subviews, wide: CGFloat) -> (spots: [CGRect], size: CGSize) {
        var spots: [CGRect] = [], x: CGFloat = 0, y: CGFloat = 0, high: CGFloat = 0
        for view in views {
            var size = view.sizeThatFits(.unspecified)
            if size.width > wide { size = view.sizeThatFits(ProposedViewSize(width: wide, height: nil)) }
            if x > 0, x + size.width > wide { x = 0; y += high + min(gap, 10); high = 0 }
            spots.append(CGRect(origin: CGPoint(x: x, y: y), size: size))
            x += size.width + gap; high = max(high, size.height)
        }
        return (spots, CGSize(width: spots.map(\.maxX).max() ?? 0, height: y + high))
    }
    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize { place(subviews, wide: proposal.width ?? .infinity).size }
    func placeSubviews(in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        for (view, spot) in zip(subviews, place(subviews, wide: bounds.width).spots) { view.place(at: CGPoint(x: bounds.minX + spot.minX, y: bounds.minY + spot.minY), proposal: ProposedViewSize(spot.size)) }
    }
}
