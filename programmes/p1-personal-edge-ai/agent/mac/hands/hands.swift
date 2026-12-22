// Cauta's eyes and cursor on this Mac: what is on the screen, and real clicks, drags and keys.
// It is a small app of its own, so macOS gives the two permissions (Accessibility, Screen Recording) to this
// app only, not to every Python program. mac/screen.py starts it, talks to it in lines of JSON and decides
// what is allowed. Pictures are taken only when asked. Build it with mac/hands/build.sh.

import AppKit
import ApplicationServices
import Carbon.HIToolbox
import ScreenCaptureKit

struct Problem: Error { let text: String }
typealias Facts = [String: Any]

// macOS asks "which app wants this?". Without this step the answer would be the program that started us.
func becomeOwnApp() {
    guard getenv("CAUTA_HANDS") == nil, let path = Bundle.main.executablePath,
          let found = dlsym(UnsafeMutableRawPointer(bitPattern: -2), "responsibility_spawnattrs_setdisclaim") else { return }
    typealias Disclaim = @convention(c) (UnsafeMutablePointer<posix_spawnattr_t?>, Int32) -> Int32
    var how: posix_spawnattr_t?
    posix_spawnattr_init(&how)
    posix_spawnattr_setflags(&how, Int16(POSIX_SPAWN_SETEXEC))
    _ = unsafeBitCast(found, to: Disclaim.self)(&how, 1)
    setenv("CAUTA_HANDS", "1", 1)
    var words: [UnsafeMutablePointer<CChar>?] = [strdup(path), nil], id: pid_t = 0
    posix_spawn(&id, path, nil, &how, &words, environ) // replaces this program; it returns only if that failed
}

// ---- Reading the screen ----

func value(_ e: AXUIElement, _ name: String) -> CFTypeRef? {
    var found: CFTypeRef?
    return AXUIElementCopyAttributeValue(e, name as CFString, &found) == .success ? found : nil
}
func words(_ e: AXUIElement, _ name: String) -> String { (value(e, name) as? String) ?? "" }
func element(_ e: AXUIElement, _ name: String) -> AXUIElement? {
    guard let found = value(e, name), CFGetTypeID(found) == AXUIElementGetTypeID() else { return nil }
    return (found as! AXUIElement)
}
func several(_ e: AXUIElement, _ name: String) -> [AXUIElement] { (value(e, name) as? [AXUIElement]) ?? [] }
func frame(_ position: CFTypeRef?, _ size: CFTypeRef?) -> CGRect? {
    var at = CGPoint.zero, big = CGSize.zero
    guard let position, let size, CFGetTypeID(position) == AXValueGetTypeID(), CFGetTypeID(size) == AXValueGetTypeID(),
          AXValueGetValue(position as! AXValue, .cgPoint, &at), AXValueGetValue(size as! AXValue, .cgSize, &big) else { return nil }
    return CGRect(origin: at, size: big)
}
func frame(_ e: AXUIElement) -> CGRect? { frame(value(e, kAXPositionAttribute), value(e, kAXSizeAttribute)) }

let KINDS = [
    "AXButton": "button", "AXLink": "link", "AXTextField": "box", "AXTextArea": "box", "AXComboBox": "box", "AXSearchField": "box",
    "AXCheckBox": "checkbox", "AXRadioButton": "choice", "AXTab": "tab", "AXPopUpButton": "menu", "AXMenuButton": "menu",
    "AXMenuItem": "menu item", "AXMenuBarItem": "menu", "AXSlider": "slider", "AXDisclosureTriangle": "arrow", "AXRow": "row",
    "AXCell": "cell", "AXImage": "picture", "AXIncrementor": "stepper", "AXSwitch": "switch",
]
let WANTED = [kAXRoleAttribute, kAXTitleAttribute, kAXDescriptionAttribute, kAXValueAttribute, kAXPositionAttribute, kAXSizeAttribute,
              kAXEnabledAttribute, kAXSubroleAttribute, "AXPlaceholderValue", kAXSelectedAttribute, kAXChildrenAttribute]
var numbered: [AXUIElement] = [] // what the numbers in the last answer mean

func short(_ text: String, _ most: Int = 110) -> String {
    let one = text.split(whereSeparator: \.isWhitespace).joined(separator: " ")
    return one.count > most ? one.prefix(most) + "…" : one
}

final class Walk {
    var things: [Facts] = [], texts: [String] = [], address = "", letters = 0
    let until = Date().addingTimeInterval(1.6)
    var isFull: Bool { things.count >= 140 || Date() > until }

