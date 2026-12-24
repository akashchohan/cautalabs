// The sound of the Cauta Ear and the pendant, unpacked and packed: the counterpart of wear/ear/sound.h.
import Foundation

struct Unpacker {
    static let frame = 320, head = 5, packet = 165
    fileprivate static let moves = [-1, -1, -1, -1, 2, 4, 6, 8]
    fileprivate static let steps = [
        7, 8, 9, 10, 11, 12, 13, 14, 16, 17, 19, 21, 23, 25, 28, 31, 34, 37, 41, 45, 50, 55, 60, 66, 73, 80, 88, 97, 107, 118, 130, 143, 157, 173, 190, 209, 230, 253, 279, 307, 337, 371, 408, 449, 494, 544, 598, 658, 724, 796, 876, 963, 1060, 1166, 1282, 1411, 1552, 1707, 1878, 2066, 2272, 2499, 2749, 3024, 3327, 3660, 4026, 4428, 4871, 5358, 5894, 6484, 7132, 7845, 8630, 9493, 10442, 11487, 12635, 13899, 15289, 16818, 18500, 20350, 22385, 24623, 27086, 29794, 32767,
    ]
    private var next: UInt16?
    private var rest: [Int16] = []
    private(set) var lost = 0

    /// Tenths of a second, 1,600 numbers each, as the ears want them. What was lost on the way becomes silence, so time stays right.
    mutating func add(_ packet: Data) -> [Data] {
        let bytes = [UInt8](packet)
        guard bytes.count == Self.packet, bytes[4] < 89 else { return [] }
        let number = UInt16(bytes[0]) | UInt16(bytes[1]) << 8
        if let next {
            let gap = number &- next
            if gap > 0x8000 { return [] } // an old one, too late
            if gap < 50 { lost += Int(gap); rest.append(contentsOf: repeatElement(0, count: Int(gap) * Self.frame)) }
        }
        next = number &+ 1
        var value = Int(Int16(bitPattern: UInt16(bytes[2]) | UInt16(bytes[3]) << 8)), index = Int(bytes[4])
        for i in 0..<Self.frame {
            let code = Int(i & 1 == 0 ? bytes[Self.head + i / 2] & 15 : bytes[Self.head + i / 2] >> 4), step = Self.steps[index]
            var move = step >> 3
            if code & 4 != 0 { move += step }
            if code & 2 != 0 { move += step >> 1 }
            if code & 1 != 0 { move += step >> 2 }
            value = min(32_767, max(-32_768, value + (code & 8 != 0 ? -move : move)))
            index = min(88, max(0, index + Self.moves[code & 7]))
            rest.append(Int16(value))
        }
        var pieces: [Data] = []
        while rest.count >= 1_600 {
            pieces.append(rest.prefix(1_600).withUnsafeBytes { Data($0) })
            rest.removeFirst(1_600)
        }
        return pieces
    }

    static func loudness(_ piece: Data) -> Float {
        let sum = piece.withUnsafeBytes { raw in raw.bindMemory(to: Int16.self).reduce(Float(0)) { $0 + Float($1) * Float($1) } }
        return (sum / Float(max(1, piece.count / 2))).squareRoot() / 32_768
    }
}

/// 20 ms of sound, 640 bytes, into a packet of 165: for the pendant's loudspeaker.
struct Squeezer {
    private var value = 0, index = 0, number: UInt16 = 0

    mutating func pack(_ sound: Data) -> Data {
        let start = UInt16(bitPattern: Int16(value))
        var out = Data([UInt8(number & 255), UInt8(number >> 8), UInt8(start & 255), UInt8(start >> 8), UInt8(index)])
        number &+= 1
        let samples = sound.withUnsafeBytes { raw in (0..<Unpacker.frame).map { Int(raw.loadUnaligned(fromByteOffset: 2 * $0, as: Int16.self)) } }
        var low = 0
        for (i, sample) in samples.enumerated() {
            var step = Unpacker.steps[index], gap = sample - value, code = 0, move = step >> 3
            if gap < 0 { code = 8; gap = -gap }
            if gap >= step { code |= 4; gap -= step; move += step }
            step >>= 1
            if gap >= step { code |= 2; gap -= step; move += step }
            step >>= 1
            if gap >= step { code |= 1; move += step }
            value = min(32_767, max(-32_768, value + (code & 8 != 0 ? -move : move)))
            index = min(88, max(0, index + Unpacker.moves[code & 7]))
            if i & 1 == 0 { low = code } else { out.append(UInt8(low | code << 4)) }
        }
        return out
    }
}
