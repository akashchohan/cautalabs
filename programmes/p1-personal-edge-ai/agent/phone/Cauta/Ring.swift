// Cauta's living mark, the same three threads as in the page (core/web/ring.js), drawn as light by the graphics chip: it
// opens up to your voice, turns while a model thinks, and sends out waves while Cauta speaks.
import MetalKit
import SwiftUI

struct Ring: View {
    let mood: Cauta.Mood
    var loud: Float = 0
    var rests = false // the small one while the big one is on the same page: ten pictures a second are enough
    @Environment(\.accessibilityReduceMotion) private var still
    @Environment(\.colorScheme) private var scheme

    var body: some View {
        Light(mood: mood, loud: loud, rests: rests, still: still, dark: scheme == .dark).aspectRatio(1, contentMode: .fit)
            .allowsHitTesting(false).background(Color.white.opacity(0.001)).contentShape(Circle()).accessibilityHidden(true) // the button around it gets the touch
    }
}

private struct Light: UIViewRepresentable {
    let mood: Cauta.Mood
    let loud: Float
    let rests: Bool
    let still: Bool
    let dark: Bool

    func makeCoordinator() -> RingPainter { RingPainter() }
    func makeUIView(context: Context) -> MTKView {
        let view = SleepyView(frame: .zero, device: RingPainter.device)
        view.sleepInPocket()
        view.delegate = context.coordinator
        view.isOpaque = false
        view.backgroundColor = .clear
        view.clearColor = MTLClearColor(red: 0, green: 0, blue: 0, alpha: 0)
        view.isUserInteractionEnabled = false
        return view
    }
    func updateUIView(_ view: MTKView, context: Context) {
        context.coordinator.wish(mood.rawValue, loud: Double(loud), still: still, dark: dark)
        let calm = ProcessInfo.processInfo.isLowPowerModeEnabled ? 2 : 1
        view.preferredFramesPerSecond = (rests ? 10 : mood == .off || mood == .waiting ? 30 : 60) / calm // half the work while nothing happens, and half again when you save battery
    }
}

