// Cauta for the Mac: a menu bar item, a window with Cauta's page, and a setup window.
import AppKit
import Carbon.HIToolbox
import Combine
import SwiftUI

@MainActor
enum Setup {
    private static var window: NSWindow?
    static var isOpen: Bool { window?.isVisible == true }
    static func show() {
        if window == nil {
            let new = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 700, height: 780), styleMask: [.titled, .closable, .miniaturizable, .resizable, .fullSizeContentView], backing: .buffered, defer: false)
            new.title = "Set up Cauta"
            new.titleVisibility = .hidden
            new.titlebarAppearsTransparent = true
            new.isMovableByWindowBackground = true
            new.isReleasedWhenClosed = false
            let glass = NSVisualEffectView()
            glass.material = .underWindowBackground
            glass.blendingMode = .behindWindow
            glass.state = .active
            let view = NSHostingView(rootView: SetupView())
            view.frame = glass.bounds
            view.autoresizingMask = [.width, .height]
            glass.addSubview(view)
            new.isOpaque = false
            new.backgroundColor = .clear
            new.contentView = glass
            new.center()
            window = new
        }
        NSApp.setActivationPolicy(.regular)
        window?.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }
}

@MainActor
final class Delegate: NSObject, NSApplicationDelegate {
    private var item: NSStatusItem!
    private let panel = NSPopover()
    private var watching: Set<AnyCancellable> = []

    func applicationDidFinishLaunching(_ notification: Notification) {
        NSApp.mainMenu = menu()
        item = NSStatusBar.system.statusItem(withLength: NSStatusItem.squareLength)
        item.button?.image = ringImage()
        item.button?.setAccessibilityLabel("Cauta")
        item.button?.target = self
        item.button?.action = #selector(togglePanel)
        panel.behavior = .transient
        panel.contentViewController = NSHostingController(rootView: MenuPanel { [weak self] in self?.panel.performClose(nil) })
        let cauta = Cauta.shared
        cauta.$on.sink { [weak self] on in self?.item.button?.alphaValue = on ? 1 : 0.45 }.store(in: &watching)
        cauta.$reached.removeDuplicates().receive(on: RunLoop.main).sink { PageWindow.shared.follow(reached: $0) }.store(in: &watching)
        cauta.$ready.map { $0["microphone"] == .yes }.removeDuplicates().receive(on: RunLoop.main).sink { PageWindow.shared.microphone(allowed: $0) }.store(in: &watching)
        cauta.begin()
        listenForKey()
        // The first time everything is explained; later it opens quietly at login.
        if !UserDefaults.standard.bool(forKey: "seen") {
            UserDefaults.standard.set(true, forKey: "seen")
            Setup.show()
        } else if NSAppleEventManager.shared().currentAppleEvent?.paramDescriptor(forKeyword: keyAEPropData)?.enumCodeValue != keyAELaunchedAsLogInItem {
            PageWindow.shared.show()
        } else {
            NSApp.setActivationPolicy(.accessory)
        }
    }

    func applicationShouldHandleReopen(_ app: NSApplication, hasVisibleWindows: Bool) -> Bool { PageWindow.shared.show(); return true }
    func applicationWillTerminate(_ notification: Notification) { Cauta.shared.stopAll() }

    @objc private func togglePanel() {
        guard let button = item.button else { return }
        if panel.isShown { return panel.performClose(nil) }
        Task { await Cauta.shared.look() }
        panel.show(relativeTo: button.bounds, of: button, preferredEdge: .minY)
        panel.contentViewController?.view.window?.makeKey()
    }
    @objc private func open() { PageWindow.shared.show() }
    @objc private func setup() { Setup.show() }
    @objc private func talk() { PageWindow.shared.talk() }
    @objc private func reload() { PageWindow.shared.reload() }
    @objc private func pin() { PageWindow.shared.floatOnTop() }
    @objc private func inBrowser() { NSWorkspace.shared.open(page) }

