// Memory, camera, light and settings are Cauta's own page, already signed in, so they are always as new as on the Mac.
import SwiftUI
import WebKit

enum Corner: String, Identifiable, CaseIterable {
    case chats, memory, camera, light, settings
    var id: String { rawValue }
    var name: String { self == .camera ? "Room camera" : rawValue.capitalized }
    var icon: String {
        switch self {
        case .chats: "bubble.left.and.bubble.right"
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

    var body: some View {
        Page(pi: cauta.pi, corner: corner)
            .ignoresSafeArea()
            .overlay(alignment: .topTrailing) {
                Button { dismiss() } label: { Image(systemName: "xmark").font(.headline).frame(width: 46, height: 46).glass(Circle()) }
                    .buttonStyle(Soft()).padding(.trailing, 14).padding(.top, 6)
                    .accessibilityLabel("Close")
            }
            .onDisappear { Task { try? await cauta.refresh() } }
    }
}

private struct Page: UIViewRepresentable {
    let pi: Pi
    let corner: Corner

    func makeCoordinator() -> Guide { Guide(pi: pi, corner: corner) }

    func makeUIView(context: Context) -> WKWebView {
        let setup = WKWebViewConfiguration()
        setup.allowsInlineMediaPlayback = true
        let web = WKWebView(frame: .zero, configuration: setup)
        web.isOpaque = false
        web.backgroundColor = .clear
        web.scrollView.contentInsetAdjustmentBehavior = .never
        web.navigationDelegate = context.coordinator
        Task {
            for cookie in pi.cookies { await setup.websiteDataStore.httpCookieStore.setCookie(cookie) }
            web.load(URLRequest(url: pi.base))
        }
        return web
    }
    func updateUIView(_ web: WKWebView, context: Context) {}

    final class Guide: NSObject, WKNavigationDelegate {
        let pi: Pi, corner: Corner
        init(pi: Pi, corner: Corner) { self.pi = pi; self.corner = corner }
        func webView(_ web: WKWebView, didFinish navigation: WKNavigation!) {
            web.evaluateJavaScript("setTimeout(() => document.getElementById('open-\(corner.rawValue)')?.click(), 150)")
        }
        /// Other websites open in Safari, never here.
        func webView(_ web: WKWebView, decidePolicyFor action: WKNavigationAction) async -> WKNavigationActionPolicy {
            guard let url = action.request.url, url.host() != pi.base.host(), url.scheme?.hasPrefix("http") == true else { return .allow }
            await UIApplication.shared.open(url)
            return .cancel
        }
    }
}