    /// Goes through everything inside `e` that can be seen within `area`. Returns the words found in it.
    @discardableResult
    func go(_ e: AXUIElement, _ area: CGRect, depth: Int = 0, inside: Bool = false) -> String {
        if isFull || depth > 60 { return "" }
        var list: CFArray?
        AXUIElementCopyMultipleAttributeValues(e, WANTED as CFArray, AXCopyMultipleAttributeOptions(), &list)
        guard let facts = list as? [AnyObject], facts.count == WANTED.count else { return "" }
        func text(_ i: Int) -> String { (facts[i] as? String) ?? "" }
        let role = text(0), place = frame(facts[4], facts[5])
        if let place, place.width > 1, place.height > 1, !place.intersects(area) { return "" } // scrolled away
        if role == "AXWebArea", address.isEmpty, let page = value(e, "AXURL") as? URL { address = page.absoluteString }
        let secret = text(7) == "AXSecureTextField"
        let kind = KINDS[role], small = place.map { $0.width < 4 || $0.height < 4 } ?? true
        var label = [text(1), text(2), text(8)].first { !$0.isEmpty } ?? ""
        let spot = kind != nil && !small ? things.count : nil
        if spot != nil { things.append([:]); numbered.append(e) } // keep its place before its children
        var said = ""
        if role == "AXStaticText" {
            said = text(3).isEmpty ? label : text(3)
            if !inside, letters < 6000, !said.isEmpty { texts.append(short(said, 400)); letters += said.count }
        }
        for child in (facts[10] as? [AXUIElement]) ?? [] {
            let more = go(child, area, depth: depth + 1, inside: inside || spot != nil && role != "AXRow" && role != "AXCell")
            if said.count < 200, !more.isEmpty { said += (said.isEmpty ? "" : " ") + more }
        }
        guard let spot, let kind, let place else { return said }
        if label.isEmpty { label = said }
        var now = secret ? "" : (facts[3] as? String) ?? (facts[3] as? NSNumber)?.stringValue ?? ""
        if now == label { now = "" }
        things[spot] = ["kind": secret ? "password box" : kind, "label": short(label), "value": short(now, 80),
                        "off": (facts[6] as? Bool) == false, "chosen": (facts[9] as? Bool) == true,
                        "at": [Int(place.midX), Int(place.midY)]]
        return said.isEmpty ? label : said
    }
}

func windows() -> [Facts] {
    let list = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID) as? [Facts] ?? []
    return list.compactMap { window in
        guard window[kCGWindowLayer as String] as? Int == 0, let box = window[kCGWindowBounds as String] as? NSDictionary,
              let place = CGRect(dictionaryRepresentation: box), place.width > 80, place.height > 60 else { return nil }
        return ["app": window[kCGWindowOwnerName as String] ?? "", "pid": window[kCGWindowOwnerPID as String] ?? 0,
                "title": short(window[kCGWindowName as String] as? String ?? "", 90), "id": window[kCGWindowNumber as String] ?? 0,
                "box": [Int(place.minX), Int(place.minY), Int(place.width), Int(place.height)]]
    }
}

func isLocked() -> Bool { (CGSessionCopyCurrentDictionary() as? Facts)?["CGSSessionScreenIsLocked"] as? Bool == true }

func app(_ name: String?) throws -> NSRunningApplication {
    if let name, !name.isEmpty {
        let all = NSWorkspace.shared.runningApplications.filter { $0.activationPolicy != .prohibited }
        if let number = Int32(name), let found = all.first(where: { $0.processIdentifier == number }) { return found }
        guard let found = all.first(where: { $0.localizedName?.lowercased() == name.lowercased() })
            ?? all.first(where: { $0.localizedName?.lowercased().contains(name.lowercased()) == true }) else { throw Problem(text: "\(name) is not open") }
        return found
    }
    guard let front = NSWorkspace.shared.frontmostApplication else { throw Problem(text: "No app is in front") }
    return front
}

func isChromium(_ owner: NSRunningApplication) -> Bool {
    ["chrome", "chromium", "edgemac", "brave", "thebrowser", "vivaldi", "opera"].contains { owner.bundleIdentifier?.lowercased().contains($0) == true }
}

