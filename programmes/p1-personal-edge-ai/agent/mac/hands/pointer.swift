// Cauta's ring beside the cursor while Cauta is using this Mac, so you see at once whose hand it is.
// It needs no permission: it cannot see the screen or press anything. Lines on its input: "show" and "hide".
import AppKit

final class Ring: NSView {
    override func draw(_ area: NSRect) {
        let place = bounds.insetBy(dx: 7, dy: 7), ring = NSBezierPath(ovalIn: place)
        let glow = NSShadow()
        glow.shadowBlurRadius = 7
        glow.shadowColor = NSColor(red: 0.27, green: 0.72, blue: 1, alpha: 0.9)
        NSGraphicsContext.saveGraphicsState()
        glow.set()
        NSColor.white.setStroke()
        ring.lineWidth = 6
        ring.stroke()
        NSGraphicsContext.restoreGraphicsState()
        let band = NSBezierPath(ovalIn: place.insetBy(dx: -2, dy: -2))
        band.append(NSBezierPath(ovalIn: place.insetBy(dx: 2, dy: 2)))
        band.windingRule = .evenOdd
        NSGradient(colors: [NSColor(red: 0.27, green: 0.72, blue: 1, alpha: 1), NSColor(red: 0.54, green: 0.42, blue: 1, alpha: 1),
                            NSColor(red: 1, green: 0.44, blue: 0.57, alpha: 1)])?.draw(in: band, angle: -45)
    }
}

let app = NSApplication.shared
app.setActivationPolicy(.accessory)
let size: CGFloat = 34
let panel = NSPanel(contentRect: NSRect(x: 0, y: 0, width: size, height: size), styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false)
panel.isOpaque = false
panel.backgroundColor = .clear
panel.hasShadow = false
panel.ignoresMouseEvents = true
panel.level = .screenSaver
panel.sharingType = .none // not in the pictures the model gets
panel.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary]
panel.contentView = Ring()

var follow: Timer?
func place() { // below and to the right, so it is never under the point that is clicked
    let at = NSEvent.mouseLocation
    panel.setFrameOrigin(NSPoint(x: at.x + 11, y: at.y - size - 9))
}
func show() {
    place()
    panel.orderFrontRegardless()
    follow = follow ?? Timer.scheduledTimer(withTimeInterval: 1.0 / 60, repeats: true) { _ in place() }
}
func hide() {
    follow?.invalidate()
    follow = nil
    panel.orderOut(nil)
}
Thread.detachNewThread {
    while let line = readLine() { DispatchQueue.main.async { line == "show" ? show() : hide() } }
    exit(0) // the program that started us is gone
}
app.run()
