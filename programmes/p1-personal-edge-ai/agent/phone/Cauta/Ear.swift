// The Cauta Ear: the small microphone board (wear/ear), over Bluetooth. While it is near, its sound takes the place of the
// iPhone's own microphone. Only while Cauta speaks the iPhone listens itself, because it can take that voice out.
import CoreBluetooth
import SwiftUI

@MainActor @Observable
final class Ear {
    static let shared = Ear()
    enum State: String { case off, noBluetooth, notAllowed, looking, pairing, refused, near }

    private(set) var state = State.off
    /// What the board tells about itself: its program, the clock, how loud, where from, what was lost.
    private(set) var news: [String: String] = [:]
    var wanted = UserDefaults.standard.bool(forKey: "ear") { didSet { UserDefaults.standard.set(wanted, forKey: "ear"); wanted ? radio.start() : radio.stop() } }
    @ObservationIgnored private let radio = Radio()
    @ObservationIgnored private var presses: Int?

    private init() {
        #if targetEnvironment(simulator)
        if wanted { state = .near; news = ["array": "1.0.4", "rate": "16000", "angle": "85", "peak": "5200", "gain": "0", "lost": "0"] } // it has no Bluetooth: only to look at
        #else
        radio.tell = { [weak self] state in Task { @MainActor in self?.state = state; if state != .near { self?.news = [:]; self?.presses = nil } } }
        radio.hear = { [weak self] news in Task { @MainActor in self?.heard(news) } }
        if wanted { radio.start() }
        #endif
    }

    /// While the app is closed there is no Bluetooth either.
    func sleep(_ on: Bool) { if wanted { on ? radio.stop() : radio.start() } }

    var about: String {
        switch state {
        case .off: "Off"
        case .noBluetooth: "Bluetooth is switched off"
        case .notAllowed: "Allow Bluetooth in Settings > Apps > Cauta"
        case .looking: "Looking for it. Has it got power?"
        case .pairing: "Connecting. The first time it needs its six digits"
        case .refused: "The digits were wrong, or it forgot this phone. In iOS Settings > Bluetooth forget “Cauta Ear”, then switch this off and on"
        case .near: (Int(news["rate"] ?? "") ?? 16_000) < 14_000 ? "Connected, but its microphones are silent" : "Connected"
        }
    }

    /// For the Pi, so the page and Cauta's answers know it too.
    var short: String { state == .off ? "" : state == .near ? "connected" : "not near" }

    /// How much louder the board makes the voice: each step doubles it.
    func gain(_ step: Int) { news["gain"] = "\(step)"; radio.order("G\(step)") }

    private func heard(_ words: [String: String]) {
        news = words
        guard let now = Int(words["press"] ?? "") else { return }
        if let presses, now > presses { Task { await Cauta.shared.pressRing() } }
        presses = now
    }
}

/// Which microphone counts at this moment. The sound threads ask it for every tenth of a second.
final class Mix: @unchecked Sendable {
    static let shared = Mix()
    private let lock = NSLock()
    private var speaks = false, rests = false, spokeUntil = 0.0, earAt = -9.0
    private var sink: (@Sendable (Data, Float) -> Void)?
    private var order: (@Sendable (String) -> Void)?
    private var now: Double { ProcessInfo.processInfo.systemUptime }

    /// Someone wants to listen (a talk, a long recording), or nobody does any more.
    func open(_ new: (@Sendable (Data, Float) -> Void)?) {
        let tell = lock.withLock { sink = new; return order }
        tell?(new != nil ? "S" : "X")
    }
    func radio(_ new: (@Sendable (String) -> Void)?) {
        let (on, calm) = lock.withLock { order = new; return (sink != nil, rests) }
        new?(calm ? "W1" : "W0")
        new?(on ? "S" : "X")
    }
    /// Cauta only waits for its name: the board sends almost nothing while the room is quiet.
    func rest(_ on: Bool) {
        let tell = lock.withLock { () -> (@Sendable (String) -> Void)? in
            guard on != rests else { return nil }
            rests = on
            return order
        }
        tell?(on ? "W1" : "W0")
    }
    var isOpen: Bool { lock.withLock { sink != nil } }

