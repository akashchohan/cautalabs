// Makes letters.h: the pendant's letters as small pictures, 16 shades each, with softly rounded ends.
//   swiftc -O -o /tmp/letters letters.swift && /tmp/letters Montserrat-Medium.ttf > letters.h
// Montserrat: Copyright 2011 The Montserrat Project Authors, SIL Open Font License 1.1 (https://openfontlicense.org).
import CoreGraphics
import CoreText
import Foundation

let descriptor = CTFontManagerCreateFontDescriptorFromData(try! Data(contentsOf: URL(fileURLWithPath: CommandLine.arguments[1])) as CFData)!
let usual = (32...126).map { $0 } + (0xA1...0xFF).filter { $0 != 0xAD } + [0x131, 0x152, 0x153, 0x160, 0x161, 0x17D, 0x17E, 0x2013, 0x2014, 0x2018, 0x2019, 0x201C, 0x201D, 0x2022, 0x2026, 0x20AC, 0x20B9]
let sets: [(String, CGFloat, [Int])] = [("SMALL", 22, usual), ("TEXT", 29, usual), ("BIG", 42, usual), ("CLOCK", 118, "0123456789:".unicodeScalars.map { Int($0.value) })]
let fine = 6 // drawn this much larger first

/// Cut away what a disc cannot reach inside the letter: sharp ends become round.
func rounded(_ on: [Bool], _ w: Int, _ h: Int, _ r: Int) -> [Bool] {
    var disc: [(Int, Int)] = []
    for y in -r...r { for x in -r...r where x * x + y * y <= r * r { disc.append((x, y)) } }
    let edge = disc.filter { x, y in (x.magnitude + 1) * (x.magnitude + 1) + y.magnitude * y.magnitude > r * r || (y.magnitude + 1) * (y.magnitude + 1) + x.magnitude * x.magnitude > r * r }
    var out = [Bool](repeating: false, count: w * h)
    for y in r..<h - r { for x in r..<w - r where on[y * w + x] && edge.allSatisfy({ on[(y + $0.1) * w + x + $0.0] }) {
        for (dx, dy) in disc { out[(y + dy) * w + x + dx] = true }
    } }
    return out
}

print("// Made by letters.swift from Montserrat Medium (SIL Open Font License 1.1). Do not change by hand.\n#pragma once\n#include <cstdint>\n")
print("struct Letter { uint16_t code; uint8_t w, h; int8_t left, top; uint16_t wide; uint32_t at; }; // wide: in sixteenths of a point\nstruct Letters { const Letter *all; int count, size; const uint8_t *shades; };\n")
for (name, size, codes) in sets {
    let font = CTFontCreateWithFontDescriptor(descriptor, size * CGFloat(fine), nil)
    var letters: [String] = [], shades: [UInt8] = []
    for code in codes {
        var character = [UniChar(code)], glyph = [CGGlyph(0)], advance = CGSize.zero
        guard CTFontGetGlyphsForCharacters(font, &character, &glyph, 1) else { continue }
        CTFontGetAdvancesForGlyphs(font, .horizontal, glyph, &advance, 1)
        let box = CTFontGetBoundingRectsForGlyphs(font, .horizontal, glyph, nil, 1)
        let r = Int(size * CGFloat(fine) * 0.034), edge = r + fine
        let left = Int((box.minX / CGFloat(fine)).rounded(.down)) - 1, top = Int((box.maxY / CGFloat(fine)).rounded(.up)) + 1
        let w = box.isEmpty ? 0 : Int((box.maxX / CGFloat(fine)).rounded(.up)) + 1 - left, h = box.isEmpty ? 0 : top - Int((box.minY / CGFloat(fine)).rounded(.down)) + 1
        var tiny = [UInt8]()
        if w > 0 {
            let W = w * fine + 2 * edge, H = h * fine + 2 * edge
            var bytes = [UInt8](repeating: 0, count: W * H)
            let pen = CGContext(data: &bytes, width: W, height: H, bitsPerComponent: 8, bytesPerRow: W, space: CGColorSpaceCreateDeviceGray(), bitmapInfo: 0)!
            pen.setFillColor(gray: 1, alpha: 1)
            var move = CGAffineTransform(translationX: CGFloat(edge - left * fine), y: CGFloat(H - edge - top * fine))
            pen.addPath(CTFontCreatePathForGlyph(font, glyph[0], nil)!.copy(using: &move)!)
            pen.fillPath()
            let sharp = bytes.map { $0 > 127 }, soft = rounded(sharp, W, H, r)
            let on = soft.filter { $0 }.count * 100 > sharp.filter { $0 }.count * 93 ? soft : sharp // a thin sign such as ° stays as it is
            for y in 0..<h { for x in 0..<w {
                var sum = 0
                for a in 0..<fine { for b in 0..<fine where on[(edge + y * fine + a) * W + edge + x * fine + b] { sum += 1 } }
                tiny.append(UInt8((sum * 15 + fine * fine / 2) / (fine * fine)))
            } }
        }
        letters.append("{\(code),\(w),\(h),\(left),\(top),\(Int((advance.width / CGFloat(fine) * 16).rounded())),\(shades.count)}")
        if tiny.count % 2 == 1 { tiny.append(0) }
        for i in stride(from: 0, to: tiny.count, by: 2) { shades.append(tiny[i] | tiny[i + 1] << 4) }
    }
    print("static const Letter \(name)_ALL[] = {\(letters.joined(separator: ","))};")
    print("static const uint8_t \(name)_SHADES[] = {\(shades.map(String.init).joined(separator: ","))};")
    print("static const Letters \(name) = {\(name)_ALL, \(letters.count), \(Int(size)), \(name)_SHADES};\n")
}
