// Your devices and their batteries, and the Cauta Ear: the first thing in Settings.
import SwiftUI

struct Device: Identifiable {
    let kind: String, name: String, about: String
    let percent: Int?
    let on: Bool
    var here = true // something can be sent to it now
    var id: String { name }
    var icon: String { ["pendant": "circle.circle", "glasses": "eyeglasses", "phone": "iphone", "ear": "mic.fill", "mac": "laptopcomputer", "pi": "cpu"][kind] ?? "circle" }

    static func list(_ answer: Any?) -> [Device] {
        ((answer as? [[String: Any]]) ?? []).compactMap { one in
            guard let kind = one["kind"] as? String, let name = one["name"] as? String, kind != "phone", kind != "ear" else { return nil } // this phone knows those better
            var words: [String] = []
            if one["charging"] as? Bool == true { words.append("charging") }
            else if let until = (one["until"] as? Double).map(Date.init(timeIntervalSince1970:)), until > .now {
                words.append(until.timeIntervalSinceNow > 20 * 3600 ? "lasts more than a day" : "until about \(until.formatted(date: .omitted, time: .shortened))")
            }
            if let at = (one["at"] as? Double).map(Date.init(timeIntervalSince1970:)), at.timeIntervalSinceNow < -1200 { words.append("at \(at.formatted(date: .omitted, time: .shortened))") }
            if let about = one["about"] as? String, !about.isEmpty { words.append(about) }
            return Device(kind: kind, name: name, about: [words.joined(separator: ", "), one["help"] as? String ?? ""].filter { !$0.isEmpty }.joined(separator: ". "), percent: (one["percent"] as? NSNumber)?.intValue, on: one["on"] as? Bool ?? (one["percent"] != nil), here: one["here"] as? Bool ?? false)
        }
    }
    @MainActor static var phone: Device {
        let phone = UIDevice.current, level = Int((phone.batteryLevel * 100).rounded())
        return Device(kind: "phone", name: "This iPhone", about: phone.batteryState == .unplugged || level < 0 ? "" : "charging", percent: level < 0 ? nil : level, on: true)
    }
}

struct DeviceRow: View {
    let device: Device
    var body: some View {
        HStack(spacing: 14) {
            Image(systemName: device.icon).font(.system(size: 20, weight: .medium)).foregroundStyle(device.on ? Color.icon : Color.soft)
                .frame(width: 46, height: 46).background(device.on ? Color.icon.opacity(0.14) : Color.primary.opacity(0.06), in: RoundedRectangle(cornerRadius: 15, style: .continuous))
            VStack(alignment: .leading, spacing: 5) {
                HStack { Text(device.name).font(.read); Spacer(); if let percent = device.percent { Text("\(percent)%").monospacedDigit().contentTransition(.numericText()) } }
                if !device.about.isEmpty { Text(device.about).font(.cauta(.subheadline, .regular)).foregroundStyle(Color.soft) }
                if let percent = device.percent {
                    Capsule().fill(Color.primary.opacity(0.12)).frame(height: 6)
                        .overlay(alignment: .leading) { GeometryReader { space in Capsule().fill(percent <= 20 ? Color.orange : Color.brand[1]).frame(width: max(6, space.size.width * Double(percent) / 100)) } }
                }
            }
        }.padding(.vertical, 5).accessibilityElement(children: .combine)
    }
}

/// The small microphone board: on or off, how it is, and how loud it hears you.
struct EarRows: View {
    @State private var ear = Ear.shared
    var body: some View {
        @Bindable var ear = ear
        Toggle(isOn: $ear.wanted) {
            VStack(alignment: .leading, spacing: 3) {
                Text("Listen through the Cauta Ear")
                Text(ear.state == .off ? "Your small Bluetooth microphone" : ear.about).font(.cauta(.subheadline, .regular)).foregroundStyle(ear.state == .near ? Color.icon : Color.soft)
            }.padding(.vertical, 4)
        }.onChange(of: ear.wanted) { Touch.go() }
        if ear.state == .near {
            Picker("How loud it hears", selection: Binding { Int(ear.news["gain"] ?? "") ?? 0 } set: { Touch.step(); ear.gain($0) }) {
                ForEach(0..<6) { Text($0 == 0 ? "Normal" : "\(1 << $0)× louder").tag($0) }
            }
            if let angle = Int(ear.news["angle"] ?? ""), angle >= 0 { LabeledContent("The voice comes from", value: "\(angle)°") }
        }
    }
}
