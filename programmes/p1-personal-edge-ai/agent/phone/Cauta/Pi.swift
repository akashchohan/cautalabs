// The line to Cauta on your Raspberry Pi. Everything goes through Tailscale, which encrypts it.
import Foundation

struct Problem: LocalizedError {
    let words: String
    var errorDescription: String? { words }
}

final class Pi: @unchecked Sendable {
    /// Your Pi's number from Local.xcconfig, because a phone may not find its name although Tailscale is on.
    static let usual: String = {
        let own = Bundle.main.object(forInfoDictionaryKey: "CautaPi") as? String ?? ""
        return own.isEmpty ? "http://rasp5:8420" : "http://\(own)"
    }()
    private(set) var base: URL
    /// Tells the Pi which device this is, so phone and Mac never answer together.
    let page: String
    private let web: URLSession

    init() {
        let kept = UserDefaults.standard
        let last = kept.string(forKey: "address").flatMap { $0 == "http://rasp5:8420" ? nil : $0 } // the name was only ever a guess
        base = URL(string: last ?? Pi.usual) ?? URL(string: Pi.usual)!
        page = kept.string(forKey: "page") ?? "phone-\(UUID().uuidString.prefix(8))"
        kept.set(page, forKey: "page")
        let how = URLSessionConfiguration.default
        how.timeoutIntervalForRequest = 120
        how.requestCachePolicy = .reloadIgnoringLocalCacheData
        how.httpCookieStorage = .shared
        web = URLSession(configuration: how)
    }

    var cookies: [HTTPCookie] { HTTPCookieStorage.shared.cookies(for: base) ?? [] }
    var isSignedIn: Bool { cookies.contains { $0.name == "cauta_token" } }

    private static func url(_ address: String) throws -> URL {
        var words = address.trimmingCharacters(in: .whitespaces)
        if !words.contains("://") { words = "http://\(words)" }
        guard var parts = URLComponents(string: words), parts.host?.isEmpty == false else { throw Problem(words: "That address doesn't look right.") }
        if parts.port == nil && parts.scheme == "http" { parts.port = 8420 }
        parts.path = ""
        guard let url = parts.url else { throw Problem(words: "That address doesn't look right.") }
        return url
    }

    /// Is a Cauta there? Needs no password. Nothing when it answers, otherwise what is wrong, in plain words.
    func trouble(at address: String) async -> String? {
        do {
            let ask = URLRequest(url: try Pi.url(address).appending(path: "login"), timeoutInterval: 6)
            return (try await web.data(for: ask).1 as? HTTPURLResponse)?.statusCode == 200 ? nil : "Something else answers there, not Cauta."
        } catch let problem as Problem { return problem.words } catch {
            switch (error as? URLError)?.code {
            case .cannotFindHost, .dnsLookupFailed: return "Your phone can't find that name. Use your Pi's number."
            case .appTransportSecurityRequiresSecureConnection: return "iOS allows only your Pi's Tailscale number or its ts.net name here."
            case .notConnectedToInternet: return "Your phone has no network."
            default: return "Your Pi doesn't answer. Is Tailscale switched on?"
            }
        }
    }

    /// The password goes to your Pi once and is not kept on this phone. The Pi answers with a key that lasts 30 days.
    func signIn(address: String, password: String) async throws {
        let url = try Pi.url(address)
        base = url
        UserDefaults.standard.set(url.absoluteString, forKey: "address")
        var allowed = CharacterSet.alphanumerics
        allowed.insert(charactersIn: "-._~")
        var ask = URLRequest(url: url.appending(path: "login"), timeoutInterval: 12)
        ask.httpMethod = "POST"
        ask.setValue("application/x-www-form-urlencoded", forHTTPHeaderField: "Content-Type")
        ask.httpBody = Data("password=\(password.addingPercentEncoding(withAllowedCharacters: allowed) ?? "")".utf8)
        let status: Int
        do { status = (try await web.data(for: ask).1 as? HTTPURLResponse)?.statusCode ?? 0 }
        catch { throw Problem(words: "Your Pi doesn't answer. Is Tailscale switched on?") }
        if status == 429 { throw Problem(words: "Too many tries. Wait a minute, then try again.") }
        guard isSignedIn, status < 400 else { throw Problem(words: "That password isn't right.") }
    }

