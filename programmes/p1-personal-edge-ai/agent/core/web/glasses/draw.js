// Everything the glasses show as a picture: the ring with depth, the clock, the arrow and the way ahead.
// Greys become greens there, 16 of them, and black is see-through.
const grey = light => { const level = Math.round(Math.max(0, Math.min(1, light)) * 15) * 17; return `rgb(${level},${level},${level})`; };
export function canvas(wide, high) {
  const art = document.createElement("canvas"), pen = art.getContext("2d");
  art.width = wide; art.height = high; pen.lineCap = pen.lineJoin = "round";
  return { art, pen, wide, high, clear() { pen.fillStyle = "#000"; pen.fillRect(0, 0, wide, high); } };
}
export const png = ({ art }) => Uint8Array.from(atob(art.toDataURL("image/png").split(",")[1]), letter => letter.charCodeAt(0)); // at once: toBlob lets a moving ring wait 50 ms

// Cauta's three bands, leaning back and turning in space: what is near is brighter and thicker.
export function ring(page, time, mood) {
  page.clear();
  if (mood === "gone") return;
  const { pen, wide } = page, size = wide * .34, lively = mood === "still" ? .1 : mood === "thinking" ? .15 : .21;
  const lean = .55 + .12 * Math.sin(time * .35), swing = .3 * Math.sin(time * .22), pieces = [];
  for (let band = 0; band < 3; band++) {
    let last = null;
    for (let i = 0; i <= 72; i++) {
      const at = i / 72 * Math.PI * 2, phase = band * 2.1, wave = Math.sin(3 * at + phase + time * (band % 2 ? -1 : 1));
      const far = size * (1 + lively * wave * (.6 + .4 * Math.cos(at - phase + time * .6)));
      let x = far * Math.cos(at + time * .2), y = far * Math.sin(at + time * .2), z = size * (.16 + lively) * Math.sin(2 * at + phase - time * .7);
      [y, z] = [y * Math.cos(lean) - z * Math.sin(lean), y * Math.sin(lean) + z * Math.cos(lean)];
      [x, z] = [x * Math.cos(swing) + z * Math.sin(swing), z * Math.cos(swing) - x * Math.sin(swing)];
      const near = 1 / (1 - z / (size * 4.2)), point = { x: wide / 2 + x * near, y: wide / 2 + y * near, z: z / size };
      if (last) pieces.push({ from: last, to: point, z: (last.z + point.z) / 2, band });
      last = point;
    }
  }
  pieces.sort((a, b) => a.z - b.z);
  for (const { from, to, z, band } of pieces) {
    const near = (z + 1) / 2;
    pen.beginPath(); pen.moveTo(from.x, from.y); pen.lineTo(to.x, to.y);
    pen.lineWidth = wide / 64 * (1 + 2.6 * near) * (band === 2 ? .8 : 1);
    pen.strokeStyle = grey([.3, .5, .8][band] * .55 + near * .55);
    pen.stroke();
  }
}

export function clock(page, words) {
  page.clear();
  const { pen, high } = page, light = pen.createLinearGradient(0, high * .1, 0, high * .9);
  light.addColorStop(0, grey(1)); light.addColorStop(1, grey(.55));
  pen.fillStyle = light; pen.textBaseline = "middle";
  pen.font = `500 ${high * .92}px ui-rounded, "URW Gothic", "Avenir Next", system-ui, sans-serif`;
  pen.fillText(words, 2, high * .54);
}

