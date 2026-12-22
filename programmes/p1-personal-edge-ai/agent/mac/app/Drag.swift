// The page fills the whole window and takes every click, so without this there is nowhere to grab the window.
import AppKit

/// The empty strip along the top edge: drag it to move the window, click it twice to make the window larger.
final class DragStrip: NSView {
    static let height: CGFloat = 40 // the page keeps 2.6rem free here (style.css, .in-app)

    override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true } // also while you are in another app
    override var mouseDownCanMoveWindow: Bool { false } // it does so itself, or two clicks would be lost

    override func mouseDown(with event: NSEvent) {
        guard event.clickCount == 2 else { window?.performDrag(with: event); return }
        switch UserDefaults.standard.string(forKey: "AppleActionOnDoubleClick") { // as you set it for all windows
        case "Minimize": window?.performMiniaturize(nil)
        case "None": break
        default: window?.performZoom(nil)
        }
    }

    static func add(to outer: NSView) -> DragStrip {
        let strip = DragStrip(frame: NSRect(x: 0, y: outer.bounds.height - height, width: outer.bounds.width, height: height))
        strip.autoresizingMask = [.width, .minYMargin]
        outer.addSubview(strip)
        return strip
    }
}