    func speaking(_ on: Bool) { lock.withLock { if speaks, !on { spokeUntil = now + 0.4 }; speaks = on } }
    /// The iPhone's own microphone counts while Cauta speaks, or when nothing came from the ear for a second.
    var takesPhone: Bool { lock.withLock { speaks || now < spokeUntil || now - earAt > 1 } }
    func ear(_ piece: Data) {
        let to = lock.withLock { () -> (@Sendable (Data, Float) -> Void)? in
            earAt = now
            return speaks || now < spokeUntil ? nil : sink
        }
        to?(piece, Unpacker.loudness(piece))
    }
}

/// The Bluetooth side, on a queue of its own. iOS keeps the wish to connect, so it comes back by itself when the board is near.
private final class Radio: NSObject, CBCentralManagerDelegate, CBPeripheralDelegate, @unchecked Sendable {
    private static func name(_ n: Int) -> CBUUID { CBUUID(string: "C4A7A00\(n)-6561-7220-8000-436175746121") }
    var tell: (@Sendable (Ear.State) -> Void)?
    var hear: (@Sendable ([String: String]) -> Void)?

    private let work = DispatchQueue(label: "ear", qos: .userInitiated)
    private var central: CBCentralManager?
    private var board: CBPeripheral?
    private var orders: CBCharacteristic?
    private var unpacker = Unpacker()
    private var on = false

    func start() { work.async { [self] in
        guard !on else { return }
        on = true
        if central == nil { central = CBCentralManager(delegate: self, queue: work) } else { look() } // the first time, iOS asks you here
    } }
    func stop() { work.async { [self] in
        on = false
        order("X")
        Mix.shared.radio(nil)
        central?.stopScan()
        if let board { central?.cancelPeripheralConnection(board) }
        (board, orders) = (nil, nil)
        tell?(.off)
    } }
    func order(_ words: String) { work.async { [self] in
        guard let board, let orders, board.state == .connected else { return }
        board.writeValue(Data(words.utf8), for: orders, type: .withResponse)
    } }

    private func look() {
        guard on, let central else { return }
        switch central.state {
        case .poweredOn:
            tell?(.looking)
            if let id = UserDefaults.standard.string(forKey: "ear-id").flatMap(UUID.init), let known = central.retrievePeripherals(withIdentifiers: [id]).first { take(known) }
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
        Mix.shared.radio(nil)
        orders = nil
        guard on else { return }
        work.asyncAfter(deadline: .now() + 1) { [weak self] in
            guard let self, self.on, let board = self.board, board.state == .disconnected else { return }
            self.tell?(.looking)
            self.central?.connect(board)
        }
    }

    func peripheral(_ board: CBPeripheral, didDiscoverServices error: Error?) {
        guard let service = board.services?.first(where: { $0.uuid == Self.name(0) }) else { return }
        board.discoverCharacteristics([Self.name(1), Self.name(2), Self.name(3)], for: service)
    }
    func peripheral(_ board: CBPeripheral, didDiscoverCharacteristicsFor service: CBService, error: Error?) {
        if let state = service.characteristics?.first(where: { $0.uuid == Self.name(2) }) { board.readValue(for: state) } // now iOS asks for the six digits
    }
    func peripheral(_ board: CBPeripheral, didUpdateValueFor which: CBCharacteristic, error: Error?) {
        if which.uuid == Self.name(1) {
            if let packet = which.value { unpacker.add(packet).forEach(Mix.shared.ear) }
            return
        }
        guard error == nil, let value = which.value else { tell?(.refused); return }
        if orders == nil { ready(board, which.service) }
        hear?(Dictionary(String(decoding: value, as: UTF8.self).split(separator: " ").compactMap { pair in
            let sides = pair.split(separator: "=", maxSplits: 1).map(String.init)
            return sides.count == 2 ? (sides[0], sides[1]) : nil
        }, uniquingKeysWith: { $1 }))
    }
    private func ready(_ board: CBPeripheral, _ service: CBService?) {
        for one in service?.characteristics ?? [] {
            if one.uuid == Self.name(3) { orders = one } else { board.setNotifyValue(true, for: one) }
        }
        guard orders != nil else { return }
        UserDefaults.standard.set(board.identifier.uuidString, forKey: "ear-id")
        unpacker = Unpacker()
        tell?(.near)
        Mix.shared.radio { [weak self] words in self?.order(words) }
    }
}
