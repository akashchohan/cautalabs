// Live: the iPhone's camera. The phone itself reads words, codes and things at once, for free. A model gets one small
// picture, and only when you ask, or, with "Watch along", when the view has really changed.
import AVFoundation
import SwiftUI
import Vision

@MainActor @Observable
final class Eyes {
    static let shared = Eyes()
    private(set) var open = false
    private(set) var allowed = true
    var words = "" // text it can read
    var thing = "" // what it is, in the phone's own opinion
    var code: URL?
    var people: [String] = [] // friends it recognised
    var stranger = false // one face, near, that it does not know
    var note = ""
    var watches = false { didSet { watchedSince = .now; lastSent = .now } }
    @ObservationIgnored let lens = Lens()
    @ObservationIgnored private var looking: Task<Void, Never>?
    @ObservationIgnored private var watchedSince = Date.now
    @ObservationIgnored private var lastSent = Date.now
    @ObservationIgnored private var sentLook: [Float] = []
    @ObservationIgnored private var lastLook: [Float] = []
    @ObservationIgnored private var foundAt = Date.distantPast
    @ObservationIgnored private var askedWho = Date.distantPast
    @ObservationIgnored private var facesBefore = 0
    @ObservationIgnored private var greeted: [String: Date] = [:]

    private func mayLook() async -> Bool {
        #if targetEnvironment(simulator)
        return true
        #else
        return await AVCaptureDevice.requestAccess(for: .video)
        #endif
    }

    func start() async {
        allowed = await mayLook()
        guard allowed, !open else { return }
        open = true
        await lens.start()
        looking = Task { [weak self] in
            while !Task.isCancelled {
                try? await Task.sleep(for: .seconds(1))
                await self?.look()
            }
        }
    }

    func stop() {
        open = false
        watches = false
        looking?.cancel()
        lens.stop()
        words = ""; thing = ""; code = nil; people = []; stranger = false; note = ""
    }

    /// The phone finds a face by itself; only then one picture goes to your Pi, which knows your friends. Never to a cloud.
    private func recognise(_ faces: Int) async {
        guard faces > 0 else { people = []; stranger = false; facesBefore = 0; return }
        guard faces != facesBefore || Date.now.timeIntervalSince(askedWho) > (people.isEmpty ? 3 : 12), let picture = picture() else { return }
        facesBefore = faces
        askedWho = .now
        guard let found = try? await Cauta.shared.pi.faces(picture) as? [[String: Any]] else { return }
        people = found.compactMap { $0["name"] as? String }.filter { !$0.isEmpty }
        stranger = people.isEmpty && found.count == 1 && (found[0]["w"] as? Double ?? 0) > 0.15
        for name in people where Date.now.timeIntervalSince(greeted[name] ?? .distantPast) > 3 * 3600 {
            greeted[name] = .now
            Cauta.shared.greet(name)
        }
    }

    func remember(_ name: String) async {
        guard let picture = picture() else { return }
        do {
            _ = try await Cauta.shared.pi.faces(picture, name: name)
            note = "Nice to meet you, \(name)"
            greeted[name] = .now
            askedWho = .distantPast
        } catch { note = error.localizedDescription }
        try? await Task.sleep(for: .seconds(4))
        note = ""
    }

    /// One small picture for a model: about 600 tokens.
    func picture() -> Data? { open ? lens.picture(longest: 768) : nil }

    /// The part of the picture around your finger, so the question is about that thing. `view` is the size of the picture on the screen.
    func picture(at point: CGPoint, in view: CGSize) -> Data? { open ? lens.picture(longest: 768, around: point, in: view) : nil }

    /// A single picture for Cauta when the camera is not open on the screen.
    func glance() async -> Data? {
        if open { return picture() }
        guard await mayLook() else { return nil }
        await lens.start()
        try? await Task.sleep(for: .milliseconds(900)) // the light settles
        let found = lens.picture(longest: 1024)
        lens.stop()
        return found
    }

