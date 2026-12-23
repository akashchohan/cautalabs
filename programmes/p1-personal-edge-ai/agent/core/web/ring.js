// Cauta's living mark: the ring from the icon, drawn on a small canvas. It breathes when idle, opens up
// to your voice, turns while a model thinks, and ripples while Cauta speaks.
"use strict";

const ring = { state: "idle", loud: 0, light: false }; // app.js sets these
{
  const canvas = document.getElementById("ring"), pen = canvas.getContext("2d"), marks = document.querySelectorAll("canvas.mark");
  const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const WAVES = [
    { phase: 0, width: .085, colours: ["#c7ffe6", "#33f29e", "#058f8f"] },
    { phase: 1.9, width: .068, colours: ["#f0ffb3", "#8cfa6b", "#0ab36b"] },
    { phase: 3.9, width: .036, colours: ["#ffffff", "#e6fff2", "#ffffff"], onLight: ["#0b4d38", "#0f6b4b", "#0b4d38"] },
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
    if (canvas.ownerDocument.hidden || Math.abs(now - before) < (ring.state === "idle" ? 30 : 14)) return; // 60 pictures a second, and 30 while it rests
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
    glow.addColorStop(0, "#33f29e00"); glow.addColorStop(.42, `rgb(51 242 158 / ${.24 + loud * .4})`); glow.addColorStop(1, "#33f29e00");
    pen.fillStyle = glow;
    pen.fillRect(0, 0, size, size);
    const core = pen.createRadialGradient(middle, middle - radius * .3, 0, middle, middle, radius); // a breath of light inside, brighter with the voice
    core.addColorStop(0, `rgb(170 255 214 / ${.1 + loud * .5})`); core.addColorStop(.7, `rgb(20 190 150 / ${.05 + loud * .25})`); core.addColorStop(1, "#14be9600");
    pen.fillStyle = core;
    pen.fillRect(0, 0, size, size);
    pen.lineJoin = "round";
    WAVES.forEach((wave, number) => {
      const deep = radius * (depth * 1.6 + loud * .3);
      pen.beginPath();
      for (let i = 0; i <= 160; i++) {
        const at = i / 160 * Math.PI * 2;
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
      if (number === 2) return;
      pen.strokeStyle = "#fff"; // a bright line along the middle, so it looks like a tube of light
      pen.globalAlpha = ring.light ? .3 : .55;
      pen.lineWidth *= .22;
      pen.stroke();
    });
    pen.globalAlpha = 1;
    for (const mark of marks) { // the same living ring beside the name
      const to = mark.getContext("2d");
      to.clearRect(0, 0, mark.width, mark.height);
      to.drawImage(canvas, 0, 0, mark.width, mark.height);
    }
  }
  ring.restart();
}