/// The window in front of this app, and the app itself in the words of macOS.
func frontWindow(_ owner: NSRunningApplication) -> (AXUIElement, AXUIElement?) {
    let whole = AXUIElementCreateApplication(owner.processIdentifier)
    AXUIElementSetMessagingTimeout(whole, 1.5)
    // Browsers and apps built like them describe their pages only when asked to.
    AXUIElementSetAttributeValue(whole, "AXManualAccessibility" as CFString, kCFBooleanTrue)
    if isChromium(owner) { AXUIElementSetAttributeValue(whole, "AXEnhancedUserInterface" as CFString, kCFBooleanTrue) }
    return (whole, element(whole, kAXFocusedWindowAttribute) ?? element(whole, kAXMainWindowAttribute) ?? several(whole, kAXWindowsAttribute).first)
}

func see(_ job: Facts) throws -> Facts {
    let owner = try app(job["app"] as? String), (whole, window) = frontWindow(owner)
    var walk = Walk()
    if isChromium(owner), let window { // it needs a moment to describe its page the first time
        for _ in 0..<6 where walk.address.isEmpty { usleep(150_000); walk = Walk(); walk.go(window, frame(window) ?? .infinite) }
        walk = Walk()
    }
    numbered = []
    for menu in several(whole, kAXChildrenAttribute) where words(menu, kAXRoleAttribute) == "AXMenu" { walk.go(menu, .infinite) }
    if let bar = element(whole, kAXMenuBarAttribute) { // the names of the menus, and what is in the open one
        for item in several(bar, kAXChildrenAttribute).dropFirst() {
            if (value(item, kAXSelectedAttribute) as? Bool) == true { walk.go(item, .infinite) }
            else if let place = frame(item), place.width > 4 {
                numbered.append(item)
                walk.things.append(["kind": "menu", "label": words(item, kAXTitleAttribute), "value": "", "at": [Int(place.midX), Int(place.midY)]])
            }
        }
    }
    if let window { walk.go(window, frame(window) ?? .infinite) }
    else { for part in several(whole, kAXChildrenAttribute) where words(part, kAXRoleAttribute) == "AXScrollArea" { walk.go(part, .infinite) } } // the desktop
    let cursor = CGEvent(source: nil)?.location ?? .zero
    return ["app": owner.localizedName ?? "", "bundle": owner.bundleIdentifier ?? "", "pid": Int(owner.processIdentifier),
            "title": window.map { words($0, kAXTitleAttribute) } ?? "", "address": walk.address, "things": walk.things, "text": walk.texts,
            "full": walk.isFull, "windows": windows(), "cursor": [Int(cursor.x), Int(cursor.y)]]
}

/// What is at this point, to decide whether it may be touched.
func what(_ point: CGPoint) -> Facts {
    var hit: AXUIElement?, owner: pid_t = 0
    AXUIElementCopyElementAtPosition(AXUIElementCreateSystemWide(), Float(point.x), Float(point.y), &hit)
    guard let hit else { return ["app": "", "bundle": "", "pid": 0, "label": "", "kind": ""] }
    AXUIElementGetPid(hit, &owner)
    var label = "", near = "", address = "", title = "", kind = "", secret = false, now: AXUIElement? = hit
    for step in 0..<40 {
        guard let e = now else { break }
        let role = words(e, kAXRoleAttribute)
        if step < 6, kind.isEmpty, let known = KINDS[role] {
            kind = known
            let walk = Walk()
            label = [words(e, kAXTitleAttribute), words(e, kAXDescriptionAttribute)].first { !$0.isEmpty } ?? walk.go(e, .infinite)
        }
        if words(e, kAXSubroleAttribute) == "AXSecureTextField" { secret = true }
        if ["AXSheet", "AXDialog"].contains(role) || ["AXDialog", "AXSystemDialog"].contains(words(e, kAXSubroleAttribute)) {
            let walk = Walk() // “OK” means little without the question above it
            walk.go(e, .infinite)
            near = short(walk.texts.joined(separator: " "), 240)
        }
        if role == "AXWebArea", address.isEmpty, let page = value(e, "AXURL") as? URL { address = page.absoluteString }
        if role == "AXWindow" { title = words(e, kAXTitleAttribute) }
        now = element(e, kAXParentAttribute)
    }
    let program = NSRunningApplication(processIdentifier: owner)
    return ["app": program?.localizedName ?? "", "bundle": program?.bundleIdentifier ?? "", "pid": Int(owner), "kind": kind,
            "label": short(label), "near": near, "address": address, "title": title, "secret": secret]
}