    private func look() async {
        guard open, let seen = await lens.read() else { return }
        // The camera sees something a little different every second. What you can tap stays long enough to read and tap it.
        let nothing = seen.words.isEmpty && seen.thing.isEmpty && seen.code == nil, showsNothing = words.isEmpty && thing.isEmpty && code == nil
        if showsNothing || Date.now.timeIntervalSince(foundAt) > (nothing ? 6 : 4) {
            words = seen.words; thing = seen.thing; code = seen.code
            foundAt = .now
        }
        await recognise(seen.faces)
        guard watches else { return }
        if Date.now.timeIntervalSince(watchedSince) > 300 { watches = false; return } // five minutes, so it is never forgotten
        let moves = Eyes.distance(seen.look, lastLook)
        lastLook = seen.look
        let cauta = Cauta.shared
        guard moves < 0.05, Eyes.distance(seen.look, sentLook) > 0.13, Date.now.timeIntervalSince(lastSent) > 6, !cauta.busy, cauta.playing == 0 else { return }
        sentLook = seen.look
        lastSent = .now
        cauta.ask("What's new in the picture? One short sentence.")
    }

    private static func distance(_ a: [Float], _ b: [Float]) -> Float {
        guard a.count == b.count, !a.isEmpty else { return 1 }
        return zip(a, b).reduce(0) { $0 + abs($1.0 - $1.1) } / Float(a.count)
    }
}

/// The camera itself, away from the main thread.
final class Lens: NSObject, AVCaptureVideoDataOutputSampleBufferDelegate, @unchecked Sendable {
    let session = AVCaptureSession()
    private let queue = DispatchQueue(label: "lens")
    private let reading = DispatchQueue(label: "reading") // its own, so slow reading never holds up a picture
    private let lock = NSLock()
    private var newest: CVPixelBuffer?
    private let paint = CIContext()
    private var ready = false
    private(set) var back = true

    func start() async {
        await withCheckedContinuation { done in
            queue.async { [self] in
                #if targetEnvironment(simulator)
                lock.withLock { newest = Pretend.camera() }
                #else
                if !ready { build() }
                if !session.isRunning { session.startRunning() }
                #endif
                done.resume()
            }
        }
    }
    func stop() { queue.async { [self] in session.stopRunning(); lock.withLock { newest = nil } } }
    func turn() { queue.async { [self] in back.toggle(); build() } }

    private func build() {
        session.beginConfiguration()
        defer { session.commitConfiguration() }
        session.automaticallyConfiguresApplicationAudioSession = false // the talk keeps its own sound
        session.sessionPreset = .hd1280x720
        session.inputs.forEach(session.removeInput)
        guard let camera = AVCaptureDevice.default(.builtInWideAngleCamera, for: .video, position: back ? .back : .front), let input = try? AVCaptureDeviceInput(device: camera), session.canAddInput(input) else { return }
        session.addInput(input)
        if (try? camera.lockForConfiguration()) != nil { // 15 pictures a second are plenty, and spare the battery
            camera.activeVideoMinFrameDuration = CMTime(value: 1, timescale: 15)
            camera.unlockForConfiguration()
        }
        if session.outputs.isEmpty {
            let output = AVCaptureVideoDataOutput()
            output.alwaysDiscardsLateVideoFrames = true
            output.setSampleBufferDelegate(self, queue: queue)
            if session.canAddOutput(output) { session.addOutput(output) }
        }
        if let line = session.outputs.first?.connection(with: .video) {
            if line.isVideoRotationAngleSupported(90) { line.videoRotationAngle = 90 }
        }
        ready = true
    }

    func captureOutput(_ output: AVCaptureOutput, didOutput sample: CMSampleBuffer, from connection: AVCaptureConnection) {
        if let picture = sample.imageBuffer { lock.withLock { newest = picture } }
    }

