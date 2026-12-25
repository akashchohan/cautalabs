// The air of cautalabs.com.
// The page is cut into thin upright lines. Where a picture has ink, a line is thick.
// Every scene is the same lines with other thick parts, so one picture can turn into the next.
// Cauta's ring goes through all of them: sound, full stop, touch, voice, memory, and at last Cauta itself.
'use strict';
(() => {
  const STILL = document.documentElement.classList.contains('still');
  const INK = '#071c14', DEEP = '#054d38', GREEN = ['#0fc79a', '#33f29e', '#a3f56a'], TAU = Math.PI * 2;
  const sections = [...document.querySelectorAll('[data-scene]')], names = sections.map(s => s.dataset.scene), words = sections.map(s => s.querySelector('.words'));
  const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v)), mix = (a, b, t) => a + (b - a) * t, soft = t => { t = clamp(t); return t * t * (3 - 2 * t); };
  const spring = (x = 0) => ({ x, v: 0, to(goal, k, c, dt) { this.v += (k * (goal - this.x) - c * this.v) * dt; this.x += this.v * dt; return this.x; } });
  const random = seed => { const x = Math.sin(seed * 127.1) * 43758.5453; return x - Math.floor(x); };
  matchMedia('(prefers-reduced-motion: reduce)').addEventListener('change', () => location.reload());

  /* ---------- Where the sound is: pointer, finger or arrow keys. By itself until somebody moves. ---------- */
  const S = { x: innerWidth / 2, y: innerHeight / 2, tx: innerWidth / 2, ty: innerHeight / 2, auto: true, left: 0, touch: false, pan: 0 };
  // h is the screen with a phone's address bar, whole the screen without it. Pictures use h, lines run through whole, so nothing jumps when the bar goes away.
  let w = 1, h = 1, whole = 1;
  const SWIPE = matchMedia('(pointer: coarse), (max-aspect-ratio: 1/1)'), ruler = document.createElement('div');
  ruler.style.cssText = 'position:absolute;visibility:hidden;pointer-events:none;width:0;height:100svh;padding-top:0'; document.body.append(ruler);
  const tallest = unit => { ruler.style.height = `100${unit}`; return Math.round(ruler.getBoundingClientRect().height) || innerHeight; };
  if (!STILL) {
    const go = e => { S.tx = e.clientX; S.ty = e.clientY; S.auto = false; S.left = 0; S.touch = e.pointerType === 'touch'; }, away = () => S.left = performance.now();
    // A finger that swipes to the next screen must not shake the air. It is the sound only when it rests, taps or moves across.
    let rest = 0, from = null; const lift = () => { clearTimeout(rest); from = null; };
    addEventListener('pointerdown', e => { if (e.pointerType !== 'touch') return go(e); lift(); from = e; rest = setTimeout(() => { if (from) go(from); from = null; }, 160); }, { passive: true });
    addEventListener('pointermove', e => {
      if (!from || e.pointerType !== 'touch') return go(e);
      const dx = Math.abs(e.clientX - from.clientX), dy = Math.abs(e.clientY - from.clientY);
      if (dx > 8 && dx > dy) { lift(); go(e); } else if (dy > 8) clearTimeout(rest);
    }, { passive: true });
    addEventListener('pointerup', e => { if (e.pointerType !== 'touch') return; if (from) go(from); lift(); away(); });
    addEventListener('pointercancel', () => { lift(); away(); });
    document.documentElement.addEventListener('pointerleave', away);
    addEventListener('keydown', e => {
      const d = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
      if (!d || e.altKey || e.metaKey || e.ctrlKey) return;
      e.preventDefault(); S.auto = false; S.left = 0; S.tx = clamp(S.tx + d * w * .08, 0, w);
    });
  }
  // A phone that can vibrate really touches the hand.
  const buzz = s => { if (S.touch && !S.left && s > .12 && navigator.vibrate) navigator.vibrate(Math.round(6 + s * 26)); };

  /* ---------- The pictures, drawn once and then read line by line. ---------- */
  let tall = false, pic = {}, em = 0, wrists = [], throat = {}, word = {}, full = {}, wire = {}, slots = {}, base = 0, face = {};
  function measure() {
    w = document.documentElement.clientWidth; h = tallest('svh'); whole = Math.max(h, tallest('lvh')); tall = w <= h;
    const gut = Math.max(20, w * .026);
    pic = { x: gut, y: h * (tall ? .13 : .1), w: w - 2 * gut, h: h * (tall ? .46 : .54), gut };
    // Boxes in the text that wait for a drawing.
    for (const name of ['ideas', 'shop', 'lab']) slots[name] = [...document.querySelectorAll(`.${name} .slot`)].map(el => { const b = el.closest('.words').getBoundingClientRect(), r = el.getBoundingClientRect(), s = { x: r.left - b.left, y: r.top - b.top, w: r.width, h: r.height }; return { ...s, cx: s.x + s.w / 2, cy: s.y + s.h / 2, r: Math.min(s.w, s.h) / 2 }; });
    // The portrait: from the top edge on a wide screen, under the name on a phone.
    const high = tall ? Math.min(h * .47, w * 1.02, words.at(-1).querySelector('h2').getBoundingClientRect().top - words.at(-1).getBoundingClientRect().top - h * .075 - 8) : Math.min(h * .87, w * .56), wide = high * .93;
    face = { y: tall ? h * .075 : 0, h: high, w: wide, x: tall ? (w - wide) / 2 : w - pic.gut - wide };
    base = slots.lab[0].y + slots.lab[0].h * .9;
  }
  const DRAW = {
    line(pen) {
      const text = tall ? ['Evolution', 'is slow.', 'We’re not', 'waiting.'] : ['Evolution is slow.', 'We’re not waiting.'], track = -.035;
      const wide = (s, f) => { pen.font = `700 ${f}px Geist`; return [...s].reduce((a, c) => a + pen.measureText(c).width + f * track, 0) - f * track; };
      em = Math.min(pic.w / Math.max(...text.map(s => wide(s, 100))) * 100, h * (tall ? .2 : .36));
      pen.font = `700 ${em}px Geist`;
      text.forEach((s, i) => { let x = pic.gut; const y = h * (tall ? .44 : .5) + em * .36 + (i - (text.length - 1) / 2) * em * .98; for (const c of s) { pen.fillText(c, x, y); x += pen.measureText(c).width + em * track; } });
    },
    what() {},
    // A simple person with open arms.
    sense(pen) {
      const span = Math.min(pic.w * .96, pic.h * 1.75), cx = w / 2, u = span / 100, top = pic.y + Math.max(0, (pic.h - 58 * u) / 2), shoulder = top + 25 * u, low = Math.min(shoulder + 30 * u, pic.y + pic.h + 4 * u);
      pen.lineCap = pen.lineJoin = 'round';
      pen.beginPath(); pen.ellipse(cx, top + 9.5 * u, 7 * u, 9 * u, 0, 0, TAU); pen.fill();
      pen.fillRect(cx - 3 * u, top + 15 * u, 6 * u, 9 * u);
      pen.beginPath(); pen.moveTo(cx - 13 * u, shoulder - 2 * u); pen.quadraticCurveTo(cx, shoulder - 6 * u, cx + 13 * u, shoulder - 2 * u); pen.lineTo(cx + 9.5 * u, low); pen.quadraticCurveTo(cx, low + 5 * u, cx - 9.5 * u, low); pen.fill();
      wrists = [-1, 1].map(k => {
        const at = (a, b) => [cx + k * a * u, shoulder + b * u];
        pen.lineWidth = 6.4 * u; pen.beginPath(); pen.moveTo(...at(12, 2)); pen.lineTo(...at(27, 3)); pen.stroke();
        pen.lineWidth = 5 * u; pen.beginPath(); pen.moveTo(...at(27, 3)); pen.lineTo(...at(42, 0)); pen.stroke();
        pen.beginPath(); pen.ellipse(...at(46.4, -1), 3.8 * u, 2.9 * u, -k * .2, 0, TAU); pen.fill();
        const [x, y] = at(40.5, .3); return { x, y, r: 3.1 * u };
      });
    },
    // A head from the side, and a word that comes out of it.
    act(pen) {
      const size = Math.min(pic.h * 1.04, pic.w * .56), x0 = tall ? pic.gut - size * .06 : w * .1, y0 = pic.y + (pic.h - size) / 2 + size * .02, p = (a, b) => [x0 + a * size, y0 + b * size];
      const c = (...n) => pen.bezierCurveTo(...p(n[0], n[1]), ...p(n[2], n[3]), ...p(n[4], n[5])), q = (...n) => pen.quadraticCurveTo(...p(n[0], n[1]), ...p(n[2], n[3])), l = (a, b) => pen.lineTo(...p(a, b));
      pen.beginPath(); pen.moveTo(...p(.2, 1)); c(.24, .86, .2, .75, .15, .63); c(.01, .4, .1, .03, .45, .03); c(.67, .03, .77, .17, .765, .31); q(.75, .36, .78, .4); q(.83, .47, .868, .515); q(.882, .55, .815, .558);
      q(.808, .575, .825, .588); q(.862, .61, .826, .632); q(.856, .655, .812, .68); q(.806, .695, .822, .715); q(.838, .8, .72, .808); q(.57, .8, .555, .87); q(.55, .94, .58, 1); pen.closePath(); pen.fill();
      const [tx, ty] = p(.5, .9); throat = { x: tx, y: ty, out: p(.6, .9)[0], r: size * .032 };
      const start = x0 + size * (tall ? .98 : 1.06), room = w - pic.gut - start; pen.font = '700 100px Geist';
      const f = Math.min(100 * room / pen.measureText('hello').width, size * .62); pen.font = `700 ${f}px Geist`;
      word = { x: start, w: pen.measureText('hello').width, y: y0 + size * .69 }; pen.fillText('hello', start, word.y);
    },
    remember() {}, cauta() {},
    // An apple and a heart. The magnet between them has no ink, only its field.
    ideas(pen) {
      const [apple, , heart] = slots.ideas; let r = apple.r * .8, x = apple.cx, y = apple.cy + r * .12, c = (a, b, d, e, f, g) => pen.bezierCurveTo(x + a * r, y + b * r, x + d * r, y + e * r, x + f * r, y + g * r);
      pen.beginPath(); pen.moveTo(x, y - .5 * r); c(.35, -.86, 1.02, -.7, .96, .02); c(.9, .62, .5, 1.05, .2, .96); c(.08, .92, -.08, .92, -.2, .96); c(-.5, 1.05, -.9, .62, -.96, .02); c(-1.02, -.7, -.35, -.86, 0, -.5); pen.fill();
      pen.lineWidth = r * .13; pen.lineCap = 'round'; pen.beginPath(); pen.moveTo(x, y - .52 * r); pen.quadraticCurveTo(x + .02 * r, y - .85 * r, x + .2 * r, y - 1.05 * r); pen.stroke();
      r = heart.r * .82; x = heart.cx; y = heart.cy; pen.beginPath(); pen.moveTo(x, y + .92 * r); c(-.5, .5, -1.05, .12, -1.02, -.36); c(-.98, -.92, -.28, -1.02, 0, -.46); c(.28, -1.02, .98, -.92, 1.02, -.36); c(1.05, .12, .5, .5, 0, .92); pen.fill();
    },
    shop() {},
    // The ground line of an empty chart.
    lab(pen) { const s = slots.lab[0]; pen.fillRect(s.x, base, s.w, Math.max(5, h * .008)); },
    promises() {},
    // The name of the person behind it.
    founder(pen) {
      if (tall) return;                                                  // a phone has room for the face only
      pen.font = '700 100px Geist'; const f = Math.min(100 * (face.x - pic.gut * 1.2) / pen.measureText('Chohan').width, pic.h * .55); pen.font = `700 ${f}px Geist`;
      ['Akash', 'Chohan'].forEach((s, i) => pen.fillText(s, pic.gut - f * .04, pic.y + pic.h / 2 + f * (.36 + (i - .5) * .92)));
    },
  };
  let pitch = 6, lines = [];
  function cut() {
    const pen = document.createElement('canvas').getContext('2d', { willReadFrequently: true });
    pen.canvas.width = w; pen.canvas.height = h; pitch = clamp(w / 230, 3.6, 8);
    const n = Math.ceil(w / pitch); lines = Array.from({ length: n }, (_, i) => ({ x: (i + .5) * pitch, runs: [], pairs: [] }));
    names.forEach((name, k) => {
      pen.clearRect(0, 0, w, h); DRAW[name]?.(pen); const ink = pen.getImageData(0, 0, w, h).data;
      for (const l of lines) {
        const col = Math.min(Math.round(l.x), w - 1), runs = []; let from = -1;
        for (let y = 0; y <= h; y++) { const on = y < h && ink[(y * w + col) * 4 + 3] > 120; if (on && from < 0) from = y; if (!on && from >= 0) { runs.push([from, y]); from = -1; } }
        l.runs[k] = runs;
      }
    });
    // Which thick part becomes which: in order from the top. A part without a partner closes in its own middle.
    for (const l of lines) for (let k = 0; k < names.length - 1; k++) {
      const a = l.runs[k], b = l.runs[k + 1];
      l.pairs[k] = Array.from({ length: Math.max(a.length, b.length) }, (_, i) => { const p = a[i], q = b[i], s = p || q, m = (s[0] + s[1]) / 2; return [...(p || [m, m]), ...(q || [m, m])]; });
    }
    // The full stop of screen 2 is the ring itself.
    const stop = document.querySelector('.stop'), box = stop.closest('.words').getBoundingClientRect(), r = stop.getBoundingClientRect(), size = parseFloat(getComputedStyle(stop).fontSize);
    full = { x: r.left - box.left + r.width * .5, y: r.bottom - box.top - (r.height - size) / 2 - size * .215, r: size * .13 };
    wire = { y: pic.y + pic.h * .5, r: Math.min(pic.h * .3, pic.w * .17) };
  }

  /* ---------- The portrait of screen 11: the same lines, thick where the picture is dark and thin where it is light. ---------- */
  const photo = document.querySelector('.face'), plate = document.createElement('canvas');
  function engrave() {
    if (!photo.naturalWidth) return;
    const dense = Math.min(2, devicePixelRatio || 1), step = Math.max(2.5, pitch / 2), n = Math.floor(face.w / step), rows = Math.round(face.h / 2), small = document.createElement('canvas'), eye = small.getContext('2d', { willReadFrequently: true });
    small.width = n; small.height = rows; eye.imageSmoothingQuality = 'high'; eye.fillStyle = '#fff'; eye.fillRect(0, 0, n, rows); eye.drawImage(photo, 0, 0, n, rows);
    const grey = eye.getImageData(0, 0, n, rows).data, pen = plate.getContext('2d'); plate.width = Math.ceil(n * step * dense); plate.height = Math.ceil(face.h * dense); pen.scale(dense, dense); pen.fillStyle = INK;
    for (let i = 0; i < n; i++) for (let j = 0; j < rows; j++) {
      const o = j / rows, dark = (1 - grey[(j * n + i) * 4] / 255) * soft((1 - o) / .16) * (tall ? soft(o / .24) : 1); if (dark < .012) continue;
      const thick = step * dark ** .85; pen.fillRect((i + .5) * step - thick / 2, j * 2, thick, 2.05);
    }
    Object.assign(face, { n, step, dense });
  }

  /* ---------- The thread of screen 5. ---------- */
  const BEADS = 33, beads = Array.from({ length: BEADS }, (_, i) => ({ u: i / (BEADS - 1), lx: random(i + 1), ly: random(i + 51), x: spring(), y: spring() }));
  let formed = 0;
  /* ---------- The signals of screen 6. ---------- */
  let signals = 9, busy = spring(9);
  const button = document.getElementById('more');
  button.addEventListener('click', () => { signals = signals >= 72 ? 9 : Math.min(72, signals + 9); button.textContent = signals >= 72 ? 'Start again' : 'Add signals'; if (STILL) stills(); });

  /* ---------- The ideas of screen 7, the places of screen 9 ---------- */
  const rot = spring(), hear = spring(innerWidth / 2); let beat = 0;
  const near = (s, wide = 1.5) => Math.exp(-(((S.x - s.cx) ** 2 + (S.y - s.cy) ** 2) / (s.r * wide) ** 2));
  const inside = (s, x, y) => x > s.x && x < s.x + s.w && y > s.y - s.h * .2 && y < s.y + s.h * 1.1;
  const thump = o => { o = ((o % 1) + 1) % 1; return Math.exp(-((o * 9 - .9) ** 2)) + .6 * Math.exp(-(((o - .24) * 9 - .9) ** 2)); };

  /* ---------- Time ---------- */
  const past = [], RATE = 120; let phase = 0, wait = 0, clock = 0, source = 0, felt = 0;
  const then = ago => past[clamp(Math.round(ago * RATE), 0, past.length - 1)];
  const edges = [0, 1].map(() => Array.from({ length: 9 }, () => spring()));
  const dot = { x: spring(), y: spring() }; let side = 1, say = 0, turn = 0;

  // at: 2.3 means 30% of the way from scene 2 to scene 3.
  function draw(air, at, dt, one) {
    const k = Math.min(Math.floor(at), names.length - 1), p = at - k, next = Math.min(k + 1, names.length - 1), t = clock;
    const has = name => { const i = names.indexOf(name); return i === k ? 1 - soft(p) : i === next ? soft(p) : 0; };
    const L = has('line'), W = has('what'), A = has('sense'), V = has('act'), M = has('remember'), C = has('cauta'), F = has('founder'), I = has('ideas'), Y = has('shop'), X = has('lab'), P = has('promises');
    const c = w * .95, far = Math.abs(S.pan);

    // The side of the sound in screen 3, with some patience in the middle so that it does not flicker.
    if (S.pan > .12) side = 1; else if (S.pan < -.12) side = 0;
    // Screen 9: the sound goes to the nearest of five places.
    const chart = slots.lab[0], spots = [0, 1, 2, 3, 4].map(i => chart.x + chart.w * (.1 + .2 * i)), spot = spots.reduce((a, b) => Math.abs(b - S.x) < Math.abs(a - S.x) ? b : a);
    if (one || !X) hear.x = X ? spot : S.x; else hear.to(spot, 90, 15, dt);
    // Screen 7: the food goes bad while the sound is near it, and the heart beats.
    const [apple, field, heart] = slots.ideas, love = near(heart), was = beat; if (one) rot.x = .75; else rot.to(near(apple) > .3 ? 1 : 0, 5, 4.4, dt);
    beat = one ? .1 : (beat + dt * 1.05) % 1; if (beat < was && I > .5) buzz(love * .8);
    const goal = mix(S.x, hear.x, X);
    if (one) source = mix(goal, side ? w : 0, A); else source += (mix(goal, side ? w * 1.02 : -w * .02, A) - source) * (1 - Math.exp(-dt * mix(40, 7, A)));

    // The sound: what it did in the last seconds is kept, because air further away gets the older news.
    const hz = mix(1.7 + 2.6 * (1 - S.y / h), 1.6, 1 - L - F);
    const now = { hz, right: mix(clamp(S.pan), .85, A), left: mix(clamp(-S.pan), .85, A) };
    if (one) { past.length = 0; for (let i = 0; i < 2 * RATE; i++) past.push({ ...now, p: 2 - i / RATE * hz * TAU }); }
    else for (wait += dt; wait > 0; wait -= 1 / RATE) { phase += hz * TAU / RATE; past.unshift({ ...now, p: phase }); if (past.length > 2 * RATE) past.pop(); }
    const strong = L + A * 1.05 + W * .12 + M * .1 + F * .55 + I * .1 + Y * .1 + X * .45;                       // screen 4 is silent: the air stands still

    air.clearRect(0, 0, w, whole);
    // Screen 4: the word appears where the voice has already been.
    if (V > 0) say = one ? 1.2 : S.auto ? (t * .3 % 1.7) * 1.15 : mix(say, clamp((S.x - w * .3) / (w * .5)) * 1.2, 1 - Math.exp(-dt * 7));
    const cx = w / 2, calmX = cx + wire.r, beatX = calmX + ((t * .42) % 1.25) * (w - calmX) / 1;

    for (let i = 0; i < lines.length; i++) {
      const l = lines[i], dx = l.x - source, dir = dx < 0 ? -1 : 1, d = Math.abs(dx), e = then(d / c), gain = (.16 + .84 * (dir > 0 ? e.right : e.left)) * strong;
      const fade = mix(1 / (1 + d / (w * .8)), Math.exp(-Math.max(0, d - w * .12) / (w * .16)), A), amp = .52 * gain * fade * c / (e.hz * TAU);
      let u = dir * (amp * Math.sin(e.p) * Math.min(1, d / (one ? 160 : 24)) + (L + F * .2) * (one ? 0 : Math.min(15, w * .018)) * Math.exp(-d / 48));
      let lit = Math.max(0, Math.cos(e.p)) ** 2 * gain * fade * 1.25;
      if (C > 0) {                                                       // screen 6: restless air on the left, one calm beat on the right
        const inL = clamp((cx - wire.r - l.x) / (w * .3)), b = Math.exp(-(((l.x - beatX) / (w * .035)) ** 2)) * (l.x > calmX ? 1 : 0);
        u += C * inL * Math.sin(t * (5 + random(i) * 9) + i * 2.4) * pitch * .1 * Math.sqrt(busy.x); lit = Math.max(lit, C * b * .9);
      }
      if (I > 0) { const o = Math.abs(l.x - heart.cx); if (o < heart.w * .5) lit = Math.max(lit, I * (tall ? .3 : .8) * (.25 + .75 * love) * thump(beat - o / (heart.w * 1.6)) * (1 - o / (heart.w * .5))); }
      const x = l.x + u; l.u = u;
      if (P > .98) continue;                                             // screen 10 is plain paper
      air.fillStyle = INK; air.globalAlpha = .13 * (1 - P); air.fillRect(x - .5, 0, 1, whole);
      if (lit > .02) { air.fillStyle = GREEN[1]; air.globalAlpha = clamp(lit); air.fillRect(x - pitch * .31, 0, pitch * .62, whole); }
      // The thick parts slide from one picture to the next, starting near the dot.
      const q = soft(p * 1.7 - .7 * Math.abs(l.x - dot.x.x) / w), pairs = l.pairs[Math.min(k, names.length - 2)], list = k === next ? l.runs[k] : pairs;
      if (!list || !list.length) continue;
      let thick = pitch * .82;
      if (V > 0 && l.x >= word.x - 2) { const s = clamp((say * (word.w + 60) - (l.x - word.x)) / 60); thick *= mix(1, soft(s), V); }
      if (thick < .3) continue;
      air.fillStyle = INK; air.globalAlpha = 1;
      for (const r of list) { const y0 = k === next ? r[0] : mix(r[0], r[2], q), y1 = k === next ? r[1] : mix(r[1], r[3], q); if (y1 - y0 < .5) continue;
        const my = (y0 + y1) / 2;
        if (I > 0 && inside(heart, l.x, my)) { const s = 1 + I * (.05 + .15 * love) * thump(beat); air.fillRect(heart.cx + (x - heart.cx) * s - thick * s / 2, heart.cy + (y0 - heart.cy) * s, thick * s, (y1 - y0) * s); }
        else if (I > 0 && inside(apple, l.x, my)) { const s = rot.x * I, slim = thick * mix(1, .12 + .6 * random(i), s), down = (y1 - y0) * s * .16 * random(i + 9); air.fillRect(x - slim / 2, y0 + down, slim, y1 - y0 - down); }
        else air.fillRect(x - thick / 2, y0, thick, y1 - y0); }
    }

    // Screen 1: the edge of the page is filled, line by line, when a squeeze arrives.
    const each = Math.max(w * .011, 6);
    edges.forEach((list, s) => {
      const e = then((s ? w - S.x : S.x) / c), g = (s ? e.right : e.left) * L, level = g ** 1.2 * (.45 + .55 * Math.max(0, Math.cos(e.p)));
      list.forEach((b, i) => { const goal = clamp(level * 10 - i), v = clamp(one ? goal : b.to(goal, 380, 28, dt), 0, 1.05), x = s ? w - each * (i + .5) : each * (i + .5); if (v > .01) { air.globalAlpha = 1; air.fillStyle = GREEN[Math.floor(i / 3)]; air.fillRect(x - each * v / 2, 0, each * v + .5, whole); } });
    });
    const news = then((L > .5 ? (S.pan < 0 ? S.x : w - S.x) : Math.abs(wrists[side].x - source)) / c), n = Math.floor(news.p / TAU), touched = Math.max(0, Math.cos(news.p)) ** 2;
    if (n !== felt) { felt = n; buzz(L * far + A * .7); }

    // Screen 4: the throat moves, and the movement runs along a line towards the word.
    if (V > .01) {
      air.globalAlpha = V; air.lineWidth = Math.max(3, throat.r * .55); air.lineCap = air.lineJoin = 'round'; air.strokeStyle = GREEN[0];
      const end = mix(throat.x, word.x + word.w, clamp(say) * V); air.beginPath();
      for (let x = throat.x; x <= end; x += 4) { const o = (x - throat.x) / (word.x + word.w - throat.x), a = throat.r * 1.5 * Math.exp(-o * 3.2) * Math.min(1, o * 14); const y = throat.y + a * (Math.sin(x * .11 - t * 13) + .5 * Math.sin(x * .047 + t * 9)); x === throat.x ? air.moveTo(x, y) : air.lineTo(x, y); }
      air.stroke();
    }

    // Screen 5: loose dots find each other. The thread follows the hand.
    formed = one ? 1 : clamp(formed + dt * (M > .6 ? (SWIPE.matches ? .95 : .5) : -1.2)); const f = soft(formed);
    let middle = null;
    if (M > .01) {
      const by = pic.y + pic.h * .5, lean = one || S.auto ? 0 : 1;
      beads.forEach((b, i) => {
        const hx = pic.gut + pic.w * (.04 + .92 * b.u), hy = by + pic.h * .2 * Math.sin(b.u * 7 + .4) * (.7 + .3 * Math.sin(t * .7 + b.u * 3));
        const lx = pic.gut + pic.w * b.lx + 12 * Math.sin(t * .6 + i), ly = pic.y + pic.h * b.ly + 12 * Math.cos(t * .5 + i * 1.7), late = soft(f * 1.8 - .8 * Math.abs(b.u - .5) * 2);
        let gx = mix(lx, hx, late), gy = mix(ly, hy, late);
        const pull = lean * late * Math.exp(-(((hx - S.x) / (w * .13)) ** 2)) * clamp(1.6 - Math.abs(S.y - by) / (h * .34)); gx += (S.x - hx) * pull * .35; gy += (S.y - hy) * pull * .92;
        if (one || !b.on) { b.x.x = gx; b.y.x = gy; b.x.v = b.y.v = 0; b.on = true; } else { b.x.to(gx, 90, 9, dt); b.y.to(gy, 90, 9, dt); }
      });
      const r = clamp(w * .0065, 4, 9); middle = beads[(BEADS - 1) / 2];
      air.lineCap = air.lineJoin = 'round'; air.lineWidth = r * 1.3 * f + .01; air.strokeStyle = GREEN[0]; air.globalAlpha = M * f;
      const half = Math.round(f * (BEADS - 1) / 2), a = (BEADS - 1) / 2 - half, z = (BEADS - 1) / 2 + half;
      if (z > a) { air.beginPath(); air.moveTo(beads[a].x.x, beads[a].y.x); for (let i = a + 1; i < z; i++) { const q = beads[i], s = beads[i + 1]; air.quadraticCurveTo(q.x.x, q.y.x, (q.x.x + s.x.x) / 2, (q.y.x + s.y.x) / 2); } air.lineTo(beads[z].x.x, beads[z].y.x); air.stroke(); }
      air.globalAlpha = M; beads.forEach((b, i) => { air.fillStyle = i % 3 === 0 ? DEEP : GREEN[i % 3 - 1]; air.beginPath(); air.arc(b.x.x, b.y.x, r * (1 + (i % 4) * .18), 0, TAU); air.fill(); });
    } else beads.forEach(b => b.on = false);

    // Screen 6: many signals go in, one goes out.
    if (one) busy.x = signals; else busy.to(signals, 60, 12, dt);
    if (C > .01) {
      const cy = wire.y; air.lineCap = air.lineJoin = 'round';
      for (let i = 0; i < Math.ceil(busy.x); i++) {
        const y0 = pic.y + pic.h * ((i * .618 + .08) % 1), f1 = 3 + random(i + 9) * 9, sp = 3 + random(i + 77) * 7, a = pic.h * (.02 + .05 * random(i + 33)), end = (cx - wire.r * .98) * soft(C * 1.3 - .3 * random(i));
        air.globalAlpha = C * clamp(busy.x - i) * (i % 4 ? .5 : 1); air.strokeStyle = i % 4 ? '#0d3a2d' : GREEN[i % 3]; air.lineWidth = i % 4 ? 1.3 : 2.4; air.beginPath();
        for (let s = 0; s <= 110; s++) { const o = s / 110, x = o * end, full = x / (cx - wire.r), y = mix(y0, cy + (y0 - cy) * .12, soft(full)) + a * (1 - full) * (Math.sin(o * f1 * 5 + i - t * sp) + .6 * Math.sin(o * f1 * 11 - t * sp * 1.7)); s ? air.lineTo(x, y) : air.moveTo(x, y); }
        air.stroke();
      }
      const from = cx + wire.r * .98, long = (w - from) * soft(C * 1.5 - .5); air.globalAlpha = C; air.strokeStyle = GREEN[0]; air.lineWidth = Math.max(4, wire.r * .05); air.beginPath();
      for (let x = 0; x <= long; x += 5) { const y = cy - wire.r * .55 * Math.exp(-(((from + x - beatX) / (w * .028)) ** 2)) * Math.min(1, x / 40); x ? air.lineTo(from + x, y) : air.moveTo(from, y); }
      air.stroke();
    }

    // Screen 11: the portrait grows line by line and moves with the air around it.
    if (F > .01 && face.n) for (let i = 0; i < face.n; i++) {
      const x = face.x + (i + .5) * face.step, at = clamp(x / pitch - .5, 0, lines.length - 1), a = lines[Math.floor(at)], b = lines[Math.min(Math.ceil(at), lines.length - 1)], s = soft(F * 1.6 - .6 * i / face.n), wide = face.step * s;
      if (wide > .1) { air.globalAlpha = 1; air.drawImage(plate, i * face.step * face.dense, 0, face.step * face.dense, plate.height, x + mix(a.u, b.u, at % 1) - wide / 2, face.y, wide, face.h); }
    }
    if (I > .01) ideas(air, I, t, apple, field);
    if (Y > .01) shop(air, Y, t);
    // Screen 9: five empty places for results. All the same height, because nothing is measured yet.
    if (X > .01) {
      air.globalAlpha = X; air.strokeStyle = INK; air.lineWidth = 1.6; air.setLineDash([5, 6]); const wide = chart.w * .1, high = chart.h * .52 * soft(X);
      spots.forEach(x => { air.fillStyle = '#fff'; air.fillRect(x - wide / 2, base - high, wide, high); air.strokeRect(x - wide / 2, base - high, wide, high); }); air.setLineDash([]);
    }

    // The ring. It has a place and a size in every scene and always travels between them.
    const big = clamp(w * .042, 32, 66), places = {
      line: () => [S.x, S.y, big], what: () => [full.x, full.y, full.r * (1 + .12 * Math.sin(t * 2.2))], sense: () => [wrists[side].x, wrists[side].y, wrists[side].r * (1.5 + .7 * touched)],
      act: () => [throat.x, throat.y, throat.r * (1.5 + .25 * Math.sin(t * 11) * (S.auto ? 1 : .6))], remember: () => middle ? [middle.x.x, middle.y.x, big * .7] : [w / 2, pic.y + pic.h / 2, big * .7], cauta: () => [cx, wire.y, wire.r], founder: () => [S.x, S.y, big],
      ideas: () => [S.x, S.y, big * .8], shop: () => [slots.shop[0].cx, slots.shop[0].cy, slots.shop[0].r * .92], lab: () => [hear.x, base - Math.min(big, chart.w * .045) * 1.15, Math.min(big, chart.w * .045)], promises: () => [w - pic.gut - 16, tall ? 34 : 30 + w * .008, 16],
    };
    const a = places[names[k]](), b = places[names[next]](), q = soft(p), gx = mix(a[0], b[0], q), gy = mix(a[1], b[1], q), size = mix(a[2], b[2], q);
    // On a moving target (the sound, the full stop) it sits exactly; between the two wrists it swings.
    if (one || A < .5) { dot.x.x = one || !A ? gx : mix(dot.x.x, gx, 1 - Math.exp(-dt * 14)); dot.y.x = one || !A ? gy : mix(dot.y.x, gy, 1 - Math.exp(-dt * 14)); dot.x.v = dot.y.v = 0; } else { dot.x.to(gx, 70, 13, dt); dot.y.to(gy, 70, 13, dt); }
    const work = Math.sqrt(busy.x / 9); turn += dt * (.35 + .3 * work) * (1 - P);
    ring(air, dot.x.x, dot.y.x, size, .1 + .035 * work * C + .05 * L * far, L * (.1 + .14 * far) * Math.sin(past[0].p));
    air.globalAlpha = 1;
  }

  // Screen 7: the smell that rises from the food, and small needles that all point along the field of the ring.
  function ideas(air, I, t, apple, field) {
    air.lineCap = air.lineJoin = 'round';
    for (let n = -1; n < 2; n++) {
      air.globalAlpha = I * clamp(.12 + rot.x); air.strokeStyle = GREEN[n + 1]; air.lineWidth = Math.max(3, apple.r * .05); air.beginPath();
      const from = apple.cy - apple.r * .62, long = apple.r * (.25 + .62 * clamp(rot.x));
      for (let i = 0; i <= 24; i++) { const o = i / 24, x = apple.cx + n * apple.r * .42 + Math.sin(o * 7 - t * 3 + n) * apple.r * .09 * (.3 + o) * (.12 + clamp(rot.x)), y = from - o * long; i ? air.lineTo(x, y) : air.moveTo(x, y); }
      air.stroke();
    }
    const gap = clamp(field.r / 4.2, 15, 46), nx = Math.floor(field.w * .46 / gap), ny = Math.floor(field.h * .46 / gap), m = -Math.PI / 2 + Math.sin(t * .5) * .5, long = gap * .36;
    for (let i = -nx; i <= nx; i++) for (let j = -ny; j <= ny; j++) {
      const x = field.cx + i * gap, y = field.cy + j * gap, dx = x - S.x, dy = y - S.y, d = Math.hypot(dx, dy) || 1, dot = 3 * (Math.cos(m) * dx + Math.sin(m) * dy) / d, a = Math.atan2(dot * dy / d - Math.sin(m), dot * dx / d - Math.cos(m)), s = clamp(field.r * 1.1 / d, .3, 1), cx = Math.cos(a) * long, cy = Math.sin(a) * long;
      air.globalAlpha = I * (.35 + .65 * s); air.lineWidth = gap * (.1 + .1 * s);
      air.strokeStyle = INK; air.beginPath(); air.moveTo(x - cx, y - cy); air.lineTo(x, y); air.stroke();
      air.strokeStyle = GREEN[0]; air.beginPath(); air.moveTo(x, y); air.lineTo(x + cx, y + cy); air.stroke();
    }
  }

  // Screen 8: a desk microphone that hears from which side the sound comes, a pendant that swings, one app that becomes two.
  function shop(air, Y, t) {
    const [, ear, pendant, twin] = slots.shop, box = (x, y, wide, high, r) => { air.beginPath(); air.roundRect(x, y, wide, high, r); };
    air.globalAlpha = Y; air.lineCap = air.lineJoin = 'round';
    { const { cx, cy, r } = ear, wide = Math.min(ear.w * .96, r * 2.8), high = r * .62; air.lineWidth = r * .1; air.strokeStyle = INK; air.fillStyle = '#fff'; box(cx - wide / 2, cy - high / 2, wide, high, high / 2); air.fill(); air.stroke();
      for (let i = 0; i < 4; i++) { const on = Math.max(0, Math.sin(t * 4 - (S.pan < 0 ? i : 3 - i) * .8)) ** 2; air.fillStyle = INK; air.beginPath(); air.arc(cx + (i - 1.5) * wide * .21, cy, r * .11, 0, TAU); air.fill(); air.globalAlpha = Y * on; air.fillStyle = GREEN[1]; air.beginPath(); air.arc(cx + (i - 1.5) * wide * .21, cy, r * .19, 0, TAU); air.fill(); air.globalAlpha = Y; } }
    { const { cx, y, r } = pendant, a = Math.sin(t * 1.7) * .16 + S.pan * .12, long = r * 1.25, x = cx + Math.sin(a) * long, py = y + Math.cos(a) * long; air.lineWidth = r * .05; air.strokeStyle = INK; air.beginPath(); air.moveTo(cx - r * .55, y - r * .1); air.lineTo(x, py - r * .5); air.lineTo(cx + r * .55, y - r * .1); air.stroke();
      air.fillStyle = INK; air.beginPath(); air.arc(x, py, r * .56, 0, TAU); air.fill(); air.lineWidth = r * .1; air.strokeStyle = GREEN[1]; air.beginPath(); air.arc(x, py, r * (.3 + .04 * Math.sin(t * 2.4)), 0, TAU); air.stroke(); }
    { const { cx, cy, r } = twin, off = r * (.2 + .32 * soft(.5 + .5 * Math.sin(t * 1.3))), s = r * .98; [[1, GREEN[1]], [-1, INK]].forEach(([k, color]) => { air.fillStyle = color; box(cx + k * off - s / 2, cy + k * off * .45 - s / 2, s, s, s * .26); air.fill(); }); }
  }

  // Cauta's ring: three woven threads. When it is small its threads are thicker, so that it stays readable.
  function ring(air, x, y, r, deep, squash) {
    const heavy = 1 + 1.3 * clamp((44 - r) / 34);
    air.save(); air.translate(x, y); air.scale(1 + squash, 1 - squash / 2); air.globalAlpha = 1; air.lineJoin = 'round';
    [[0, 1, .17], [1.9, -1, .135], [3.9, 1, .06]].forEach(([ph, way, thick], n) => {
      const radius = r * .86, width = r * thick * heavy;
      const paint = air.createLinearGradient(-r, -r, r, r); (n === 0 ? [GREEN[1], GREEN[0]] : n === 1 ? [GREEN[2], GREEN[1]] : [DEEP, DEEP]).forEach((color, i) => paint.addColorStop(i, color));
      air.strokeStyle = paint; air.lineWidth = width; air.beginPath();
      for (let i = 0; i < 96; i++) { const a = i / 96 * TAU, sway = .6 + .4 * Math.cos(a - ph + turn * .8), rr = radius * (1 + deep * Math.sin(3 * a + ph + turn * 2 * way) * sway); i ? air.lineTo(rr * Math.cos(a), rr * Math.sin(a)) : air.moveTo(rr, 0); }
      air.closePath(); air.stroke();
    });
    air.restore();
  }

  /* ---------- Scrolling ---------- */
  const sign = document.querySelector('.name');
  let tops = [];
  const place = () => {                                                   // which scene the reader is in
    const y = scrollY, hold = i => tops[i].height - h; let i = tops.length - 1;
    while (i > 0 && y < tops[i].top) i--;
    if (i === tops.length - 1) return i;
    return i + clamp((y - tops[i].top - hold(i)) / h);
  };
  const paper = (canvas) => { const dense = Math.min(2, devicePixelRatio || 1), air = canvas.getContext('2d'); canvas.width = w * dense; canvas.height = whole * dense; if (!STILL) canvas.style.height = `${whole}px`; air.setTransform(dense, 0, 0, dense, 0, 0); return air; };

  function stills() {                                                     // reduced motion: one still picture for each scene
    sections.forEach((s, i) => {
      let canvas = s.querySelector('canvas'); if (!canvas) { canvas = document.createElement('canvas'); canvas.setAttribute('aria-hidden', 'true'); s.prepend(canvas); }
      S.x = w * .84; S.y = h * .5; S.pan = .68; clock = 1.35; turn = .8; draw(paper(canvas), i, 1 / 60, true);
    });
  }

  Promise.allSettled([document.fonts.load('700 100px Geist'), photo.decode()]).then(() => {
    let air, last = performance.now(), before = 0;
    const size = () => {
      if (before && document.documentElement.clientWidth === w && tallest('svh') === h) return;   // only a phone's address bar came or went
      const fx = S.tx / w, fy = S.ty / h, first = !before; before = innerWidth; measure(); cut(); engrave();
      tops = sections.map(s => ({ top: s.offsetTop, height: s.offsetHeight }));
      if (STILL) return stills();
      if (!first) { S.tx = S.x = fx * w; S.ty = S.y = fy * h; } air = paper(document.getElementById('air'));
    };
    size(); addEventListener('resize', size); if (STILL) return;
    source = S.x; let shown = place();
    const loop = time => {
      const dt = clamp((time - last) / 1000, .001, .034); last = time; clock += dt;
      if (S.left && time - S.left > 2500) { S.auto = true; S.left = 0; }
      if (S.auto) { S.tx = w * (.5 + .44 * Math.sin(clock * .62 + .5)); S.ty = h * (.5 + .1 * Math.sin(clock * .9)); if (tall && names[Math.round(place())] === 'ideas') { S.ty = h * (.42 + .28 * Math.sin(clock * .7)); S.tx = w * (.26 + .1 * Math.sin(clock)); } if (tall && names[Math.round(place())] === 'founder') { S.tx = w * (.8 + .07 * Math.sin(clock * .8)); S.ty = h * (.85 + .02 * Math.sin(clock * .9)); } }   // on a phone it stays off the words
      const e = 1 - Math.exp(-dt * (S.auto ? 3 : 16)); S.x += (S.tx - S.x) * e; S.y += (S.ty - S.y) * e; S.pan = clamp(S.x / w * 2 - 1, -1, 1);
      const at = place(), swipe = SWIPE.matches;
      shown = swipe && Math.abs(at - shown) < 1.6 ? shown + (at - shown) * (1 - Math.exp(-dt * 16)) : at; if (Math.abs(at - shown) < .002) shown = at;   // the picture follows the finger softly
      draw(air, shown, dt, false);
      const plain = names.indexOf('promises'), seen = clamp(Math.abs(at - plain) * 2.5 - .6); if (sign.o !== seen) { sign.style.opacity = sign.o = seen; }   // the name leaves room for the list
      const out = p => swipe ? 1 - soft((p - .18) / .42) : 1 - soft(p * 3.2), come = p => swipe ? soft((p - .25) / .4) : soft(p * 3.2 - 2.2);
      words.forEach((el, i) => { const o = i === Math.floor(at) ? out(at % 1) : i === Math.floor(at) + 1 ? come(at % 1) : 0; if (el.o !== o) { el.style.opacity = o; el.o = o; } });
      requestAnimationFrame(loop);
    };
    requestAnimationFrame(loop);
  });
})();