    func signOut() { cookies.forEach(HTTPCookieStorage.shared.deleteCookie) }

    private func request(_ path: String, _ method: String, _ query: [String: String] = [:]) -> URLRequest {
        var ask = URLRequest(url: base.appending(path: path).appending(queryItems: query.map { URLQueryItem(name: $0.key, value: $0.value) }))
        ask.httpMethod = method
        ask.setValue("\(base.scheme!)://\(base.host()!)\(base.port.map { ":\($0)" } ?? "")", forHTTPHeaderField: "Origin")
        return ask
    }

    func pass(_ words: String, to device: String) async throws {
        var ask = request("send/\(device)", "POST")
        ask.setValue("application/json", forHTTPHeaderField: "Content-Type")
        ask.httpBody = try JSONSerialization.data(withJSONObject: ["words": words])
        let (data, answer) = try await web.data(for: ask)
        if (answer as? HTTPURLResponse)?.statusCode == 409 { throw Problem(words: String(decoding: data, as: UTF8.self)) } // why it could not arrive, in plain words
        try Pi.check(answer)
    }

    private static func check(_ answer: URLResponse) throws {
        let status = (answer as? HTTPURLResponse)?.statusCode ?? 0
        if status == 401 { throw Problem(words: "Please sign in again.") }
        if status >= 400 { throw Problem(words: "Cauta answered with error \(status).") }
    }

    @discardableResult
    func ask(_ path: String, _ method: String = "GET", _ query: [String: String] = [:]) async throws -> Any {
        let (data, answer) = try await web.data(for: request(path, method, query))
        try Pi.check(answer)
        return (try? JSONSerialization.jsonObject(with: data)) ?? [:]
    }

    /// A file or picture as it is. The path is already written for an address.
    func data(_ path: String) async throws -> Data {
        guard let url = URL(string: path, relativeTo: base) else { throw Problem(words: "That address doesn't look right.") }
        let (data, answer) = try await web.data(for: URLRequest(url: url, timeoutInterval: 30))
        try Pi.check(answer)
        return data
    }

    /// Like tell, but with the answer, and what goes wrong in the Pi's own words.
    @discardableResult
    func send(_ path: String, _ method: String, _ wish: [String: Any]) async throws -> Any {
        var ask = request(path, method)
        ask.setValue("application/json", forHTTPHeaderField: "Content-Type")
        ask.httpBody = try JSONSerialization.data(withJSONObject: wish)
        let (data, answer) = try await web.data(for: ask)
        if [409, 503].contains((answer as? HTTPURLResponse)?.statusCode), let words = String(data: data, encoding: .utf8), !words.isEmpty { throw Problem(words: words) }
        try Pi.check(answer)
        return (try? JSONSerialization.jsonObject(with: data)) ?? [:]
    }

    func tell(_ path: String, _ method: String, _ wish: [String: Any]) async throws {
        var ask = request(path, method)
        ask.setValue("application/json", forHTTPHeaderField: "Content-Type")
        ask.httpBody = try JSONSerialization.data(withJSONObject: wish)
        try Pi.check(try await web.data(for: ask).1)
    }

    /// The answer arrives as lines: words as they are written, then the finished record.
    func send(_ wish: [String: Any]) async throws -> URLSession.AsyncBytes {
        var ask = request("commands", "POST")
        ask.setValue("application/json", forHTTPHeaderField: "Content-Type")
        ask.httpBody = try JSONSerialization.data(withJSONObject: wish)
        let (bytes, answer) = try await web.bytes(for: ask)
        try Pi.check(answer)
        return bytes
    }