    /// Control+Option+Space talks to Cauta from any app. This kind of key needs no permission.
    private func listenForKey() {
        var kind = EventTypeSpec(eventClass: OSType(kEventClassKeyboard), eventKind: UInt32(kEventHotKeyPressed)), key: EventHotKeyRef?
        InstallEventHandler(GetApplicationEventTarget(), { _, _, _ in
            Task { @MainActor in PageWindow.shared.talk() }
            return noErr
        }, 1, &kind, nil, nil)
        RegisterEventHotKey(UInt32(kVK_Space), UInt32(controlKey | optionKey), EventHotKeyID(signature: 0x43415554, id: 1), GetApplicationEventTarget(), 0, &key)
    }

    /// Cauta's ring in one colour, which macOS turns black or white to fit the menu bar.
    private func ringImage() -> NSImage {
        let image = NSImage(size: NSSize(width: 18, height: 18), flipped: false) { _ in
            NSColor.black.setStroke()
            for i in 0..<3 {
                let line = NSBezierPath()
                for step in 0...90 {
                    let a = Double(step) / 90 * 2 * .pi, far = 6.4 * (1 + 0.13 * sin(3 * a + Double(i) * 2 * .pi / 3))
                    let spot = NSPoint(x: 9 + far * cos(a), y: 9 + far * sin(a))
                    step == 0 ? line.move(to: spot) : line.line(to: spot)
                }
                line.close()
                line.lineWidth = 1
                line.stroke()
            }
            return true
        }
        image.isTemplate = true
        return image
    }

    private func menu() -> NSMenu {
        let bar = NSMenu()
        func add(_ title: String, _ items: [NSMenuItem]) {
            let menu = NSMenu(title: title), top = NSMenuItem()
            items.forEach { menu.addItem($0) }
            top.submenu = menu
            bar.addItem(top)
        }
        func own(_ title: String, _ action: Selector, _ key: String = "") -> NSMenuItem {
            let item = NSMenuItem(title: title, action: action, keyEquivalent: key)
            item.target = self
            return item
        }
        add("Cauta", [NSMenuItem(title: "About Cauta", action: #selector(NSApplication.orderFrontStandardAboutPanel(_:)), keyEquivalent: ""), own("Setup and Permissions…", #selector(setup), ","), .separator(),
                      NSMenuItem(title: "Hide Cauta", action: #selector(NSApplication.hide(_:)), keyEquivalent: "h"), NSMenuItem(title: "Quit Cauta", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")])
        add("Edit", [NSMenuItem(title: "Undo", action: Selector(("undo:")), keyEquivalent: "z"), NSMenuItem(title: "Redo", action: Selector(("redo:")), keyEquivalent: "Z"), .separator(),
                     NSMenuItem(title: "Cut", action: #selector(NSText.cut(_:)), keyEquivalent: "x"), NSMenuItem(title: "Copy", action: #selector(NSText.copy(_:)), keyEquivalent: "c"),
                     NSMenuItem(title: "Paste", action: #selector(NSText.paste(_:)), keyEquivalent: "v"), NSMenuItem(title: "Select All", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a")])
        add("Window", [own("Open Cauta", #selector(open), "o"), own("Small Window on Top", #selector(pin), "t"), own("Load Again", #selector(reload), "r"), own("Open in Browser", #selector(inBrowser)), .separator(),
                       NSMenuItem(title: "Close", action: #selector(NSWindow.performClose(_:)), keyEquivalent: "w"), NSMenuItem(title: "Minimise", action: #selector(NSWindow.performMiniaturize(_:)), keyEquivalent: "m")])
        return bar
    }
}

@main
struct Start {
    @MainActor static func main() {
        let app = NSApplication.shared, delegate = Delegate()
        app.delegate = delegate
        withExtendedLifetime(delegate) { app.run() }
    }
}
