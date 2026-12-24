// Cauta's own computer: a Linux machine inside this Mac, made with the virtualization that is part of macOS.
//
// The walls: it has no network card, no microphone, no shared folder and no shared clipboard. It has a loudspeaker. There are only two small doors (vsock):
//   out:  port 1080 in the machine -> wall.sock here, where wall.py lets it reach public websites and nothing at home
//   in:   guest.sock here -> port 5000 in the machine, where guest.py does what Cauta asks
// control.sock takes one word: state, pause, resume or stop.
// Use: Room <folder with disk.raw and seed.iso> <processors> <memory in GB>

import Foundation
import Virtualization

setvbuf(stdout, nil, _IOLBF, 0)
signal(SIGPIPE, SIG_IGN)
let folder = URL(fileURLWithPath: CommandLine.arguments[1])
let processors = Int(CommandLine.arguments[2])!, memory = UInt64(CommandLine.arguments[3])!
func file(_ name: String) -> URL { folder.appendingPathComponent(name) }

func address(_ name: String) -> sockaddr_un {
    var one = sockaddr_un()
    one.sun_family = sa_family_t(AF_UNIX)
    let path = Array(file(name).path.utf8)
    precondition(path.count < 104, "The path of the socket is too long")
    withUnsafeMutableBytes(of: &one.sun_path) { $0.copyBytes(from: path) }
    return one
}

func withAddress<T>(_ name: String, _ use: (UnsafePointer<sockaddr>, socklen_t) -> T) -> T {
    var one = address(name)
    return withUnsafePointer(to: &one) { $0.withMemoryRebound(to: sockaddr.self, capacity: 1) { use($0, socklen_t(MemoryLayout<sockaddr_un>.size)) } }
}

/// Opens a private socket in the folder and calls back for everyone who knocks.
func door(_ name: String, _ opened: @escaping (Int32) -> Void) {
    unlink(file(name).path)
    let listener = socket(AF_UNIX, SOCK_STREAM, 0)
    guard withAddress(name, { bind(listener, $0, $1) }) == 0, listen(listener, 32) == 0 else { fatalError("No socket \(name)") }
    chmod(file(name).path, 0o600)
    Thread.detachNewThread { while true { let one = accept(listener, nil, nil); if one >= 0 { opened(one) } } }
}

func knock(_ name: String) -> Int32? {
    let one = socket(AF_UNIX, SOCK_STREAM, 0)
    if withAddress(name, { connect(one, $0, $1) }) == 0 { return one }
    close(one)
    return nil
}

/// Carries bytes both ways until both sides are done.
func join(_ a: Int32, _ b: Int32, _ over: @escaping () -> Void) {
    let both = DispatchGroup()
    for (from, to) in [(a, b), (b, a)] {
        both.enter()
        Thread.detachNewThread {
            var piece = [UInt8](repeating: 0, count: 65536)
            carrying: while true {
                let size = read(from, &piece, piece.count)
                if size <= 0 { break }
                var sent = 0
                while sent < size {
                    let more = piece.withUnsafeBytes { write(to, $0.baseAddress! + sent, size - sent) }
                    if more <= 0 { break carrying }
                    sent += more
                }
            }
            shutdown(to, SHUT_WR)
            both.leave()
        }
    }
    both.notify(queue: .main, execute: over)
}

final class Outwards: NSObject, VZVirtioSocketListenerDelegate {
    func listener(_ listener: VZVirtioSocketListener, shouldAcceptNewConnection connection: VZVirtioSocketConnection, from device: VZVirtioSocketDevice) -> Bool {
        guard let wall = knock("wall.sock") else { return false }
        join(connection.fileDescriptor, wall) { connection.close(); close(wall) }
        return true
    }
}

final class Watcher: NSObject, VZVirtualMachineDelegate {
    func guestDidStop(_ machine: VZVirtualMachine) { print("It switched itself off"); exit(0) }
    func virtualMachine(_ machine: VZVirtualMachine, didStopWithError error: Error) { print("It stopped: \(error.localizedDescription)"); exit(1) }
}