    func picture(longest: CGFloat, around point: CGPoint? = nil, in view: CGSize = .zero) -> Data? {
        guard let newest = lock.withLock({ newest }) else { return nil }
        var image = CIImage(cvPixelBuffer: newest)
        if let point, view.width > 0, view.height > 0 { // the screen shows the middle of the picture, as large as fits
            let all = image.extent, zoom = max(view.width / all.width, view.height / all.height), side = 0.55 * view.width / zoom
            let x = all.midX + (point.x - view.width / 2) / zoom * (back ? 1 : -1), y = all.midY - (point.y - view.height / 2) / zoom // the front camera is shown as a mirror
            let part = CGRect(x: min(max(x - side / 2, all.minX), all.maxX - side), y: min(max(y - side / 2, all.minY), all.maxY - side), width: side, height: side)
            image = image.cropped(to: part).transformed(by: .init(translationX: -part.minX, y: -part.minY))
        }
        let scale = min(1, longest / max(image.extent.width, image.extent.height))
        return paint.jpegRepresentation(of: image.transformed(by: .init(scaleX: scale, y: scale)), colorSpace: CGColorSpaceCreateDeviceRGB(), options: [kCGImageDestinationLossyCompressionQuality as CIImageRepresentationOption: 0.65])
    }

    struct Seen: Sendable { var words = ""; var thing = ""; var code: URL?; var faces = 0; var look: [Float] = [] }

    /// What the phone can tell by itself, in some milliseconds and without the internet.
    func read() async -> Seen? {
        await withCheckedContinuation { done in
            reading.async { [self] in
                #if targetEnvironment(simulator)
                lock.withLock { newest = Pretend.camera() }
                #endif
                guard let picture = lock.withLock({ newest }) else { return done.resume(returning: nil) }
                let text = VNRecognizeTextRequest(), codes = VNDetectBarcodesRequest(), things = VNClassifyImageRequest(), faces = VNDetectFaceRectanglesRequest()
                text.recognitionLevel = .accurate // about 0.2 s, and far fewer wrong letters than .fast
                text.minimumTextHeight = 0.015
                let reader = VNImageRequestHandler(cvPixelBuffer: picture)
                for look in [text, codes, things, faces] as [VNRequest] { try? reader.perform([look]) } // one by one: together, a failure of one cancels all
                var seen = Seen()
                seen.words = (text.results ?? []).compactMap { $0.topCandidates(1).first }.filter { $0.confidence > 0.4 }.prefix(12).map(\.string).joined(separator: "\n")
                seen.thing = (things.results ?? []).filter { $0.hasMinimumPrecision(0.6, forRecall: 0.3) }.prefix(2).map { $0.identifier.replacingOccurrences(of: "_", with: " ") }.joined(separator: ", ")
                seen.code = codes.results?.lazy.compactMap(\.payloadStringValue).compactMap { URL(string: $0) }.first { $0.scheme == "https" }
                seen.faces = (faces.results ?? []).filter { $0.boundingBox.width > 0.08 }.count
                seen.look = small(picture)
                done.resume(returning: seen)
            }
        }
    }

    /// The view as 12 by 12 grey dots, enough to see that something changed.
    private func small(_ picture: CVPixelBuffer) -> [Float] {
        let image = CIImage(cvPixelBuffer: picture), size = image.extent
        var dots = [UInt8](repeating: 0, count: 12 * 12 * 4)
        paint.render(image.transformed(by: .init(scaleX: 12 / size.width, y: 12 / size.height)), toBitmap: &dots, rowBytes: 48, bounds: CGRect(x: 0, y: 0, width: 12, height: 12), format: .RGBA8, colorSpace: CGColorSpaceCreateDeviceRGB())
        return stride(from: 0, to: dots.count, by: 4).map { (Float(dots[$0]) + Float(dots[$0 + 1]) + Float(dots[$0 + 2])) / 765 }
    }
}

struct Preview: UIViewRepresentable {
    let session: AVCaptureSession
    final class Screen: UIView {
        override class var layerClass: AnyClass { AVCaptureVideoPreviewLayer.self }
    }
    func makeUIView(context: Context) -> Screen {
        let view = Screen()
        let layer = view.layer as? AVCaptureVideoPreviewLayer
        layer?.session = session
        layer?.videoGravity = .resizeAspectFill
        return view
    }
    func updateUIView(_ view: Screen, context: Context) {}
}