// The small cards of the start page: a name, and what it says now. full: how full a battery is.
export function tiles(page, cards) {
  page.clear();
  const { pen, wide, high } = page, gap = 10, each = (wide - gap * (cards.length - 1) - 4) / cards.length;
  const letters = (weight, size) => { pen.font = `${weight} ${size}px ui-rounded, "URW Gothic", "Avenir Next", system-ui, sans-serif`; };
  pen.textBaseline = "middle";
  cards.forEach(({ name, words, full, charging }, i) => {
    const x = 2 + i * (each + gap);
    pen.beginPath(); pen.roundRect(x, 2, each, high - 4, 16); pen.strokeStyle = grey(.34); pen.lineWidth = 2; pen.stroke();
    letters(500, 17); pen.fillStyle = grey(.6); pen.textAlign = "left"; pen.fillText(name, x + 14, full === undefined ? high / 2 : high * .34, each * .5);
    letters(600, 25); pen.fillStyle = grey(1); pen.textAlign = "right"; pen.fillText(words, x + each - 14, high / 2 + 1);
    if (full === undefined) return;
    const bar = each * .38, y = high * .66;
    pen.beginPath(); pen.roundRect(x + 14, y, bar, 7, 3.5); pen.fillStyle = grey(.25); pen.fill();
    if (full > 0) { pen.beginPath(); pen.roundRect(x + 14, y, Math.max(7, bar * Math.min(1, full)), 7, 3.5); pen.fillStyle = grey(full <= .2 ? 1 : .8); pen.fill(); }
    if (charging) { pen.beginPath(); [[6, -9], [-1, 2], [4, 2], [1, 11], [9, -1], [4, -1]].forEach(([a, b]) => pen.lineTo(x + 14 + bar + 8 + a, y + 2 + b)); pen.closePath(); pen.fillStyle = grey(1); pen.fill(); }
  });
  pen.textAlign = "left";
}
export const halves = page => [0, 1].map(side => { const half = canvas(page.wide / 2, page.high); half.pen.drawImage(page.art, -side * half.wide, 0); return half; });

// An arrow lying on the ground in front of you, turned to where the way goes.
const SHAPE = [[0, 1], [.72, .1], [.3, .1], [.3, -.9], [-.3, -.9], [-.3, .1], [-.72, .1]];
export function arrow(page, degrees, arrived = false) {
  page.clear();
  const { pen, wide } = page, turn = degrees * Math.PI / 180;
  const see = ([x, y], up = 0) => { const across = x * Math.cos(turn) + y * Math.sin(turn), front = y * Math.cos(turn) - x * Math.sin(turn), near = 2.6 / (2.6 + front); return [wide / 2 + across * near * wide * .36, wide * .56 - front * near * wide * .27 - up * near * wide * .12]; };
  const draw = (points, up, fill, line) => { pen.beginPath(); points.forEach(point => pen.lineTo(...see(point, up))); pen.closePath(); if (fill) { pen.fillStyle = fill; pen.fill(); } if (line) { pen.strokeStyle = line; pen.lineWidth = 2; pen.stroke(); } };
  const shape = arrived ? Array.from({ length: 40 }, (_, i) => [.75 * Math.cos(i / 40 * 2 * Math.PI), .75 * Math.sin(i / 40 * 2 * Math.PI)]) : SHAPE;
  for (let up = 0; up < 1; up += .2) draw(shape, up, grey(.22 + up * .12));
  draw(shape, 1, grey(.92), grey(1));
}

export function map(page, seen) {
  page.clear();
  const { pen, wide, high } = page;
  for (const done of [true, false]) {
    let last = null;
    for (const point of [...seen].reverse()) {
      if (last && point && point.done === done) {
        pen.beginPath(); pen.moveTo(last.x, last.y); pen.lineTo(point.x, point.y);
        pen.lineWidth = Math.min(16, 2 + 9 * point.near); pen.strokeStyle = grey(done ? .28 : .45 + .4 * Math.min(1, point.near)); pen.stroke();
      }
      last = point;
    }
  }
  const y = high * .82; // you
  pen.beginPath(); pen.moveTo(wide / 2, y - 13); pen.lineTo(wide / 2 + 11, y + 11); pen.lineTo(wide / 2, y + 5); pen.lineTo(wide / 2 - 11, y + 11); pen.closePath();
  pen.fillStyle = "#fff"; pen.strokeStyle = "#000"; pen.lineWidth = 4; pen.stroke(); pen.fill();
}
