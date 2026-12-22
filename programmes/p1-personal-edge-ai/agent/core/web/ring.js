// Cauta's living mark: the ring from the icon, drawn on a small canvas. It breathes when idle, opens up
// to your voice, turns while a model thinks, and ripples while Cauta speaks.
"use strict";

const ring = { state: "idle", loud: 0, light: false }; // app.js sets these
{
  const canvas = document.getElementById("ring"), pen = canvas.getContext("2d");
  const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const WAVES = [ // on dark, then on light
    { phase: 0, width: .085, colours: ["#ffffff", "#8e8e93", "#3f3f44"], onLight: ["#111111", "#6f6f73", "#b9b9bd"] },
    { phase: 1.9, width: .068, colours: ["#55555b", "#c9c9ce", "#77777d"], onLight: ["#c4c4c8", "#4a4a4e", "#8d8d92"] },
    { phase: 3.9, width: .036, colours: ["#ffffff", "#ececee", "#ffffff"], onLight: ["#000000", "#222224", "#000000"] },
  ];
  const MOODS = { // how far it waves, how fast it moves and turns
    idle: [.09, .5, .05], listening: [.1, .9, .1], home: [.15, 2.2, .5], cloud: [.16, 2.6, .8], speaking: [.1, 1.6, .12],
  };
  let [depth, speed, turn] = MOODS.idle, time = 0, angle = 0, loud = 0, before = 0;

  // The ring may sit in the small window on top of other apps. Then that window's clock counts, because the
  // page behind it can be hidden.
  let turnNumber = 0;
  ring.restart = () => { const mine = ++turnNumber, next = now => { if (mine === turnNumber) { ask(next); draw(now); } }; ask(next); };
  const ask = next => (canvas.ownerDocument.defaultView ?? window).requestAnimationFrame(next);

  function draw(now) {
    if (canvas.ownerDocument.hidden || Math.abs(now - before) < (ring.state === "idle" ? 80 : 32)) return; // 30 pictures a second are enough, and 12 while it rests
    const step = Math.max(0, Math.min(.1, (now - before) / 1000));
    before = now;
    const size = Math.round(canvas.clientWidth * Math.min(2, devicePixelRatio));
    if (!size) return;
    if (canvas.width !== size) canvas.width = canvas.height = size;
    const mood = MOODS[ring.state] ?? MOODS.idle, ease = 1 - Math.exp(-step * 5);
    depth += (mood[0] - depth) * ease; speed += (mood[1] - speed) * ease; turn += (mood[2] - turn) * ease;
    loud += (ring.loud - loud) * (1 - Math.exp(-step * 16));
    if (!still) { time += step * speed; angle += step * turn; }

    const middle = size / 2, radius = size * (.28 + loud * .03);
    pen.clearRect(0, 0, size, size);
    const glow = pen.createRadialGradient(middle, middle, radius * .45, middle, middle, size * .5);
    const shine = ring.light ? "0 0 0" : "255 255 255", much = ring.light ? .07 : .12;
    glow.addColorStop(0, `rgb(${shine} / 0)`); glow.addColorStop(.42, `rgb(${shine} / ${much + loud * .3})`); glow.addColorStop(1, `rgb(${shine} / 0)`);
    pen.fillStyle = glow;
    pen.fillRect(0, 0, size, size);
    pen.lineJoin = "round";
    WAVES.forEach((wave, number) => {
      const deep = radius * (depth * 1.6 + loud * .3);
      pen.beginPath();
      for (let i = 0; i <= 90; i++) {
        const at = i / 90 * Math.PI * 2;
        const far = radius + deep * Math.sin(3 * at + wave.phase + time * (number % 2 ? -1 : 1)) * (.6 + .4 * Math.cos(at - wave.phase + time * .6));
        pen.lineTo(middle + far * Math.cos(at + angle), middle + far * Math.sin(at + angle));
      }
      pen.closePath();
      const colour = pen.createLinearGradient(size * .2, size * .2, size * .8, size * .8);
      ((ring.light && wave.onLight) || wave.colours).forEach((shade, i) => colour.addColorStop(i / 2, shade));
      pen.strokeStyle = colour;
      pen.globalAlpha = number === 2 ? .85 : .95;
      pen.lineWidth = radius * wave.width * 2.2;
      pen.stroke();
    });
    pen.globalAlpha = 1;
  }
  ring.restart();
}