/// The box that would get the keys now.
func focused() -> Facts {
    let owner = NSWorkspace.shared.frontmostApplication
    var facts: Facts = ["app": owner?.localizedName ?? "", "bundle": owner?.bundleIdentifier ?? "", "pid": Int(owner?.processIdentifier ?? 0),
                        "title": owner.flatMap { frontWindow($0).1 }.map { words($0, kAXTitleAttribute) } ?? "", "address": "", "kind": "", "label": "",
                        "secret": IsSecureEventInputEnabled()]
    guard let owner, var e = element(AXUIElementCreateApplication(owner.processIdentifier), kAXFocusedUIElementAttribute) else { return facts }
    facts["kind"] = KINDS[words(e, kAXRoleAttribute)] ?? ""
    facts["label"] = short([words(e, kAXTitleAttribute), words(e, kAXDescriptionAttribute), words(e, "AXPlaceholderValue")].first { !$0.isEmpty } ?? "")
    if words(e, kAXSubroleAttribute) == "AXSecureTextField" { facts["secret"] = true }
    for _ in 0..<40 {
        if words(e, kAXRoleAttribute) == "AXWebArea", let page = value(e, "AXURL") as? URL { facts["address"] = page.absoluteString; break }
        guard let up = element(e, kAXParentAttribute) else { break }
        e = up
    }
    return facts
}

// ---- A picture, only when asked ----

func picture(_ job: Facts) throws -> Facts {
    let hidden = Set((job["hide"] as? [String]) ?? []), done = DispatchSemaphore(value: 0)
    var content: SCShareableContent?, image: CGImage?, area = CGRect.zero, trouble = "macOS gave no picture"
    SCShareableContent.getExcludingDesktopWindows(true, onScreenWindowsOnly: true) { content = $0; if let e = $1 { trouble = e.localizedDescription }; done.signal() }
    _ = done.wait(timeout: .now() + 5)
    guard let content else { throw Problem(text: trouble) }
    var filter: SCContentFilter
    if job["whole"] as? Bool == true {
        let cursor = CGEvent(source: nil)?.location ?? .zero
        guard let display = content.displays.first(where: { $0.frame.contains(cursor) }) ?? content.displays.first else { throw Problem(text: "No screen is on") }
        filter = SCContentFilter(display: display, excludingApplications: content.applications.filter { hidden.contains($0.bundleIdentifier) }, exceptingWindows: [])
        area = display.frame
    } else {
        let owner = try app(job["app"] as? String), here = content.windows.filter { $0.owningApplication?.processID == owner.processIdentifier && $0.windowLayer == 0 && $0.frame.height > 60 }
        let front = frontWindow(owner).1.flatMap { frame($0) }
        guard let window = here.first(where: { $0.frame == front }) ?? here.max(by: { $0.frame.width * $0.frame.height < $1.frame.width * $1.frame.height }) else { throw Problem(text: "\(owner.localizedName ?? "That app") has no window to look at") }
        filter = SCContentFilter(desktopIndependentWindow: window)
        area = window.frame
    }
    let shrink = min(1, 1400 / max(area.width, area.height)), how = SCStreamConfiguration()
    how.width = Int(area.width * shrink); how.height = Int(area.height * shrink); how.showsCursor = true; how.ignoreShadowsSingleWindow = true
    SCScreenshotManager.captureImage(contentFilter: filter, configuration: how) { image = $0; if let e = $1 { trouble = e.localizedDescription }; done.signal() }
    _ = done.wait(timeout: .now() + 5)
    guard let image, let data = NSBitmapImageRep(cgImage: image).representation(using: .jpeg, properties: [.compressionFactor: 0.65]) else { throw Problem(text: trouble) }
    return ["picture": data.base64EncodedString(), "from": [area.minX, area.minY], "shrink": shrink, "size": [how.width, how.height]]
}

// ---- The cursor and the keys ----

let hand = CGEventSource(stateID: .hidSystemState)
func send(_ kind: CGEventType, _ at: CGPoint, _ button: CGMouseButton = .left, count: Int = 1) {
    let event = CGEvent(mouseEventSource: hand, mouseType: kind, mouseCursorPosition: at, mouseButton: button)
    event?.setIntegerValueField(.mouseEventClickState, value: Int64(count))
    event?.post(tap: .cghidEventTap)
}

