// Unpacks what ear_test.cpp packed, with the app's own code, and says how close it is. Every 40th packet can be lost.
import Foundation
let names = CommandLine.arguments, packets = try! Data(contentsOf: URL(fileURLWithPath: names[1])), lose = names[4] == "lose"
var unpacker = Unpacker(), sound = Data()
for (n, at) in stride(from: 0, to: packets.count - 164, by: 165).enumerated() where !(lose && n % 40 == 39) { unpacker.add(packets.subdata(in: at..<at + 165)).forEach { sound.append($0) } }
try! sound.write(to: URL(fileURLWithPath: names[3]))
func numbers(_ data: Data) -> [Double] { data.withUnsafeBytes { $0.bindMemory(to: Int16.self).map(Double.init) } }
let first = numbers(try! Data(contentsOf: URL(fileURLWithPath: names[2]))), second = numbers(sound)
var best = -99.0
for late in 0..<30 { // the filter is a little late
    var voice = 0.0, wrong = 0.0
    for i in 0..<min(first.count, second.count - late) { voice += first[i] * first[i]; wrong += pow(first[i] - second[i + late], 2) }
    best = max(best, 10 * log10(voice / wrong))
}
print("\(second.count / 16) ms, lost \(unpacker.lost) packets, \(String(format: "%.1f", best)) dB cleaner than its mistakes")
