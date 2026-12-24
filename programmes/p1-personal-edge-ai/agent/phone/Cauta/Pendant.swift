// Cauta's pendant (wear/pendant), over Bluetooth, for when it is not on the Mac's cable. The iPhone only passes on: lines of
// text and sound between the pendant and the Pi (core/pendant.py), which does the thinking.
import CoreBluetooth
import SwiftUI

@MainActor @Observable
final class Pendant {
    static let shared = Pendant()
    private(set) var state = Ear.State.off
    /// What it tells about itself: battery, card, which of its parts answered.
    private(set) var news: [String: String] = [:]
    var wanted = UserDefaults.standard.bool(forKey: "pendant") { didSet { UserDefaults.standard.set(wanted, forKey: "pendant"); wanted ? air.start() : close() } }
    @ObservationIgnored private let air = Air()
    @ObservationIgnored private var line: URLSessionWebSocketTask?

    private init() {
        #if targetEnvironment(simulator)
        if wanted { state = .near; news = ["battery": "80", "charging": "0", "card": "29000", "link": "air"] } // only to look at
        #else
        air.tell = { [weak self] state in Task { @MainActor in self?.state = state; if state != .near { self?.news = [:]; self?.hangUp() } } }
        air.words = { [weak self] words in Task { @MainActor in self?.said(words) } }
        air.sound = { [weak self] piece in Task { @MainActor in self?.pass(.data(piece)) } }
        if wanted { air.start() }
        #endif
    }

    var about: String {
        switch state {
        case .off: "Off"
        case .noBluetooth: "Bluetooth is switched off"
        case .notAllowed: "Allow Bluetooth in Settings > Apps > Cauta"
        case .looking: "Looking for it. Is it switched on?"
        case .pairing: "Connecting. The first time, type the six digits from its screen"
        case .refused: "The digits were wrong, or it forgot this phone. In iOS Settings > Bluetooth forget “Cauta Pendant”, then switch this off and on"
        case .near:
            [news["link"] == "cable" ? "On the Mac's cable" : "Connected", Int(news["battery"] ?? "").flatMap { $0 < 0 ? nil : "\($0)%" }, news["charging"] == "1" ? "charging" : nil,
             Int(news["card"] ?? "").flatMap { $0 < 0 ? "no card" : nil }].compactMap { $0 }.joined(separator: ", ")
        }
    }

    private func close() { air.stop(); hangUp() }
    /// While the app is closed there is no Bluetooth either.
    func sleep(_ on: Bool) { if wanted { on ? close() : air.start() } }
    private func hangUp() { line?.cancel(with: .goingAway, reason: nil); line = nil }

    /// A whole line from the pendant. It tells how it is every 20 seconds, which also brings a lost line to the Pi back.
    private func said(_ words: String) {
        if words.hasPrefix("v=1") {
            news = Dictionary(words.split(separator: " ").compactMap { pair in
                let sides = pair.split(separator: "=", maxSplits: 1).map(String.init)
                return sides.count == 2 ? (sides[0], sides[1]) : nil
            }, uniquingKeysWith: { $1 })
            if news["link"] == "cable" { hangUp(); return } // the Mac does it now: one way is enough
        }
        pass(.string(words))
    }
    private func pass(_ what: URLSessionWebSocketTask.Message) {
        guard Cauta.shared.pi.isSignedIn else { return }
        if line == nil { open() }
        guard let line else { return }
        line.send(what) { [weak self] problem in if problem != nil { Task { @MainActor in self?.lost(line) } } }
    }
    private func open() {
        let new = Cauta.shared.pi.pendant()
        line = new
        new.resume()
        if !news.isEmpty { new.send(.string("v=1 pendant " + news.filter { $0.key != "v" }.map { "\($0.key)=\($0.value)" }.joined(separator: " "))) { _ in } } // first of all, how it is
        Task { [weak self, air] in
            while let message = try? await new.receive() {
                switch message {
                case .string(let words): for one in words.split(separator: "\n") { air.send(String(one)) }
                case .data(let sound): air.play(sound)
                @unknown default: break
                }
            }
            self?.lost(new)
        }
    }
    private func lost(_ old: URLSessionWebSocketTask) { if line === old { line = nil } }
}

struct PendantRows: View {
    @State private var pendant = Pendant.shared
    var body: some View {
        @Bindable var pendant = pendant
        Toggle(isOn: $pendant.wanted) {
            VStack(alignment: .leading, spacing: 3) {
                Text("Use my pendant")
                Text(pendant.state == .off ? "Cauta on a small round screen" : pendant.about).font(.cauta(.subheadline, .regular)).foregroundStyle(pendant.state == .near ? Color.icon : Color.soft)
            }.padding(.vertical, 4)
        }.onChange(of: pendant.wanted) { Touch.go() }
    }
}

/// The Bluetooth side, on a queue of its own. iOS keeps the wish to connect, so it comes back by itself.
private final class Air: NSObject, CBCentralManagerDelegate, CBPeripheralDelegate, @unchecked Sendable {
    private static func name(_ n: Int) -> CBUUID { CBUUID(string: "C4A7B00\(n)-6561-7220-8000-436175746121") }
    var tell: (@Sendable (Ear.State) -> Void)?
    var words: (@Sendable (String) -> Void)?
    var sound: (@Sendable (Data) -> Void)?

