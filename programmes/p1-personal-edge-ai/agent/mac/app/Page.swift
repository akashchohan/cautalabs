// Cauta's page in a window of its own, so it is no tab among your tabs and needs no click before it may listen.
import AVFoundation
import AppKit
import SwiftUI
import WebKit

@MainActor
final class PageWindow: NSObject, NSWindowDelegate, WKNavigationDelegate, WKUIDelegate, WKScriptMessageHandler {
    static let shared = PageWindow()
    let window: NSWindow
    private let web: WKWebView
    private var cover: NSView?
    private var strip: NSView?
    private var pressed: NSEvent? // your last click in the window, to drag it from an empty place in the page
    private var loaded = false
    private var before: NSRect? // the size before it became the small window
    private var cameByName = false // it appeared because you said its name

    override init() {
        let setup = WKWebViewConfiguration()
        setup.mediaTypesRequiringUserActionForPlayback = [] // it may speak without a click
        if #available(macOS 14, *) { setup.preferences.inactiveSchedulingPolicy = .none } // it listens for its name while hidden
        setup.preferences.isElementFullscreenEnabled = true
        let first = "document.documentElement.classList.add('in-app')"
        setup.userContentController.addUserScript(WKUserScript(source: first, injectionTime: .atDocumentStart, forMainFrameOnly: true))
        web = WKWebView(frame: .zero, configuration: setup)
        web.setValue(false, forKey: "drawsBackground") // the glass behind it shows through
        web.allowsBackForwardNavigationGestures = false
        window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1180, height: 780),
                          styleMask: [.titled, .closable, .miniaturizable, .resizable, .fullSizeContentView], backing: .buffered, defer: true)
        super.init()
        window.title = "Cauta"
        window.titleVisibility = .hidden
        window.titlebarAppearsTransparent = true
        window.isReleasedWhenClosed = false
        window.minSize = NSSize(width: 340, height: 480)
        window.delegate = self
        window.isOpaque = false
        window.backgroundColor = .clear
        let glass = NSVisualEffectView()
        glass.material = .underWindowBackground
        glass.blendingMode = .behindWindow
        glass.state = .active
        window.contentView = glass
        fill(glass, with: web)
        strip = DragStrip.add(to: glass)
        NSEvent.addLocalMonitorForEvents(matching: .leftMouseDown) { [weak self] event in
            self?.pressed = event.window === self?.window ? event : nil
            return event
        }
        window.center()
        window.setFrameAutosaveName("Cauta")
        web.navigationDelegate = self
        web.uiDelegate = self
        setup.userContentController.add(self, name: "cauta")
        showCover()
    }

    private func fill(_ outer: NSView, with inner: NSView) {
        inner.frame = outer.bounds
        inner.autoresizingMask = [.width, .height]
        outer.addSubview(inner)
    }

    private func showCover() {
        guard cover == nil, let glass = window.contentView else { return }
        let view = NSHostingView(rootView: ConnectingView().font(.cauta(13.5)))
        fill(glass, with: view)
        if let strip { glass.addSubview(strip) } // stays above it
        cover = view
    }

    /// Load the page as soon as the Pi answers, also after the line was gone.
    func follow(reached: Bool) {
        if reached && !loaded { loaded = true; web.load(URLRequest(url: page)) }
    }

    func show() {
        if cameByName { // you open it yourself now, so it stays
            cameByName = false
            grow(animate: true)
        }
        NSApp.setActivationPolicy(.regular)
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }

    /// The same key the page itself knows: talk, or stop talking.
    func talk() {
        show()
        run("dispatchEvent(new KeyboardEvent('keydown', { key: 'j', metaKey: true }))")
    }

    /// The page starts to wait for its name as soon as the microphone is allowed.
    func microphone(allowed: Bool) {
        run("window.microphoneAllowed = \(allowed); if (\(allowed) && typeof waitForName === 'function') waitForName()")
    }

    func run(_ script: String) { web.evaluateJavaScript(script) { _, _ in } }
    func reload() { loaded = false; showCover(); follow(reached: Cauta.shared.reached) }

    func floatOnTop() {
        if before == nil { shrink(animate: true) } else { grow(animate: true) }
    }

    private func shrink(animate: Bool) {
        guard before == nil else { return }
        before = window.frame
        window.setFrameAutosaveName("") // only the big size is remembered
        window.level = .floating
        window.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary] // also over an app that fills the screen
        let screen = (window.isVisible ? window.screen : NSScreen.main)?.visibleFrame ?? window.frame
        window.setFrame(NSRect(x: screen.maxX - 380, y: screen.maxY - 600, width: 360, height: 580), display: true, animate: animate)
    }

    private func grow(animate: Bool) {
        guard let old = before else { return }
        before = nil
        window.level = .normal
        window.collectionBehavior = []
        window.setFrame(old, display: true, animate: animate)
        window.setFrameAutosaveName("Cauta")
    }

    /// You said its name while the window was closed: a small one appears, and leaves the keyboard with the app you are in.
    private func appear() {
        guard !window.isVisible else { return }
        cameByName = true
        shrink(animate: false)
        window.alphaValue = 0
        window.orderFrontRegardless()
        NSAnimationContext.runAnimationGroup { $0.duration = 0.25; window.animator().alphaValue = 1 }
    }

    private func leave() {
        guard cameByName else { return }
        cameByName = false
        window.orderOut(nil)
        grow(animate: false)
    }

    // ---- What the web view asks ----

    func windowWillClose(_ notification: Notification) {
        if cameByName {
            cameByName = false
            run("endTalk()")
        }
        grow(animate: false)
        if !Setup.isOpen { NSApp.setActivationPolicy(.accessory) } // only the menu bar item stays
    }

    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
        guard message.frameInfo.isMainFrame, message.frameInfo.securityOrigin.host == "localhost" else { return }
        switch message.body as? String {
        case "pin": floatOnTop()
        case "drag": if let pressed, NSEvent.pressedMouseButtons & 1 == 1 { window.performDrag(with: pressed) }
        case "woke": appear()
        case "slept": leave()
        case "wake": run("wakeSound()") // a call from the app counts as your click
        default: break
        }
    }

    func webView(_ web: WKWebView, didFinish navigation: WKNavigation!) {
        microphone(allowed: Cauta.shared.ready["microphone"] == .yes)
        guard let old = cover else { return }
        cover = nil
        NSAnimationContext.runAnimationGroup({ $0.duration = 0.35; old.animator().alphaValue = 0 }, completionHandler: { old.removeFromSuperview() })
    }

    func webView(_ web: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        loaded = false
        showCover()
        DispatchQueue.main.asyncAfter(deadline: .now() + 2) { [weak self] in self?.follow(reached: Cauta.shared.reached) } // a line that broke only for a moment is not noticed elsewhere
    }
    func webViewWebContentProcessDidTerminate(_ web: WKWebView) { reload() }

    /// Only Cauta itself lives in this window. Other pages open in your browser.
    func webView(_ web: WKWebView, decidePolicyFor action: WKNavigationAction, decisionHandler: @escaping @MainActor (WKNavigationActionPolicy) -> Void) {
        guard let goal = action.request.url, let scheme = goal.scheme else { return decisionHandler(.cancel) }
        let own = goal.host == page.host && goal.port == page.port || scheme == "about" || scheme == "blob"
        if !own && action.navigationType == .linkActivated && ["http", "https", "mailto"].contains(scheme) { NSWorkspace.shared.open(goal) }
        decisionHandler(own ? .allow : .cancel)
    }

    func webView(_ web: WKWebView, createWebViewWith setup: WKWebViewConfiguration, for action: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? {
        if let goal = action.request.url, ["http", "https"].contains(goal.scheme ?? "") { NSWorkspace.shared.open(goal) }
        return nil
    }

    func webView(_ web: WKWebView, requestMediaCapturePermissionFor origin: WKSecurityOrigin, initiatedByFrame frame: WKFrameInfo,
                 type: WKMediaCaptureType, decisionHandler: @escaping @MainActor (WKPermissionDecision) -> Void) {
        decisionHandler(origin.host == "localhost" && type == .microphone ? .grant : .deny) // macOS still asks you once
    }

    private func ask(_ words: String, buttons: [String]) -> Bool {
        let alert = NSAlert()
        alert.messageText = words
        buttons.forEach { alert.addButton(withTitle: $0) }
        return alert.runModal() == .alertFirstButtonReturn
    }
    func webView(_ web: WKWebView, runJavaScriptAlertPanelWithMessage words: String, initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping @MainActor () -> Void) {
        _ = ask(words, buttons: ["OK"])
        completionHandler()
    }
    func webView(_ web: WKWebView, runJavaScriptConfirmPanelWithMessage words: String, initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping @MainActor (Bool) -> Void) {
        completionHandler(ask(words, buttons: ["Yes", "No"]))
    }
}