let setup = VZVirtualMachineConfiguration()
setup.cpuCount = processors
setup.memorySize = memory << 30
let platform = VZGenericPlatformConfiguration()
if let known = try? Data(contentsOf: file("machine.id")), let same = VZGenericMachineIdentifier(dataRepresentation: known) {
    platform.machineIdentifier = same
} else {
    try platform.machineIdentifier.dataRepresentation.write(to: file("machine.id"))
}
setup.platform = platform
let loader = VZEFIBootLoader()
loader.variableStore = FileManager.default.fileExists(atPath: file("efi").path)
    ? VZEFIVariableStore(url: file("efi")) : try VZEFIVariableStore(creatingVariableStoreAt: file("efi"))
setup.bootLoader = loader
setup.storageDevices = [
    VZVirtioBlockDeviceConfiguration(attachment: try VZDiskImageStorageDeviceAttachment(url: file("disk.raw"), readOnly: false, cachingMode: .automatic, synchronizationMode: .fsync)),
    VZVirtioBlockDeviceConfiguration(attachment: try VZDiskImageStorageDeviceAttachment(url: file("seed.iso"), readOnly: true)),
]
setup.socketDevices = [VZVirtioSocketDeviceConfiguration()]
setup.entropyDevices = [VZVirtioEntropyDeviceConfiguration()]
setup.memoryBalloonDevices = [VZVirtioTraditionalMemoryBalloonDeviceConfiguration()]
// A loudspeaker, so music comes out of this Mac's speakers. Only outwards: there is no microphone in the machine.
let speaker = VZVirtioSoundDeviceConfiguration(), outlet = VZVirtioSoundDeviceOutputStreamConfiguration()
outlet.sink = VZHostAudioOutputStreamSink()
speaker.streams = [outlet]
setup.audioDevices = [speaker]
let console = VZVirtioConsoleDeviceSerialPortConfiguration()
FileManager.default.createFile(atPath: file("console.log").path, contents: nil, attributes: [.posixPermissions: 0o600])
console.attachment = VZFileHandleSerialPortAttachment(fileHandleForReading: nil, fileHandleForWriting: try FileHandle(forWritingTo: file("console.log")))
setup.serialPorts = [console]
try setup.validate()

let machine = VZVirtualMachine(configuration: setup), watcher = Watcher(), outwards = Outwards(), listener = VZVirtioSocketListener()
machine.delegate = watcher
listener.delegate = outwards
let sockets = machine.socketDevices[0] as! VZVirtioSocketDevice
sockets.setSocketListener(listener, forPort: 1080)

door("guest.sock") { mine in
    DispatchQueue.main.async {
        guard machine.state == .running else { close(mine); return }
        sockets.connect(toPort: 5000) { result in
            guard case .success(let connection) = result else { close(mine); return }
            join(mine, connection.fileDescriptor) { connection.close(); close(mine) }
        }
    }
}

door("control.sock") { mine in
    var word = [UInt8](repeating: 0, count: 32)
    let size = read(mine, &word, word.count), asked = String(decoding: word.prefix(max(0, size)), as: UTF8.self).trimmingCharacters(in: .whitespacesAndNewlines)
    func answer(_ text: String) { _ = text.withCString { write(mine, $0, strlen($0)) }; close(mine) }
    func done(_ result: Result<Void, Error>) { if case .failure(let error) = result { answer("error: \(error.localizedDescription)") } else { answer("ok") } }
    DispatchQueue.main.async {
        switch asked {
        case "state": answer(machine.state == .running ? "running" : machine.state == .paused ? "paused" : "other")
        case "pause": machine.pause(completionHandler: done)
        case "resume": machine.resume(completionHandler: done)
        case "stop": machine.stop { error in answer(error == nil ? "ok" : "error"); exit(0) } // like pulling the plug; ask the machine first
        default: answer("error: unknown word")
        }
    }
}

machine.start { result in
    if case .failure(let error) = result { print("It did not start: \(error.localizedDescription)"); exit(1) }
    print("Started")
}
RunLoop.main.run()