struct LiveView: View {
    @Environment(Cauta.self) private var cauta
    @State private var eyes = Eyes.shared
    @State private var asksName = false
    @State private var name = ""
    @State private var finger: CGPoint? // where you tapped
    @State private var copied = false
    @State private var typed = ""
    @State private var held: Data? // the picture from when you began to type: the phone moves while you do
    @FocusState private var types: Bool
    @AppStorage("cameraQuestions") private var asked = "" // your own newest questions, one on each line
    @AppStorage("tappedPicture") private var knowsTap = false

    var body: some View {
        VStack(spacing: 12) {
            HStack {
                round("xmark", "Close") { cauta.looking = false }
                Spacer()
                Toggle(isOn: $eyes.watches) { Label("Watch along", systemImage: "eye") }.toggleStyle(.button).font(.grand(17)).tint(eyes.watches ? .orange : .white).padding(6).glass(Capsule())
                round("arrow.triangle.2.circlepath.camera", "Other camera") { eyes.lens.turn() }
            }
            Spacer()
            if !types { found }
            if let question = cauta.question { Ask(question: question) }
            if let sight = cauta.sight { card(sight).transition(.opacity.combined(with: .move(edge: .bottom))) }
            questions
            HStack(spacing: 14) {
                askBox
                if !types { Button { Task { await cauta.pressRing(); cauta.talking = false } } label: { Ring(mood: cauta.mood, loud: cauta.loud).frame(width: 76, height: 76) }.buttonStyle(Soft()).accessibilityLabel("Talk") }
            }
        }.padding(.horizontal, 16).padding(.bottom, 14)
        .background { // apart from the buttons, so that only they make room for the keyboard
            ZStack {
                Color.black.ignoresSafeArea()
                if eyes.allowed {
                    #if targetEnvironment(simulator)
                    Color.clear.overlay { if let picture = UIImage(contentsOfFile: Pretend.folder.appending(path: "see.jpg").path) { Image(uiImage: picture).resizable().scaledToFill() } }.clipped().ignoresSafeArea()
                    #else
                    Preview(session: eyes.lens.session).ignoresSafeArea()
                    #endif
                    GeometryReader { space in
                        Color.clear.contentShape(Rectangle()).onTapGesture { point in
                            knowsTap = true
                            finger = point
                            let part = eyes.picture(at: point, in: space.size)
                            if types { held = part } else { about("What is this? Tell me what helps most.", part) } // while you type, it says what you mean
                            Task { try? await Task.sleep(for: .seconds(1.6)); if finger == point { finger = nil } }
                        }
                        if let finger { RoundedRectangle(cornerRadius: 26, style: .continuous).stroke(.white, lineWidth: 2.5).frame(width: space.size.width * 0.55, height: space.size.width * 0.55).position(finger).allowsHitTesting(false).transition(.scale(scale: 1.25).combined(with: .opacity)) }
                    }.ignoresSafeArea().accessibilityLabel("Picture").accessibilityHint("Tap a thing to ask about it")
                } else { Text("Allow the camera in Settings > Apps > Cauta").font(.read).foregroundStyle(.white).padding(40).multilineTextAlignment(.center) }
                VStack { // so white words stay readable on a bright picture
                    LinearGradient(colors: [.black.opacity(0.45), .clear], startPoint: .top, endPoint: .bottom).frame(height: 170)
                    Spacer()
                    LinearGradient(colors: [.clear, .black.opacity(0.65)], startPoint: .top, endPoint: .bottom).frame(height: 380)
                }.ignoresSafeArea().allowsHitTesting(false)
            }
        }
        .environment(\.colorScheme, .dark)
        .animation(.silk, value: cauta.sight?.id)
        .animation(.silk, value: finger)
        .animation(.silk, value: types)
        .alert("Who is this?", isPresented: $asksName) {
            TextField("Name", text: $name)
            Button("Remember") { let new = name; name = ""; if !new.isEmpty { Task { await eyes.remember(new) } } }
            Button("Cancel", role: .cancel) { name = "" }
        } message: { Text("Ask them first. The face stays on your Pi.") }
        .task { await eyes.start(); if !cauta.listens || cauta.waiting { await cauta.beginTalk(); cauta.talking = false } }
        .onDisappear { eyes.stop(); cauta.sight = nil }
    }