/// Glides, so you can follow it with your eyes. If you move the mouse yourself, it stops at once.
func glide(to goal: CGPoint, seconds: Double, as kind: CGEventType = .mouseMoved) throws {
    let start = CGEvent(source: nil)?.location ?? goal, steps = max(1, Int(seconds * 90))
    var last = start
    for step in 1...steps {
        if let now = CGEvent(source: nil)?.location, hypot(now.x - last.x, now.y - last.y) > 40 {
            if kind == .leftMouseDragged { send(.leftMouseUp, now) }
            throw Problem(text: "The user moved the mouse, so it stopped. Ask before going on")
        }
        let t = Double(step) / Double(steps), soft = t * t * (3 - 2 * t)
        last = CGPoint(x: start.x + (goal.x - start.x) * soft, y: start.y + (goal.y - start.y) * soft)
        send(kind, last)
        usleep(11_000)
    }
}

let KEYS: [String: Int] = [
    "return": kVK_Return, "enter": kVK_Return, "tab": kVK_Tab, "space": kVK_Space, "escape": kVK_Escape, "esc": kVK_Escape, "delete": kVK_Delete,
    "backspace": kVK_Delete, "forward delete": kVK_ForwardDelete, "left": kVK_LeftArrow, "right": kVK_RightArrow, "up": kVK_UpArrow, "down": kVK_DownArrow,
    "home": kVK_Home, "end": kVK_End, "page up": kVK_PageUp, "page down": kVK_PageDown, "f1": kVK_F1, "f2": kVK_F2, "f3": kVK_F3, "f4": kVK_F4, "f5": kVK_F5,
    "a": 0, "s": 1, "d": 2, "f": 3, "h": 4, "g": 5, "z": 6, "x": 7, "c": 8, "v": 9, "b": 11, "q": 12, "w": 13, "e": 14, "r": 15, "y": 16, "t": 17,
    "1": 18, "2": 19, "3": 20, "4": 21, "6": 22, "5": 23, "=": 24, "9": 25, "7": 26, "-": 27, "8": 28, "0": 29, "]": 30, "o": 31, "u": 32, "[": 33,
    "i": 34, "p": 35, "l": 37, "j": 38, "'": 39, "k": 40, ";": 41, "\\": 42, ",": 43, "/": 44, "n": 45, "m": 46, ".": 47, "`": 50,
]
let HELD: [String: CGEventFlags] = ["cmd": .maskCommand, "command": .maskCommand, "shift": .maskShift, "alt": .maskAlternate, "option": .maskAlternate,
                                    "ctrl": .maskControl, "control": .maskControl]

func press(_ combination: String) throws { // "cmd+w"
    var parts = combination.lowercased().split(separator: "+").map { $0.trimmingCharacters(in: .whitespaces) }
    guard let name = parts.popLast(), let code = KEYS[name] else { throw Problem(text: "Unknown key: \(combination)") }
    var flags: CGEventFlags = []
    for part in parts { guard let flag = HELD[part] else { throw Problem(text: "Unknown key: \(part)") }; flags.insert(flag) }
    for down in [true, false] {
        let event = CGEvent(keyboardEventSource: hand, virtualKey: CGKeyCode(code), keyDown: down)
        event?.flags = flags
        event?.post(tap: .cghidEventTap)
        usleep(12_000)
    }
}

func type(_ text: String) throws {
    for (i, line) in text.components(separatedBy: "\n").enumerated() {
        if i > 0 { try press("return") }
        var rest = Array(line.utf16)
        while !rest.isEmpty {
            var size = min(16, rest.count)
            if size < rest.count, UTF16.isLeadSurrogate(rest[size - 1]) { size -= 1 } // never cut an emoji in two
            let piece = Array(rest.prefix(size))
            rest.removeFirst(size)
            for down in [true, false] {
                let event = CGEvent(keyboardEventSource: hand, virtualKey: 0, keyDown: down)
                event?.flags = []
                event?.keyboardSetUnicodeString(stringLength: piece.count, unicodeString: piece)
                event?.post(tap: .cghidEventTap)
            }
            usleep(9_000)
        }
    }
}

func point(_ job: Facts, _ x: String = "x", _ y: String = "y") throws -> CGPoint {
    if x == "x", let number = job["number"] as? Int {
        guard numbered.indices.contains(number), let place = frame(numbered[number]), place.width > 0 else { throw Problem(text: "The screen has changed. Look again and use the new numbers") }
        return CGPoint(x: place.midX, y: place.midY)
    }
    guard let across = job[x] as? Double, let down = job[y] as? Double else { throw Problem(text: "Say where: a number, or x and y") }
    let at = CGPoint(x: across, y: down)
    var count: UInt32 = 0
    CGGetDisplaysWithPoint(at, 0, nil, &count)
    if count == 0 { throw Problem(text: "That is outside the screen") }
    return at
}

