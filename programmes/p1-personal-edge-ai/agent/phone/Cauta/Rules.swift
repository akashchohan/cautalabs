// When a sentence is meant for Cauta, and how an answer is cut into pieces to speak. The same rules as core/web/app.js.
import Foundation

enum Rules {
    static func fits(_ pattern: String, _ text: String) -> Bool { text.range(of: pattern, options: [.regularExpression, .caseInsensitive]) != nil }
    static func plain(_ text: String) -> [String] {
        text.lowercased().replacingOccurrences(of: "’", with: "'").replacingOccurrences(of: "[^a-z' ]", with: " ", options: .regularExpression).split(separator: " ").map(String.init)
    }

    static let named = #"\bcauta\b"#
    static let wakes = #"^(\w+ ){0,2}cauta\b|\bcauta( please)?$"#
    static let calls = #"[.,!?] (hey |hi |ok |okay )?cauta\b[.,!?]"#
    static let justName = #"^(hey |hi |ok |okay |hello )?cauta$"#
    static let halt = #"^(hey |ok(ay)? )?(cauta[, ]*)?(please )?(stop|wait|pause|shut up|be quiet|quiet|enough|hold on|never ?mind|cancel)( it| that| talking| please| now)*$"#
    static let bye = #"^((ok|okay|alright|right|yeah|no|cool|thanks|thank you|cauta|and|so|well) )*(stop listening|good ?bye|bye( bye)*|good ?night|see you( later| soon| tomorrow)?|talk to you later|that's (all|it)|that is all|go to sleep|close yourself|you can (go|sleep|close)( now)?)( (for now|now|then|cauta|buddy|bro|man|thanks|thank you|bye))*$"#
    static let noted = #"^((ok|okay|alright|right|cool|nice|hmm|hm|mm|mhm|ah|oh|yeah|good|fine|great)( |$))+$"#
    static let asks = #"^(so |and |ok(ay)? |hey |um |uh |well |right |please )*(what|who|when|where|why|how|which|can you|could you|would you|will you|is it|is there|are there|does|did|tell|show|play|open|find|search|look|set|turn|remind|read|explain|convert|translate|write|make|add|start|send|check|give|take|zoom|follow|track|calculate|i need you to|i want you to|let's)\b"#
    static let starting = #"^((no|wait|stop|actually|sorry|um|uh|uhm|hm+|well|ok|okay|hey|cauta|hold on|but|so|and|i mean|listen|let me|one second|hang on)\b ?)+$"#
    static let yes = #"^(yes|yeah|yep|yes please|do it|go ahead|sure|okay|ok)( cauta| please| do it| go ahead)*$"#
    static let no = #"^(no|nope|don't|no don't|stop|cancel|never ?mind)( cauta| thanks| thank you| please| don't)*$"#

    private static let tones = #"\s*\[(clear throat|sigh|shush|cough|groan|sniff|gasp|chuckle|laugh|breath|pause|happy|cheerful|amused|curious|gentle|serious|excited|surprised|sad|whispering|sarcastic|angry|scared|dramatic|sneeze|swallow|yawn)\]"#
    /// Without the tones, which are for the voice and not for reading. The last one may still be half written.
    static func readable(_ text: String) -> String {
        text.replacingOccurrences(of: tones, with: "", options: [.regularExpression, .caseInsensitive])
            .replacingOccurrences(of: #"\s*\[[a-z ]{0,12}$"#, with: "", options: [.regularExpression, .caseInsensitive])
            .trimmingCharacters(in: .whitespacesAndNewlines)
    }

    /// An answer in parts: its words, the web pages it used, and what you could ask next.
    static func split(_ whole: String) -> (words: String, sources: [(name: String, url: URL)], next: [String]) {
        guard let at = whole.range(of: #"\n*```next[\s\S]*"#, options: .regularExpression) else { let parts = splitSources(whole); return (parts.words, parts.sources, []) }
        let next = whole[at].components(separatedBy: "```").dropFirst().first?.components(separatedBy: "\n").dropFirst() ?? []
        let parts = splitSources(String(whole[..<at.lowerBound]))
        return (parts.words, parts.sources, next.map { $0.replacingOccurrences(of: #"^\s*([-*•]|\d+[.)])\s*"#, with: "", options: .regularExpression).trimmingCharacters(in: .whitespaces) }.filter { !$0.isEmpty }.prefix(4).map { $0 })
    }
    private static func splitSources(_ text: String) -> (words: String, sources: [(name: String, url: URL)]) {
        guard let at = text.range(of: #"\n+\**Sources:?\**:?\s*(?=\n|\[)"#, options: .regularExpression) else { return (text, []) }
        let list = String(text[at.upperBound...])
        var found: [(name: String, url: URL)] = []
        for match in list.matches(of: /\[([^\]\n]+)\]\((https?:\/\/[^\s)]+)\)/) {
            if let url = URL(string: "\(match.output.2)") { found.append((name: "\(match.output.1)", url: url)) }
        }
        if found.isEmpty { return (text, []) }
        let words: Substring = text[text.startIndex..<at.lowerBound]
        return (words: words.description, sources: found)
    }
}

/// Cuts an answer while it is still being written: the first sentence at once, then longer pieces, which sound more natural.
struct Cutter {
    private var said = 0
    private var tone = ""

    mutating func next(in whole: String, last: Bool) -> [String] {
        let text = Array(whole.replacingOccurrences(of: #"```[\s\S]*?(```|$)|(?m)^\s*-{3,}\s*$[\s\S]*"#, with: "", options: .regularExpression)) // drawings and what is below --- are shown, not spoken
        if tone.isEmpty, let found = whole.firstMatch(of: /^\s*(\[(?:happy|gentle|serious|surprised)\])/) { tone = String(found.1) }
        var pieces: [String] = []
        while said < text.count {
            var ends: [Int] = []
            for i in said..<text.count {
                if text[i] == "\n" { ends.append(i + 1); continue }
                guard i + 1 < text.count, text[i + 1].isWhitespace else { continue }
                var back = i
                while back > said, "\"')]".contains(text[back]) { back -= 1 }
                if ".!?".contains(text[back]) { ends.append(i + 1) }
            }
            if last { ends.append(text.count) }
            ends = ends.filter { String(text[said..<$0]).trimmingCharacters(in: .whitespacesAndNewlines).count > 1 }
            guard let first = ends.first else { break }
            var end = said == 0 ? first : ends.last { $0 - said <= 300 } ?? first
            if said > 0, !last, end - said < 120 { break } // wait for a little more
            if end - said > 580 { end = text[said..<(said + 580)].lastIndex(of: " ").map { $0 + 1 } ?? said + 580 }
            let piece = String(text[said..<end]).trimmingCharacters(in: .whitespacesAndNewlines)
            said = end
            pieces.append(tone.isEmpty || piece.hasPrefix("[") ? piece : "\(tone) \(piece)")
        }
        return pieces
    }
}