    /// Any question about what the camera sees, typed. Saying it works at any time, without the name.
    private var askBox: some View {
        HStack(spacing: 6) {
            TextField("", text: $typed, prompt: Text("Ask or say anything").foregroundStyle(.white.opacity(0.75)), axis: .vertical).lineLimit(1...3).font(.grand(19)).focused($types)
                .submitLabel(.send).onSubmit(askTyped).padding(.leading, 22).padding(.vertical, 18)
                .onChange(of: typed) { _, new in if new.contains("\n") { typed = new.replacingOccurrences(of: "\n", with: ""); askTyped() } } // Return sends
                .onChange(of: types) { _, now in if now { held = eyes.picture() } }
            if types || !typed.isEmpty {
                Button(action: askTyped) { Image(systemName: "arrow.up").font(.title3.weight(.bold)).foregroundStyle(.black).frame(width: 46, height: 46).background(.white, in: Circle()) }
                    .buttonStyle(Soft()).padding(.trailing, 8).opacity(typed.isEmpty ? 0.45 : 1).disabled(typed.isEmpty).accessibilityLabel("Ask")
            } else { Image(systemName: "keyboard").font(.title3).foregroundStyle(.white.opacity(0.75)).padding(.trailing, 22).accessibilityHidden(true) }
        }.foregroundStyle(.white).tint(.white).glass(RoundedRectangle(cornerRadius: 32, style: .continuous)).contentShape(Rectangle()).onTapGesture { types = true }
    }
    private func askTyped() {
        let question = typed.trimmingCharacters(in: .whitespacesAndNewlines)
        types = false
        guard !question.isEmpty else { return }
        typed = ""
        let known = LiveView.ready.contains { $0.question == question || $0.name == question }
        if !known { asked = ([question] + own.filter { $0.lowercased() != question.lowercased() }).prefix(4).joined(separator: "\n") }
        about(question, held)
        held = nil
    }
    private var own: [String] { asked.split(separator: "\n").map(String.init) }

    /// One tap asks. Your own newest ones stay here; hold one to remove it.
    private static let ready: [(name: String, icon: String, question: String)] = [(name: "What's this?", icon: "sparkles", question: "What is this? Tell me what helps most."), ("Read it to me", "text.viewfinder", "Read me the words in this picture."),
        ("Translate it", "character.bubble", "Translate the words in this picture into English."), ("How do I use it?", "wrench.and.screwdriver", "How do I use this? Short steps."), ("What does it cost?", "tag", "What does this usually cost? Look it up.")]
    private var questions: some View {
        ScrollView(.horizontal) {
            HStack(spacing: 10) {
                quick(LiveView.ready[0].name, LiveView.ready[0].icon, LiveView.ready[0].question)
                ForEach(own, id: \.self) { mine in
                    quick(mine, "clock", mine).contextMenu { Button("Remove", systemImage: "trash") { asked = own.filter { $0 != mine }.joined(separator: "\n") } }
                }
                ForEach(LiveView.ready.dropFirst(), id: \.name) { quick($0.name, $0.icon, $0.question) }
            }.padding(.horizontal, 16).padding(.vertical, 4)
        }.scrollIndicators(.hidden).padding(.horizontal, -16).fixedSize(horizontal: false, vertical: true)
    }
    private func quick(_ name: String, _ icon: String, _ question: String) -> some View {
        Button { let picture = held; held = nil; types = false; about(question, picture) } label: { Label(name, systemImage: icon).font(.small).lineLimit(1).frame(maxWidth: 240).fixedSize().padding(.horizontal, 18).padding(.vertical, 13).glass(Capsule()) }
            .buttonStyle(Soft()).foregroundStyle(.white)
    }