func act(_ job: Facts) throws -> Facts {
    let action = job["do"] as? String ?? ""
    if action == "may" {
        return ["accessibility": AXIsProcessTrusted(), "screen": CGPreflightScreenCaptureAccess(), "locked": isLocked()]
    }
    if action == "ask" { // macOS shows its own questions; only the owner can answer them
        let ask = [kAXTrustedCheckOptionPrompt.takeUnretainedValue() as String: true] as CFDictionary
        return ["accessibility": AXIsProcessTrustedWithOptions(ask), "screen": CGRequestScreenCaptureAccess()]
    }
    if isLocked() { throw Problem(text: "The Mac's screen is locked. The user has to unlock it") }
    if action == "picture" {
        guard CGPreflightScreenCaptureAccess() else { throw Problem(text: "NO SCREEN PERMISSION") }
        return try picture(job)
    }
    guard AXIsProcessTrusted() else { throw Problem(text: "NO ACCESSIBILITY PERMISSION") }
    switch action {
    case "see": return try see(job)
    case "what": let at = try point(job); return what(at).merging(["x": at.x, "y": at.y]) { $1 }
    case "focused": return focused()
    case "front":
        let owner = try app(job["app"] as? String), (whole, first) = frontWindow(owner), wish = (job["window"] as? String ?? "").lowercased()
        let window = wish.isEmpty ? first : several(whole, kAXWindowsAttribute).first { words($0, kAXTitleAttribute).lowercased().contains(wish) } ?? first
        owner.unhide()
        owner.activate()
        AXUIElementSetAttributeValue(whole, kAXFrontmostAttribute as CFString, kCFBooleanTrue)
        if let window {
            AXUIElementSetAttributeValue(window, kAXMinimizedAttribute as CFString, kCFBooleanFalse)
            AXUIElementPerformAction(window, kAXRaiseAction as CFString)
        }
    case "move": try glide(to: try point(job), seconds: 0.25)
    case "click":
        let at = try point(job), right = job["button"] as? String == "right", times = max(1, min(3, job["times"] as? Int ?? 1))
        try glide(to: at, seconds: 0.2)
        for count in 1...times {
            send(right ? .rightMouseDown : .leftMouseDown, at, right ? .right : .left, count: count)
            usleep(35_000)
            send(right ? .rightMouseUp : .leftMouseUp, at, right ? .right : .left, count: count)
            usleep(45_000)
        }
    case "drag":
        let from = try point(job), to = try point(job, "to_x", "to_y")
        try glide(to: from, seconds: 0.2)
        send(.leftMouseDown, from); usleep(140_000)
        try glide(to: to, seconds: 0.55, as: .leftMouseDragged)
        usleep(140_000); send(.leftMouseUp, to)
    case "scroll":
        if job["x"] != nil || job["number"] != nil { try glide(to: try point(job), seconds: 0.15) }
        let far = job["far"] as? Double ?? 500, across = job["across"] as? Bool == true
        for _ in 0..<12 {
            CGEvent(scrollWheelEvent2Source: hand, units: .pixel, wheelCount: 2, wheel1: across ? 0 : Int32(-far / 12), wheel2: across ? Int32(-far / 12) : 0, wheel3: 0)?.post(tap: .cghidEventTap)
            usleep(14_000)
        }
    case "type":
        if focused()["secret"] as? Bool == true { throw Problem(text: "That is a password box. The user types it themself") }
        try type(job["words"] as? String ?? "")
    case "key": for one in (job["keys"] as? String ?? "").components(separatedBy: ", ") { try press(one) }
    default: throw Problem(text: "Unknown action")
    }
    return ["done": true]
}

func serve() {
    while let line = readLine() {
        guard let job = (try? JSONSerialization.jsonObject(with: Data(line.utf8))) as? Facts else { continue }
        var answer: Facts
        do { answer = try act(job) } catch let problem as Problem { answer = ["error": problem.text] } catch { answer = ["error": error.localizedDescription] }
        answer["id"] = job["id"]
        if let data = try? JSONSerialization.data(withJSONObject: answer) {
            FileHandle.standardOutput.write(data + Data("\n".utf8))
        }
    }
    exit(0) // the program that started us is gone
}

becomeOwnApp()
signal(SIGPIPE, SIG_DFL)
let me = NSApplication.shared
me.setActivationPolicy(.accessory) // no icon in the Dock
Thread { serve() }.start() // the main thread stays free, so macOS can say which app is in front
me.run()
