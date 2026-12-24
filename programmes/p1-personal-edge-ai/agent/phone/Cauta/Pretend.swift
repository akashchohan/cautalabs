// Only for tests in the simulator: a microphone and a camera made of files in /tmp/cauta-pretend, so nothing in the
// room is heard or seen. The real iPhone version does not contain this.
#if targetEnvironment(simulator)
import CoreImage
import Foundation

enum Pretend {
    static let folder = URL(filePath: "/tmp/cauta-pretend")
    /// With a file named "ear" there, the sound comes as if from the Cauta Ear.
    static var ear: Bool { FileManager.default.fileExists(atPath: folder.appending(path: "ear").path) }
    private static func date(_ file: URL) -> Date? { (try? FileManager.default.attributesOfItem(atPath: file.path))?[.modificationDate] as? Date }

    /// Quiet noise, and what is in say.raw (16,000 whole numbers a second) each time that file is written anew.
    static func microphone(_ done: @escaping @Sendable (Data, Float) -> Void) -> Task<Void, Never> {
        Task.detached {
            let file = folder.appending(path: "say.raw")
            var heard = date(file), rest = Data(), next = ContinuousClock.now
            while !Task.isCancelled {
                if let new = date(file), new != heard { heard = new; rest = (try? Data(contentsOf: file)) ?? Data() }
                var piece = Data(rest.prefix(3_200))
                rest = Data(rest.dropFirst(3_200))
                while piece.count < 3_200 { withUnsafeBytes(of: Int16.random(in: -40...40)) { piece.append(contentsOf: $0) } }
                let sum = piece.withUnsafeBytes { raw in raw.bindMemory(to: Int16.self).reduce(Float(0)) { $0 + Float($1) * Float($1) } }
                done(piece, (sum / 1_600).squareRoot() / 32_768)
                next += .milliseconds(100)
                try? await Task.sleep(until: next, clock: .continuous)
            }
        }
    }

    static func camera() -> CVPixelBuffer? {
        guard let image = CIImage(contentsOf: folder.appending(path: "see.jpg")) else { return nil }
        var picture: CVPixelBuffer?
        CVPixelBufferCreate(nil, Int(image.extent.width), Int(image.extent.height), kCVPixelFormatType_32BGRA, nil, &picture)
        if let picture { CIContext().render(image, to: picture) }
        return picture
    }
}
#endif
