// Cauta's living ring for any web page, with nothing else needed:
//   <script src="cauta-ring.js"></script>
//   <cauta-ring mood="idle" style="width: 300px"></cauta-ring>
// mood: idle, listening, home (thinking on your Pi), cloud (thinking online), speaking.
// loud: 0 to 1, how loud the voice is now. light: for a bright background. still: no movement.
// The same drawing as in the iPhone app (phone/Cauta/Ring.swift).
"use strict";
(() => {
  const SHADER = `precision highp float;
uniform float time, angle, depth, loud, wave, dark, pixels;
varying vec2 p;
float saturate(float x) { return clamp(x, 0., 1.); }
vec3 mix3(vec3 a, vec3 b, vec3 c, float t) { return t < .5 ? mix(a, b, smoothstep(0., 1., t * 2.)) : mix(b, c, smoothstep(0., 1., t * 2. - 1.)); }
void main() {
  float far = length(p), at = atan(p.y, p.x) - angle, edge = 2.5 / pixels;
  float radius = .56 + loud * .05, small = 1. + 1.2 * saturate((420. - pixels) / 260.);
  vec3 light = vec3(0.); float cover = 0.;
  float inside = 1. - smoothstep(radius - .06, radius, far);
  float lens = inside * (.05 + .16 * pow(saturate(far / radius), 3.) + loud * .3 * (1. - far / radius));
  lens += inside * .13 * (1. - smoothstep(0., .55, length(p - vec2(-.16, -.3))));
  light += mix(vec3(.05, .7, .58), vec3(.62, 1., .84), saturate(.5 - p.y)) * lens;
  cover = lens * .8;
  float away = far - radius, halo = exp(-abs(away) * (9. - loud * 3.5)) * (.26 + loud * .5);
  halo += wave * .16 * pow(saturate(.5 + .5 * sin(away * 34. - time * 5.)), 6.) * smoothstep(0., .08, away) * exp(-away * 6.);
  halo *= 1. - smoothstep(.6, 1., far);
  vec3 aura = mix3(vec3(.2, .95, .62), vec3(.03, .66, .6), vec3(.62, 1., .46), .5 + .5 * sin(at + time * .3));
  light += aura * halo; cover += halo * mix(.75, .9, dark);
  for (int n = 0; n < 3; n++) {
    float phase = n == 0 ? 0. : n == 1 ? 1.9 : 3.9, way = n == 1 ? -1. : 1.;
    float wide = (n == 0 ? .046 : n == 1 ? .037 : .015) * (1. + loud * .25) * small;
    float deep = radius * (depth * 1.6 + loud * .3);
    float turn = 3. * at + phase + time * way, sway = .6 + .4 * cos(at - phase + time * .6);
    float here = radius + deep * sin(turn) * sway;
    float slope = deep * (3. * cos(turn) * sway - .4 * sin(at - phase + time * .6) * sin(turn)) / max(far, .2);
    float off = (far - here) / sqrt(1. + slope * slope), near = abs(off);
    float line = .5 + .5 * dot(p, vec2(.62)) + .12 * sin(at * 2. + time * .5);
    vec3 tint = n == 0 ? mix3(vec3(.78, 1., .9), vec3(.2, .95, .62), vec3(.02, .56, .56), line)
              : n == 1 ? mix3(vec3(.94, 1., .7), vec3(.55, .98, .42), vec3(.04, .7, .42), line)
              : mix(vec3(.02, .3, .22), vec3(1.), dark);
    float body = 1. - smoothstep(wide - edge, wide + edge, near), round = saturate(off / wide * .5 + .5);
    float shade = .72 + .38 * sqrt(saturate(1. - off * off / (wide * wide))), streak = exp(-pow(abs(round - .7) * 7., 2.)) * (n == 2 ? 0. : .55);
    float glow = exp(-near / wide * .75) * (n == 2 ? .1 : .3) * (1. + loud) * (1. - smoothstep(.85, 1., far)) * smoothstep(.02, .42, far);
    light += tint * glow * (1. - body); cover += glow * (1. - body) * mix(.8, .6, dark);
    float solid = body * (n == 2 ? .95 : .9);
    light = mix(light, tint * shade + streak, solid); cover = mix(min(cover, 1.), 1., solid);
  }
  cover = saturate(cover); light = min(light, vec3(1.));
  gl_FragColor = vec4(min(light, max(vec3(cover), dark * light)), max(cover, dark * max(light.r, max(light.g, light.b)) * .55));
}`;
  const MOODS = { idle: [.09, .5, .05], listening: [.1, .9, .1], home: [.15, 2.2, .5], cloud: [.16, 2.6, .8], speaking: [.1, 1.6, .12] };

  class CautaRing extends HTMLElement {
    static observedAttributes = ["mood", "loud"];
    connectedCallback() {
      if (!this.canvas) {
        this.canvas = document.createElement("canvas");
        this.canvas.style.cssText = "display: block; width: 100%; aspect-ratio: 1";
        this.style.display ||= "block";
        this.append(this.canvas);
        const pen = this.pen = this.canvas.getContext("webgl", { alpha: true, premultipliedAlpha: true, preserveDrawingBuffer: this.hasAttribute("keep") });
        const program = pen.createProgram();
        for (const [kind, code] of [[pen.VERTEX_SHADER, "attribute vec2 at; varying vec2 p; void main() { p = vec2(at.x, -at.y); gl_Position = vec4(at, 0., 1.); }"], [pen.FRAGMENT_SHADER, SHADER]]) {
          const part = pen.createShader(kind);
          pen.shaderSource(part, code); pen.compileShader(part);
          if (!pen.getShaderParameter(part, pen.COMPILE_STATUS)) throw new Error(pen.getShaderInfoLog(part));
          pen.attachShader(program, part);
        }
        pen.linkProgram(program); pen.useProgram(program);
        pen.bindBuffer(pen.ARRAY_BUFFER, pen.createBuffer());
        pen.bufferData(pen.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), pen.STATIC_DRAW);
        pen.enableVertexAttribArray(0); pen.bindAttribLocation(program, 0, "at"); pen.vertexAttribPointer(pen.getAttribLocation(program, "at"), 2, pen.FLOAT, false, 0, 0);
        this.places = Object.fromEntries(["time", "angle", "depth", "loud", "wave", "dark", "pixels"].map(name => [name, pen.getUniformLocation(program, name)]));
        this.now = { time: 0, angle: 0, depth: .09, loud: 0, wave: 0, speed: .5, turn: .05 };
      }
      this.before = 0;
      const next = at => { if (!this.isConnected) return; this.frame = requestAnimationFrame(next); if (!document.hidden) { this.move(at / 1000); this.draw(); } };
      if (!this.hasAttribute("still")) this.frame = requestAnimationFrame(next); else this.draw();
    }
    disconnectedCallback() { cancelAnimationFrame(this.frame); }

    /** One step towards what the mood wants. at: seconds. */
    move(at) {
      const now = this.now, mood = this.getAttribute("mood") ?? "idle", goal = MOODS[mood] ?? MOODS.idle;
      const step = Math.max(0, Math.min(.1, at - this.before)), ease = 1 - Math.exp(-step * 5);
      this.before = at;
      now.depth += (goal[0] - now.depth) * ease; now.speed += (goal[1] - now.speed) * ease; now.turn += (goal[2] - now.turn) * ease;
      now.wave += ((mood === "speaking" ? 1 : 0) - now.wave) * ease;
      const voice = mood === "speaking" ? .35 + .25 * Math.sin(at * 9) * Math.sin(at * 5.3) : Number(this.getAttribute("loud") ?? 0);
      now.loud += (voice - now.loud) * (1 - Math.exp(-step * 16));
      now.time += step * now.speed; now.angle += step * now.turn;
    }
    draw(size = Math.round(this.canvas.clientWidth * Math.min(3, devicePixelRatio))) {
      if (!size) return;
      const { pen, now, places } = this;
      if (this.canvas.width !== size) this.canvas.width = this.canvas.height = size;
      pen.viewport(0, 0, size, size);
      for (const name of ["time", "angle", "depth", "loud", "wave"]) pen.uniform1f(places[name], now[name]);
      pen.uniform1f(places.dark, this.hasAttribute("light") ? 0 : 1); pen.uniform1f(places.pixels, size);
      pen.drawArrays(pen.TRIANGLE_STRIP, 0, 4);
    }
  }
  customElements.define("cauta-ring", CautaRing);
})();