    /// The whole answer, and it stays: until you close it or ask the next thing. A long one scrolls.
    private func card(_ turn: Turn) -> some View {
        let answer = Rules.readable(Rules.split(turn.answer).words)
        return VStack(alignment: .leading, spacing: 10) {
            HStack(alignment: .top) {
                Text(turn.question).font(.small).foregroundStyle(.white.opacity(0.7)).lineLimit(2)
                Spacer(minLength: 12)
                Button { cauta.sight = nil } label: { Image(systemName: "xmark").font(.footnote.weight(.bold)).frame(width: 44, height: 44).contentShape(Rectangle()) }.buttonStyle(Soft()).padding(-12).accessibilityLabel("Close the answer")
            }
            ViewThatFits(in: .vertical) {
                words(answer.isEmpty ? cauta.note : answer)
                ScrollView { words(answer) }.scrollIndicators(.visible)
            }.frame(maxHeight: 300, alignment: .top).fixedSize(horizontal: false, vertical: true)
        }.foregroundStyle(.white).padding(20).glass(RoundedRectangle(cornerRadius: 28, style: .continuous))
    }
    private func words(_ text: String) -> some View { Text(text).font(.read).lineSpacing(5).frame(maxWidth: .infinity, alignment: .leading).textSelection(.enabled) }

    /// A tap always gives something: the card appears at once and the answer is written into it. A running answer makes way.
    private func about(_ question: String, _ picture: Data? = nil) {
        Touch.step()
        cauta.ask(question, picture: picture)
    }

    /// Read by the phone itself. A tap asks about it, the small button copies.
    private var found: some View {
        HStack(spacing: 10) {
            ForEach(eyes.people, id: \.self) { name in Button { about("What should I remember about \(name)?") } label: { chip("person.fill", name) } }
            if eyes.stranger { Button { asksName = true } label: { chip("person.crop.circle.badge.plus", "Who's this?") } }
            if !eyes.note.isEmpty { chip("sparkles", eyes.note) }
            if let code = eyes.code { Link(destination: code) { chip("link", code.host() ?? "Open") } }
            if !eyes.words.isEmpty {
                Button { about("What does this say, and what should I know about it?") } label: { chip("text.viewfinder", eyes.words.replacingOccurrences(of: "\n", with: " ")) }
                Button { UIPasteboard.general.string = eyes.words; copied = true; Touch.good(); Task { try? await Task.sleep(for: .seconds(2)); copied = false } } label: { Image(systemName: copied ? "checkmark" : "doc.on.doc").font(.body.weight(.semibold)).frame(width: 46, height: 46).glass(Circle()) }.accessibilityLabel("Copy the text")
            }
            if !eyes.thing.isEmpty, eyes.words.isEmpty { Button { about("What is this, and what is useful to know about it?") } label: { chip("tag", eyes.thing) } }
            if !knowsTap, cauta.sight == nil, eyes.words.isEmpty, eyes.thing.isEmpty { chip("hand.tap", "Tap anything to ask about it") }
            Spacer(minLength: 0)
        }.buttonStyle(Soft()).foregroundStyle(.white).animation(.silk, value: eyes.people)
    }
    private func chip(_ icon: String, _ words: String) -> some View { Label(words, systemImage: icon).font(.small).lineLimit(1).padding(.horizontal, 16).padding(.vertical, 11).glass(Capsule()) }
    private func round(_ icon: String, _ name: String, _ act: @escaping () -> Void) -> some View {
        Button(action: act) { Image(systemName: icon).font(.title3.weight(.semibold)).frame(width: 50, height: 50).glass(Circle()) }.buttonStyle(Soft()).foregroundStyle(.white).accessibilityLabel(name)
    }
}
