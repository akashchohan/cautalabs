// The room camera and the rare settings are Cauta's own page, already signed in, so they are as new as on the Mac.
import SwiftUI
import WebKit

enum Corner: String, Identifiable {
    case camera, settings
    var id: String { rawValue }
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
            if !ready { // the pages have their own X once they are there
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
              document.head.append(style);
              const tell = words => webkit.messageHandlers.phone.postMessage(words);
              const place = "\(corner.rawValue)", area = document.getElementById(place);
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