    /// The faces in a picture, told apart at home. With a name: remember this one.
    func faces(_ picture: Data, name: String? = nil) async throws -> Any {
        var ask = request(name == nil ? "faces/who" : "faces", "POST")
        ask.setValue("application/json", forHTTPHeaderField: "Content-Type")
        ask.httpBody = try JSONSerialization.data(withJSONObject: ["picture": picture.base64EncodedString(), "name": name ?? ""])
        let (data, answer) = try await web.data(for: ask)
        if (answer as? HTTPURLResponse)?.statusCode == 400 { throw Problem(words: String(decoding: data, as: UTF8.self)) }
        try Pi.check(answer)
        return (try? JSONSerialization.jsonObject(with: data)) ?? []
    }

    /// What the phone did for Cauta.
    func answer(_ number: Int, _ result: [String: Any]) async {
        var ask = request("phone/\(number)", "POST")
        ask.setValue("application/json", forHTTPHeaderField: "Content-Type")
        ask.httpBody = try? JSONSerialization.data(withJSONObject: result)
        _ = try? await web.data(for: ask)
    }

    func news() async throws -> URLSession.AsyncBytes {
        let (bytes, answer) = try await web.bytes(for: request("news", "GET", ["page": page]))
        try Pi.check(answer)
        return bytes
    }

    /// A sentence as sound, in pieces, while the rest is still being made on your Mac.
    func speech(_ words: String, voice: String, speaker: String) -> Speech {
        var ask = request("voice", "POST", ["voice": voice, "speaker": speaker])
        ask.httpBody = Data(words.utf8)
        return Speech(words: words, ask: ask, web: web)
    }

    func listen(onlyName: Bool) -> URLSessionWebSocketTask { socket(request("listen", "GET", ["phone": "1", "page": page, "waits": onlyName ? "1" : "0"])) }
    /// What the pendant shows, hears and says, passed on.
    func pendant() -> URLSessionWebSocketTask { socket(request("pendant", "GET")) }
    /// Where a long talk goes.
    func talk() -> URLSessionWebSocketTask { socket(request("talk", "GET")) }

    func words(of file: String) async throws -> String {
        let (data, answer) = try await web.data(for: request("memory/file", "GET", ["name": file]))
        try Pi.check(answer)
        return String(decoding: data, as: UTF8.self)
    }

    func keep(_ words: String, in file: String) async throws {
        var ask = request("memory/file", "PUT", ["name": file])
        ask.setValue("text/plain; charset=utf-8", forHTTPHeaderField: "Content-Type")
        ask.httpBody = Data(words.utf8)
        try Pi.check(try await web.data(for: ask).1)
    }

    private func socket(_ wish: URLRequest) -> URLSessionWebSocketTask {
        var ask = wish
        var parts = URLComponents(url: ask.url!, resolvingAgainstBaseURL: false)!
        parts.scheme = parts.scheme == "https" ? "wss" : "ws"
        ask.url = parts.url
        return web.webSocketTask(with: ask)
    }
}

/// One sentence of Cauta's voice. It is asked for at once and played when its turn comes.
final class Speech: @unchecked Sendable {
    let words: String
    let pieces: AsyncThrowingStream<(rate: Double, sound: Data), Error>
    private let task: Task<Void, Never>

    init(words: String, ask: URLRequest, web: URLSession) {
        self.words = words
        let (stream, line) = AsyncThrowingStream<(rate: Double, sound: Data), Error>.makeStream()
        pieces = stream
        task = Task.detached {
            do {
                let (bytes, answer) = try await web.bytes(for: ask)
                guard let answer = answer as? HTTPURLResponse, answer.statusCode == 200, let rate = Double(answer.value(forHTTPHeaderField: "X-Rate") ?? "") else {
                    throw Problem(words: "The voice is asleep")
                }
                var piece = Data()
                for try await byte in bytes {
                    piece.append(byte)
                    if piece.count >= Int(rate / 10) * 2 { line.yield((rate, piece)); piece = Data() }
                }
                if piece.count > 1 { line.yield((rate, piece)) }
                line.finish()
            } catch { line.finish(throwing: error) }
        }
    }
    func cancel() { task.cancel() }
    deinit { task.cancel() } // interrupted: the Mac need not make the rest
}
