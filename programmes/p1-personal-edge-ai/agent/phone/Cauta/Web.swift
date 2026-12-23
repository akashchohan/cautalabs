// Memory, room camera, light and settings are Cauta's own page, already signed in, so they are always as new as on the Mac.
import SwiftUI
import WebKit

enum Corner: String, Identifiable, CaseIterable {
    case memory, camera, light, settings
    var id: String { rawValue }
    var name: String { self == .camera ? "Room camera" : rawValue.capitalized }
    var icon: String {
        switch self {
        case .memory: "book.closed"
        case .camera: "web.camera"
        case .light: "lightbulb"
        case .settings: "slider.horizontal.3"
        }
    }
}

struct WebCorner: View {
    let corner: Corner
    @Environment(Cauta.self) private var cauta
    @Environment(\.dismiss) private var dismiss
    @State private var ready = false

    var body: some View {
        ZStack {
            Aurora(mood: .off)
            Page(pi: cauta.pi, corner: corner, ready: { ready = true }, close: { dismiss() }).ignoresSafeArea().opacity(ready ? 1 : 0)
            if !ready { Ring(mood: .home, loud: 0).frame(width: 120, height: 120).transition(.opacity) }
            if !ready || corner == .light { // the other pages have their own X once they are there
                Button { dismiss() } label: { Image(systemName: "xmark").font(.headline).frame(width: 46, height: 46).glass(Circle()) }
                    .buttonStyle(Soft()).accessibilityLabel("Close").padding(14).frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topTrailing)
            }
        }
            .animation(.silk, value: ready)
            .onDisappear { Task { try? await cauta.refresh() } }
    }
}

private struct Page: UIViewRepresentable {
    let pi: Pi
    let corner: Corner
    let ready: () -> Void, close: () -> Void

    func makeCoordinator() -> Guide { Guide(self) }

    func makeUIView(context: Context) -> WKWebView {
        let setup = WKWebViewConfiguration()
        setup.allowsInlineMediaPlayback = true
        let web = WKWebView(frame: .zero, configuration: setup)
        web.isOpaque = false
        web.backgroundColor = .clear
        web.scrollView.contentInsetAdjustmentBehavior = .never
        web.navigationDelegate = context.coordinator
        setup.userContentController.add(context.coordinator, name: "phone")
        Task {
            for cookie in pi.cookies { await setup.websiteDataStore.httpCookieStore.setCookie(cookie) }
            web.load(URLRequest(url: pi.base))
        }
        return web
    }
    func updateUIView(_ web: WKWebView, context: Context) {}
    static func dismantleUIView(_ web: WKWebView, coordinator: Guide) {
        web.configuration.userContentController.removeAllScriptMessageHandlers()
        web.load(URLRequest(url: URL(string: "about:blank")!)) // switches the room camera off
    }

    final class Guide: NSObject, WKNavigationDelegate, WKScriptMessageHandler {
        let pi: Pi, corner: Corner, ready: () -> Void, close: () -> Void
        init(_ page: Page) { pi = page.pi; corner = page.corner; ready = page.ready; close = page.close }

        /// Shows only the one window you asked for, in the phone's own light or dark look, and leaves when it closes.
        func webView(_ web: WKWebView, didFinish navigation: WKNavigation!) {
            guard web.url?.host() == pi.base.host() else { return }
            web.evaluateJavaScript("""
            (() => {
              const root = document.documentElement, look = () => { if (root.dataset.theme !== "auto") root.dataset.theme = "auto"; };
              new MutationObserver(look).observe(root, { attributes: true, attributeFilter: ["data-theme"] }); look();
              const style = document.createElement("style");
              style.textContent = `:not(pre, code, pre *) { font-family: ui-rounded, system-ui !important; font-feature-settings: "ss07" !important } html, body { background: transparent !important } body > :not(dialog, [popover], script) { visibility: hidden !important } ::backdrop { background: none !important; backdrop-filter: none !important }`;
              style.textContent += `#light-menu { box-sizing: border-box; inset: 0 !important; width: 100vw; max-width: 30rem; height: 100%; max-height: none; margin: auto; border: 0; border-radius: 0; box-shadow: none; background: none; backdrop-filter: none; padding: 11.5rem 1.7rem 3rem; animation: none; translate: none; }
                #light-menu .switch { font-size: 1.9rem; margin-bottom: 2.4rem !important; } #light-menu label { font-size: 1.1rem; } #light-menu input[type="range"] { margin: 1.1rem 0 2.6rem; }
                #light-colours { grid-template-columns: repeat(4, 1fr); gap: 1.3rem; } #light-note { font-size: 1rem; text-align: center; margin-top: 2rem; }`;
              document.head.append(style);
              const tell = words => webkit.messageHandlers.phone.postMessage(words);
              const place = "\(corner.rawValue)", area = document.getElementById(place === "light" ? "light-menu" : place);
              area.addEventListener("close", () => tell("close"));
              area.addEventListener("toggle", event => event.newState === "closed" && tell("close"));
              setTimeout(() => { document.getElementById(`open-${place}`).click(); tell("ready"); }, 100);
            })()
            """)
        }
        func webView(_ web: WKWebView, didFail navigation: WKNavigation!, withError error: Error) { close() }
        func webView(_ web: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) { close() }
        func userContentController(_ all: WKUserContentController, didReceive message: WKScriptMessage) {
            if message.body as? String == "ready" { ready() } else { close() }
        }
        /// Other websites open in Safari, never here.
        func webView(_ web: WKWebView, decidePolicyFor action: WKNavigationAction) async -> WKNavigationActionPolicy {
            guard let url = action.request.url, url.host() != pi.base.host(), url.scheme?.hasPrefix("http") == true else { return .allow }
            await UIApplication.shared.open(url)
            return .cancel
        }
    }
}