    private let work = DispatchQueue(label: "pendant", qos: .userInitiated)
    private var central: CBCentralManager?
    private var board: CBPeripheral?
    private var orders: CBCharacteristic?, voice: CBCharacteristic?
    private var unpacker = Unpacker(), packer = Squeezer()
    private var rest = Data(), waiting: [Data] = [] // sound for the pendant
    private var on = false

    func start() { work.async { [self] in
        guard !on else { return }
        on = true
        if central == nil { central = CBCentralManager(delegate: self, queue: work) } else { look() }
    } }
    func stop() { work.async { [self] in
        on = false
        central?.stopScan()
        if let board { central?.cancelPeripheralConnection(board) }
        (board, orders, voice) = (nil, nil, nil)
        tell?(.off)
    } }

    /// A line of text, in as many pieces as Bluetooth needs. Each is confirmed, so they stay whole and in order.
    func send(_ line: String) { work.async { [self] in
        guard let board, let orders, board.state == .connected else { return }
        if line == "hush" { rest = Data(); waiting = [] }
        var left = Data((line + "\n").utf8)
        while !left.isEmpty {
            board.writeValue(Data(left.prefix(180)), for: orders, type: .withResponse)
            left = Data(left.dropFirst(180))
        }
    } }
    func play(_ sound: Data) { work.async { [self] in
        guard voice != nil else { return }
        rest.append(sound)
        while rest.count >= Unpacker.frame * 2 {
            waiting.append(packer.pack(Data(rest.prefix(Unpacker.frame * 2))))
            rest = Data(rest.dropFirst(Unpacker.frame * 2))
        }
        flow()
    } }
    private func flow() {
        guard let board, let voice, board.state == .connected else { waiting = []; return }
        while !waiting.isEmpty, board.canSendWriteWithoutResponse { board.writeValue(waiting.removeFirst(), for: voice, type: .withoutResponse) }
    }
    func peripheralIsReady(toSendWriteWithoutResponse board: CBPeripheral) { flow() }

    private func look() {
        guard on, let central else { return }
        switch central.state {
        case .poweredOn:
            tell?(.looking)
            if let id = UserDefaults.standard.string(forKey: "pendant-id").flatMap(UUID.init), let known = central.retrievePeripherals(withIdentifiers: [id]).first { take(known) }
            else { central.scanForPeripherals(withServices: [Self.name(0)]) }
        case .unauthorized: tell?(.notAllowed)
        case .poweredOff, .unsupported: tell?(.noBluetooth)
        default: break
        }
    }
    private func take(_ found: CBPeripheral) {
        board = found
        found.delegate = self
        central?.connect(found) // waits as long as it takes, without scanning
    }
    func centralManagerDidUpdateState(_ central: CBCentralManager) { look() }
    func centralManager(_ central: CBCentralManager, didDiscover found: CBPeripheral, advertisementData: [String: Any], rssi: NSNumber) {
        guard board == nil else { return }
        central.stopScan()
        take(found)
    }
    func centralManager(_ central: CBCentralManager, didConnect board: CBPeripheral) {
        tell?(.pairing)
        board.discoverServices([Self.name(0)])
    }
    func centralManager(_ central: CBCentralManager, didFailToConnect board: CBPeripheral, error: Error?) { again() }
    func centralManager(_ central: CBCentralManager, didDisconnectPeripheral board: CBPeripheral, error: Error?) { again() }
    private func again() {
        (orders, voice, rest, waiting) = (nil, nil, Data(), [])
        guard on else { return }
        work.asyncAfter(deadline: .now() + 1) { [weak self] in
            guard let self, self.on, let board = self.board, board.state == .disconnected else { return }
            self.tell?(.looking)
            self.central?.connect(board)
        }
    }

    func peripheral(_ board: CBPeripheral, didDiscoverServices error: Error?) {
        guard let service = board.services?.first(where: { $0.uuid == Self.name(0) }) else { return }
        board.discoverCharacteristics((1...4).map(Self.name), for: service)
    }
    func peripheral(_ board: CBPeripheral, didDiscoverCharacteristicsFor service: CBService, error: Error?) {
        if let state = service.characteristics?.first(where: { $0.uuid == Self.name(2) }) { board.readValue(for: state) } // now iOS asks for the six digits
    }
    func peripheral(_ board: CBPeripheral, didUpdateValueFor which: CBCharacteristic, error: Error?) {
        if which.uuid == Self.name(1) {
            if let packet = which.value { unpacker.add(packet).forEach { sound?($0) } }
            return
        }
        guard error == nil, let value = which.value else { tell?(.refused); return }
        if orders == nil { ready(board, which.service) } else {
            for line in String(decoding: value, as: UTF8.self).split(separator: "\n") { words?(String(line)) }
        }
    }
    private func ready(_ board: CBPeripheral, _ service: CBService?) {
        for one in service?.characteristics ?? [] {
            switch one.uuid {
            case Self.name(3): orders = one
            case Self.name(4): voice = one
            default: board.setNotifyValue(true, for: one)
            }
        }
        guard orders != nil else { return }
        UserDefaults.standard.set(board.identifier.uuidString, forKey: "pendant-id")
        (unpacker, packer) = (Unpacker(), Squeezer())
        tell?(.near)
        words?("v=1 pendant link=air") // opens the line to the Pi at once
    }
}
