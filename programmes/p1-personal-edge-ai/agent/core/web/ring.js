// Cauta's living mark: the ring from the icon, drawn on a small canvas. It breathes when idle, opens up
// to your voice, turns while a model thinks, and ripples while Cauta speaks.
"use strict";

const ring = { state: "idle", loud: 0, light: false, resting: false }; // app.js sets these
{
  const canvas = document.getElementById("ring"), pen = canvas.getContext("2d"), marks = document.querySelectorAll("canvas.mark");
  const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const WAVES = [ // two green threads and one in the colour of the letters
    { phase: 0, width: .075, colours: ["#7ee2b1", "#3fbf83"], onLight: ["#1f9d63", "#0f6b43"] },
    { phase: 1.9, width: .058, colours: ["#c9f2d9", "#5fce98"], onLight: ["#7fc9a2", "#2f9f6b"] },
    { phase: 3.9, width: .03, colours: ["#eceeed", "#eceeed"], onLight: ["#161a18", "#161a18"] },
  ];
  const MOODS = { // how far it waves, how fast it moves and turns
    idle: [.125, .5, .05], listening: [.135, .9, .1], home: [.17, 2.2, .5], cloud: [.18, 2.6, .8], speaking: [.135, 1.6, .12],
  };
  let [depth, speed, turn] = MOODS.idle, time = 0, angle = 0, loud = 0, before = 0;

  // The ring may sit in the small window on top of other apps. Then that window's clock counts, because the
  // page behind it can be hidden.
  let turnNumber = 0;
  ring.restart = () => { const mine = ++turnNumber, next = now => { if (mine === turnNumber) { ask(next); draw(now); } }; ask(next); };
  const ask = next => (canvas.ownerDocument.defaultView ?? window).requestAnimationFrame(next);

  function draw(now) {
    if (canvas.ownerDocument.hidden || Math.abs(now - before) < (ring.resting && ring.loud < .03 ? 95 : 30)) return; // 30 pictures a second, and 10 while nobody uses the page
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
    const glow = pen.createRadialGradient(middle, middle, radius * .5, middle, middle, size * .5), breath = still ? .5 : .5 - .5 * Math.cos(now / 1000 * Math.PI / 2.6); // its light comes and goes, about as slowly as you breathe
    const light = (ring.light ? .05 + .13 * breath : .08 + .26 * breath) + loud * .3;
    glow.addColorStop(0, "#5fce9800"); glow.addColorStop(.38, `rgb(95 206 152 / ${light})`); glow.addColorStop(1, "#5fce9800");
    pen.fillStyle = glow;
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
      (ring.light ? wave.onLight : wave.colours).forEach((shade, i) => colour.addColorStop(i, shade));
      pen.strokeStyle = colour;
      pen.lineWidth = radius * wave.width * (size < 200 ? 2.7 : 2.2); // small, it needs a stronger line
      pen.stroke();
    });
    for (const mark of marks) { // the same living ring beside the name
      const to = mark.getContext("2d");
      to.clearRect(0, 0, mark.width, mark.height);
      to.drawImage(canvas, 0, 0, mark.width, mark.height);
    }
  }
  ring.restart();
}