/// It draws nothing while the app is not on the screen, also during a talk with the phone locked.
private final class SleepyView: MTKView {
    func sleepInPocket() {
        isPaused = UIApplication.shared.applicationState == .background // a talk that ends there makes a new ring
        NotificationCenter.default.addObserver(self, selector: #selector(sleep), name: UIApplication.didEnterBackgroundNotification, object: nil)
        NotificationCenter.default.addObserver(self, selector: #selector(wake), name: UIApplication.willEnterForegroundNotification, object: nil)
    }
    @objc private func sleep() { isPaused = true }
    @objc private func wake() { isPaused = false }
}

/// What the ring does now, moving softly towards what it should do.
struct RingMotion {
    var depth = 0.125, speed = 0.5, turn = 0.05, time = 0.0, angle = 0.0, loud = 0.0, wave = 0.0, breath = 0.5
    private var before = 0.0

    mutating func move(to mood: String, loud wish: Double, at now: Double, still: Bool) {
        let step = max(0, min(0.1, now - before)), ease = 1 - exp(-step * 5)
        before = now
        let goal: (Double, Double, Double) = switch mood {
        case "listening": (0.135, 0.9, 0.1)
        case "home": (0.17, 2.2, 0.5)
        case "cloud": (0.18, 2.6, 0.8)
        case "speaking": (0.135, 1.6, 0.12)
        default: (0.125, 0.5, 0.05)
        }
        depth += (goal.0 - depth) * ease; speed += (goal.1 - speed) * ease; turn += (goal.2 - turn) * ease
        wave += ((mood == "speaking" ? 1 : 0) - wave) * ease
        let voice = mood == "speaking" ? 0.35 + 0.25 * sin(now * 9) * sin(now * 5.3) : wish
        loud += (voice - loud) * (1 - exp(-step * 16))
        breath = still ? 0.5 : 0.5 - 0.5 * cos(now * .pi / 2.6) // its light comes and goes, about as slowly as you breathe
        if !still { time += step * speed; angle += step * turn }
    }
}

final class RingPainter: NSObject, MTKViewDelegate {
    static let device = MTLCreateSystemDefaultDevice()
    private static let queue = device?.makeCommandQueue()
    private static let paint: MTLRenderPipelineState? = {
        guard let device, let library = try? device.makeLibrary(source: shader, options: nil) else { return nil }
        let plan = MTLRenderPipelineDescriptor()
        plan.vertexFunction = library.makeFunction(name: "corner")
        plan.fragmentFunction = library.makeFunction(name: "ring")
        plan.colorAttachments[0].pixelFormat = .bgra8Unorm
        return try? device.makeRenderPipelineState(descriptor: plan)
    }()
    private var motion = RingMotion()
    private var mood = "off", loud = 0.0, still = false, dark = true

    func wish(_ mood: String, loud: Double, still: Bool, dark: Bool) { (self.mood, self.loud, self.still, self.dark) = (mood, loud, still, dark) }
    func mtkView(_ view: MTKView, drawableSizeWillChange size: CGSize) {}

    func draw(in view: MTKView) {
        guard let pass = view.currentRenderPassDescriptor, let screen = view.currentDrawable, let work = RingPainter.queue?.makeCommandBuffer() else { return }
        motion.move(to: mood, loud: loud, at: CACurrentMediaTime(), still: still)
        RingPainter.encode(motion, dark: dark, pixels: view.drawableSize.width, pass: pass, into: work)
        work.present(screen)
        work.commit()
    }

    static func encode(_ motion: RingMotion, dark: Bool, pixels: Double, pass: MTLRenderPassDescriptor, into work: MTLCommandBuffer) {
        guard let paint, let pen = work.makeRenderCommandEncoder(descriptor: pass) else { return }
        var numbers = [motion.time, motion.angle, motion.depth, motion.loud, motion.wave, dark ? 1 : 0, pixels, motion.breath].map(Float.init)
        pen.setRenderPipelineState(paint)
        pen.setFragmentBytes(&numbers, length: numbers.count * 4, index: 0)
        pen.drawPrimitives(type: .triangleStrip, vertexStart: 0, vertexCount: 4)
        pen.endEncoding()
    }

    // Compiled on the phone in a moment, so the project needs no extra tools.
    private static let shader = """
    #include <metal_stdlib>
    using namespace metal;
    struct Spot { float4 at [[position]]; float2 p; };
    struct Now { float time, angle, depth, loud, wave, dark, pixels, breath; };
    vertex Spot corner(uint i [[vertex_id]]) {
        float2 p = float2(i & 1 ? 1 : -1, i & 2 ? 1 : -1);
        return { float4(p, 0, 1), float2(p.x, -p.y) };
    }
    // Three colours along a line across the ring, drifting slowly.
    static float3 mix3(float3 a, float3 b, float3 c, float t) { return t < .5 ? mix(a, b, smoothstep(0., 1., t * 2)) : mix(b, c, smoothstep(0., 1., t * 2 - 1)); }
    fragment float4 ring(Spot in [[stage_in]], constant Now &now [[buffer(0)]]) {
        float2 p = in.p;
        float far = length(p), at = atan2(p.y, p.x) - now.angle, edge = 2.5 / now.pixels;
        float radius = .56 + now.loud * .05, small = 1 + 1.2 * saturate((420 - now.pixels) / 260); // thicker threads when it is tiny
        float3 light = 0; float cover = 0;
        // The inside: clear, and a little lighter with a voice.
        float inside = 1 - smoothstep(radius - .06, radius, far);
        float lens = inside * (.015 + .05 * pow(saturate(far / radius), 3) + now.loud * .18 * (1 - far / radius));
        light += mix(float3(.05, .7, .58), float3(.62, 1, .84), saturate(.5 - p.y)) * lens;
        cover = lens * .8;
        // Light around the ring, which grows with the voice; while Cauta speaks, waves run outwards.
        float away = far - radius, halo = exp(-abs(away) * (9 - now.loud * 3)) * (.05 + .2 * now.breath + now.loud * .3);
        halo += now.wave * .06 * pow(saturate(.5 + .5 * sin(away * 34 - now.time * 5)), 6) * smoothstep(.0, .08, away) * exp(-away * 6);
        halo *= smoothstep(1., .6, far);
        float3 aura = mix3(float3(.37, .81, .6), float3(.24, .68, .5), float3(.55, .88, .7), .5 + .5 * sin(at + now.time * .3));
        light += aura * halo; cover += halo * mix(.75, .9, now.dark);
        for (int n = 0; n < 3; n++) {
            float phase = n == 0 ? 0. : n == 1 ? 1.9 : 3.9, way = n == 1 ? -1. : 1.;
            float wide = (n == 0 ? .044 : n == 1 ? .034 : .016) * (1 + now.loud * .25) * small;
            float deep = radius * (now.depth * 1.6 + now.loud * .3);
            float turn = 3 * at + phase + now.time * way, sway = .6 + .4 * cos(at - phase + now.time * .6);
            float here = radius + deep * sin(turn) * sway;
            float slope = deep * (3 * cos(turn) * sway - .4 * sin(at - phase + now.time * .6) * sin(turn)) / max(far, .2);
            float off = (far - here) / sqrt(1 + slope * slope), near = abs(off);
            float line = .5 + .5 * dot(p, float2(.62, .62)) + .12 * sin(at * 2 + now.time * .5);
            float3 tint = n == 0 ? mix3(float3(.61, .89, .75), float3(.24, .7, .48), float3(.07, .5, .31), line)
                        : n == 1 ? mix3(float3(.75, .92, .83), float3(.45, .82, .62), float3(.12, .56, .36), line)
                        : mix(float3(.02, .3, .22), float3(1), now.dark);
            float body = 1 - smoothstep(wide - edge, wide + edge, near), round = saturate(off / wide * .5 + .5);
            // A glass thread: darker at its lower side, one sharp streak of light on the upper.
            float shade = .72 + .38 * sqrt(saturate(1 - pow(off / wide, 2))), streak = exp(-pow((round - .7) * 7, 2)) * (n == 2 ? 0. : .18);
            float glow = exp(-near / wide * .75) * (n == 2 ? .03 : .11) * (1 + now.loud * 2) * smoothstep(1., .85, far) * smoothstep(.02, .42, far);
            light += tint * glow * (1 - body); cover += glow * (1 - body) * mix(.8, .6, now.dark);
            float solid = body * (n == 2 ? .95 : .9);
            light = mix(light, tint * shade + streak, solid); cover = mix(min(cover, 1.), 1., solid);
        }
        cover = saturate(cover);
        light = min(light, 1.);
        return float4(min(light, max(cover, now.dark * light)), max(cover, now.dark * max(light.r, max(light.g, light.b)) * .55));
    }
    """
}
