// What an answer can draw in the chat, in Cauta's own look. A model writes a block that begins with ```chart and holds
// one JSON object; the iPhone app draws the same block (phone/Cauta/Charts.swift). The rules for the models are SHOWING
// in core/backends.
//   line, bar, donut:  { kind, title, unit, x: ["Jan", ...], series: [{ name, y: [1, ...] }] }
//   stats:             { kind, title, items: [{ name, value, note }] }
//   steps:             { kind, title, items: [{ name, text, when }] }
//   map:               { kind, title, center, items: [{ name, text }] }   one thing and what belongs to it
//   try:               { kind, title, inputs: [{ id, name, unit, from, to, value }], output: { name, unit, formula } }
//   quiz:              { kind, title, items: [{ name, text }] }           a question; a tap shows the answer
"use strict";

const charts = {};
{
  const MOST = 4; // colours that everybody can tell apart, also colour-blind readers
  const make = (name, className = "", words = "") => { const made = document.createElement(name); if (className) made.className = className; if (words !== "") made.textContent = words; return made; };
  const svg = (name, looks = {}) => { const made = document.createElementNS("http://www.w3.org/2000/svg", name); for (const [key, value] of Object.entries(looks)) made.setAttribute(key, value); return made; };
  const number = value => typeof value === "number" ? value : value === null || value === "" || value === undefined ? NaN : Number(String(value).replace(/[^\d.eE+-]/g, "") || NaN);
  const words = value => String(value ?? "").slice(0, 400);
  const tell = (value, unit = "") => {
    if (!Number.isFinite(value)) return "–";
    const said = Math.abs(value) >= 1e6 ? value.toLocaleString("en", { notation: "compact", maximumFractionDigits: 1 }) : value.toLocaleString("en", { maximumFractionDigits: Math.abs(value) < 10 ? 2 : Math.abs(value) < 1000 ? 1 : 0 });
    return /^[€$£¥₹]/.test(unit) ? `${unit}${said}` : unit === "%" ? `${said}%` : unit ? `${said} ${unit}` : said;
  };

  charts.read = text => {
    const wish = JSON.parse(text);
    const drawn = { kind: wish.kind, title: words(wish.title), unit: words(wish.unit).trim(), note: words(wish.note), center: words(wish.center) };
    if (["stats", "steps", "map", "quiz"].includes(wish.kind)) {
      drawn.items = wish.items.slice(0, 40).map(item => ({ name: words(item.name), value: words(item.value), note: words(item.note), text: words(item.text), when: words(item.when) }));
      if (!drawn.items.length) throw new Error("empty");
      return drawn;
    }
    if (wish.kind === "try") {
      drawn.inputs = wish.inputs.slice(0, 4).map(one => ({ id: words(one.id), name: words(one.name), unit: words(one.unit).trim(), from: number(one.from), to: number(one.to), value: number(one.value) }));
      drawn.output = { name: words(wish.output.name), unit: words(wish.output.unit).trim(), work: charts.formula(words(wish.output.formula), drawn.inputs.map(one => one.id)) };
      if (!drawn.inputs.length || drawn.inputs.some(one => !(one.from < one.to) || !Number.isFinite(one.value))) throw new Error("not whole");
      drawn.output.work(Object.fromEntries(drawn.inputs.map(one => [one.id, one.value])));
      return drawn;
    }
    if (!["line", "bar", "donut"].includes(wish.kind)) throw new Error("unknown kind");
    drawn.x = wish.x.slice(0, 400).map(words);
    drawn.series = wish.series.map(one => ({ name: words(one.name), y: drawn.x.map((_, i) => number(one.y[i])) }));
    if (!drawn.x.length || !drawn.series.some(one => one.y.some(Number.isFinite))) throw new Error("empty");
    return drawn;
  };

  // done: the whole block has arrived. Before that, a calm place holder stands where it will be.
  charts.draw = (text, done) => {
    let wish;
    try { wish = charts.read(text); } catch { return done ? null : make("div", "chart coming", "Drawing"); }
    const frame = make("figure", `chart draws-${wish.kind}`);
    frame.dataset.chart = text.trim(); // so an answer that grows does not draw it again and again
    if (wish.title) frame.append(make("figcaption", "", wish.title));
    if (wish.series?.length > 1 && wish.kind !== "donut") {
      const legend = make("div", "legend");
      wish.series.slice(0, MOST).forEach((one, i) => { const name = make("span", "", one.name); name.style.setProperty("--colour", `var(--data-${i + 1})`); legend.append(name); });
      frame.append(legend);
    }
    ({ line, bar, donut, stats, steps, map, quiz, try: play })[wish.kind](frame, wish);
    if (wish.note) frame.append(make("small", "", wish.note));
    if (wish.series) frame.append(table(wish));
    return frame;
  };

  function table({ x, series, unit }) {
    const more = make("details", "numbers"), sheet = make("table"), row = cells => { const made = make("tr"); made.append(...cells); return made; };
    sheet.append(row([make("th"), ...series.map(one => make("th", "", one.name || "Value"))]));
    x.forEach((name, i) => sheet.append(row([make("th", "", name), ...series.map(one => make("td", "", tell(one.y[i], unit)))])));
    more.append(make("summary", "", "Numbers"), sheet);
    return more;
  }

  function bar(frame, { x, series, unit }) { // lying bars: long names always fit
    const shown = series.slice(0, MOST), all = shown.flatMap(one => one.y).filter(Number.isFinite);
    const low = Math.min(0, ...all), high = Math.max(0, ...all), wide = high - low || 1, plot = make("div", "bars");
    x.slice(0, 30).forEach((name, i) => {
      const group = make("div", "group");
      group.append(make("b", "", name));
      shown.forEach((one, k) => {
        const line = make("div", "one"), track = make("i"), value = one.y[i];
        track.style.setProperty("--from", `${(Math.min(0, value || 0) - low) / wide * 100}%`);
        track.style.setProperty("--long", `${Math.abs(value || 0) / wide * 100}%`);
        track.style.setProperty("--colour", `var(--data-${k + 1})`);
        line.append(track, make("span", "", tell(value, unit)));
        line.title = [one.name, name, tell(value, unit)].filter(Boolean).join(" · ");
        group.append(line);
      });
      plot.append(group);
    });
    frame.append(plot);
  }

  function donut(frame, { x, series, unit }) {
    let parts = x.map((name, i) => ({ name, value: Math.max(0, series[0].y[i] || 0) })).filter(part => part.value).sort((a, b) => b.value - a.value);
    if (parts.length > MOST) parts = [...parts.slice(0, MOST - 1), { name: "Other", value: parts.slice(MOST - 1).reduce((sum, part) => sum + part.value, 0) }];
    const total = parts.reduce((sum, part) => sum + part.value, 0) || 1, box = make("div", "shares"), picture = svg("svg", { viewBox: "0 0 120 120", "aria-hidden": true }), legend = make("dl");
    let from = 0;
    parts.forEach((part, i) => {
      const share = part.value / total, gap = parts.length > 1 ? .8 : 0;
      picture.append(svg("circle", { cx: 60, cy: 60, r: 48, pathLength: 100, "stroke-dasharray": `${Math.max(.4, share * 100 - gap)} 100`, "stroke-dashoffset": -from, style: `stroke: var(--data-${i + 1})` }));
      from += share * 100;
      const name = make("dt", "", part.name);
      name.style.setProperty("--colour", `var(--data-${i + 1})`);
      const percent = `${Math.round(share * 100)}%`;
      legend.append(name, make("dd", "", unit && unit !== "%" ? `${percent} · ${tell(part.value, unit)}` : percent));
    });
    box.append(picture, legend);
    frame.append(box);
  }

  function stats(frame, { items }) {
    const row = make("div", "tiles");
    for (const item of items.slice(0, 8)) { const tile = make("div"); tile.append(make("span", "", item.name), make("strong", "", item.value)); if (item.note) tile.append(make("small", "", item.note)); row.append(tile); }
    frame.append(row);
  }

  function steps(frame, { items }) {
    const list = make("ol");
    for (const item of items) { const step = make("li"); if (item.when) step.append(make("time", "", item.when)); step.append(make("b", "", item.name)); if (item.text) step.append(make("p", "", item.text)); list.append(step); }
    frame.append(list);
  }

  function map(frame, { center, items }) {
    const parts = make("div", "parts");
    for (const item of items.slice(0, 8)) { const part = make("div"); part.append(make("b", "", item.name)); if (item.text) part.append(make("p", "", item.text)); parts.append(part); }
    frame.append(make("strong", "center", center), parts);
  }

  function quiz(frame, { items }) {
    for (const item of items.slice(0, 8)) { const card = make("details", "ask"); card.append(make("summary", "", item.name), make("p", "", item.text)); frame.append(card); }
  }

  // A formula from a model is read here, never run as a program: numbers, the inputs' names, + - * / ^ ( ) and a few functions.
  const FUNCTIONS = { sqrt: Math.sqrt, exp: Math.exp, log: Math.log, sin: Math.sin, cos: Math.cos, min: Math.min, max: Math.max, abs: Math.abs };
  charts.formula = (text, names) => {
    const parts = text.match(/\d+\.?\d*(?:e[+-]?\d+)?|\.\d+|[a-z_]\w*|[-+*/^(),]|\S/gi) ?? [];
    let at = 0;
    const next = sign => parts[at] === sign && ++at, must = sign => { if (!next(sign)) throw new Error("formula"); };
    const chain = (deeper, signs) => () => {
      let left = deeper();
      while (signs[parts[at]]) { const work = signs[parts[at++]], a = left, b = deeper(); left = now => work(a(now), b(now)); }
      return left;
    };
    const atom = () => {
      const part = parts[at++] ?? "";
      if (part === "(") { const inside = sum(); must(")"); return inside; }
      if (/^[\d.]/.test(part)) { const value = Number(part); return () => value; }
      if (names.includes(part)) return now => now[part];
      if (part === "pi") return () => Math.PI;
      if (Object.hasOwn(FUNCTIONS, part)) { must("("); const all = [sum()]; while (next(",")) all.push(sum()); must(")"); return now => FUNCTIONS[part](...all.map(one => one(now))); }
      throw new Error("formula");
    };
    const power = () => { const base = atom(); if (!next("^")) return base; const by = signed(); return now => base(now) ** by(now); };
    const signed = () => { if (next("-")) { const it = signed(); return now => -it(now); } next("+"); return power(); };
    const product = chain(signed, { "*": (a, b) => a * b, "/": (a, b) => a / b }), sum = chain(product, { "+": (a, b) => a + b, "-": (a, b) => a - b });
    const whole = sum();
    if (at !== parts.length) throw new Error("formula");
    return whole;
  };

  // Move a slider and see at once what it changes. The curve shows the whole way of the slider you touched last.
  function play(frame, { inputs, output }) {
    const now = Object.fromEntries(inputs.map(one => [one.id, one.value])), big = make("output", "result"), sliders = make("div", "sliders");
    const picture = svg("svg", { viewBox: "0 0 600 150", preserveAspectRatio: "none", "aria-hidden": true }), wash = svg("path", { class: "wash" }), curve = svg("path", { class: "curve" }), dot = make("i", "dot"), plot = make("div", "field");
    let moved = inputs[0];
    const show = () => {
      const { id, from, to, name } = moved, ys = Array.from({ length: 81 }, (_, i) => output.work({ ...now, [id]: from + (to - from) * i / 80 }));
      const real = ys.filter(Number.isFinite), here = output.work(now), low = Math.min(0, ...real), high = Math.max(...real, 1e-9), up = y => 140 - (y - low) / (high - low || 1) * 128;
      const path = ys.map((y, i) => `${i ? "L" : "M"}${(i * 7.5).toFixed(1)} ${up(Number.isFinite(y) ? y : high).toFixed(1)}`).join("");
      curve.setAttribute("d", path); wash.setAttribute("d", `${path}L600 150L0 150Z`);
      dot.style.left = `${(now[id] - from) / (to - from) * 100}%`; dot.style.top = `${up(Number.isFinite(here) ? here : high) / 1.5}%`;
      big.replaceChildren(make("span", "", output.name), make("strong", "", tell(here, output.unit)), make("small", "", `while you move “${name}”`));
    };
    for (const one of inputs) {
      const row = make("label"), slider = make("input"), value = make("b"), top = make("span"), step = (one.to - one.from) / 200;
      Object.assign(slider, { type: "range", min: one.from, max: one.to, step: step >= 1 && Number.isInteger(one.from) && Number.isInteger(one.to) ? Math.max(1, Math.round(step)) : step, value: one.value });
      const say = () => { value.textContent = tell(now[one.id], one.unit); };
      slider.addEventListener("input", () => { now[one.id] = Number(slider.value); moved = one; say(); show(); });
      top.append(one.name, value); row.append(top, slider); sliders.append(row); say();
    }
    picture.append(wash, curve); plot.append(picture, dot); frame.append(big, plot, sliders);
    show();
  }

  // Round steps for the scale: 1, 2 or 5 times a power of ten.
  function scale(low, high) {
    const rough = (high - low || Math.abs(high) || 1) / 4, power = 10 ** Math.floor(Math.log10(rough)), step = [1, 2, 5, 10].find(by => by * power >= rough) * power;
    const from = Math.floor(low / step) * step, marks = [];
    for (let at = from; at <= high + step * .999; at += step) marks.push(Number(at.toPrecision(10)));
    return marks;
  }

  function line(frame, wish) {
    const plot = make("div", "plot"), tip = make("div", "tip");
    tip.hidden = true;
    plot.append(tip);
    frame.append(plot);
    new ResizeObserver(([{ contentRect }]) => contentRect.width && plotLine(plot, tip, wish, Math.round(contentRect.width))).observe(plot); // real pixels, so the letters keep their size
  }
  function plotLine(plot, tip, { x, series, unit }, wide) {
    const shown = series.slice(0, MOST), high = 220, all = shown.flatMap(one => one.y).filter(Number.isFinite), low = Math.min(...all), top = Math.max(...all);
    const marks = scale(low > 0 && low < top * .6 ? 0 : low, top), picture = svg("svg", { width: wide, height: high, role: "img" }), axis = marks.map(mark => tell(mark, /^[€$£¥₹%]/.test(unit) ? unit : ""));
    const left = Math.max(...axis.map(mark => mark.length)) * 7.4 + 12, right = 14, bottom = 26, above = 12;
    const at = i => left + (x.length > 1 ? i / (x.length - 1) : .5) * (wide - left - right), up = value => above + (marks.at(-1) - value) / (marks.at(-1) - marks[0] || 1) * (high - above - bottom);
    marks.forEach((mark, i) => { picture.append(svg("line", { class: "grid", x1: left, x2: wide - right, y1: up(mark), y2: up(mark) })); const name = svg("text", { x: left - 8, y: up(mark) + 4, "text-anchor": "end" }); name.textContent = axis[i]; picture.append(name); });
    const longest = Math.max(...x.map(name => name.length)) * 7 + 18, every = Math.max(1, Math.ceil(x.length / Math.max(1, Math.floor((wide - left - right) / longest))));
    x.forEach((name, i) => { // the last one always, and no two on top of each other
      if (i % every || (x.length - 1 - i < every && i !== x.length - 1 && i !== 0)) { if (i !== x.length - 1) return; }
      const words = svg("text", { x: at(i), y: high - 6, "text-anchor": x.length === 1 ? "middle" : i === 0 ? "start" : i === x.length - 1 ? "end" : "middle" }); words.textContent = name; picture.append(words);
    });
    shown.forEach((one, k) => {
      const points = one.y.map((value, i) => [at(i), up(value), value]), colour = `var(--data-${k + 1})`;
      let path = "", open = false;
      for (const [px, py, value] of points) { if (Number.isFinite(value)) { path += `${open ? "L" : "M"}${px.toFixed(1)} ${py.toFixed(1)}`; open = true; } else open = false; }
      if (shown.length === 1 && points.every(point => Number.isFinite(point[2]))) picture.append(svg("path", { d: `${path}L${at(x.length - 1)} ${high - bottom}L${left} ${high - bottom}Z`, class: "wash", style: `fill: ${colour}` }));
      picture.append(svg("path", { d: path, class: "curve", pathLength: 1, style: `stroke: ${colour}` }));
      const last = points.findLast(point => Number.isFinite(point[2]));
      picture.append(svg("circle", { cx: last[0], cy: last[1], r: 4.5, style: `fill: ${colour}` }));
    });
    const cross = svg("line", { class: "cross", y1: above, y2: high - bottom, visibility: "hidden" });
    picture.append(cross);
    picture.setAttribute("aria-label", shown.map(one => `${one.name}: from ${tell(one.y[0], unit)} to ${tell(one.y.at(-1), unit)}`).join("; "));
    picture.addEventListener("pointermove", event => {
      const i = Math.max(0, Math.min(x.length - 1, Math.round((event.offsetX - left) / (wide - left - right) * (x.length - 1))));
      cross.setAttribute("x1", at(i)); cross.setAttribute("x2", at(i)); cross.setAttribute("visibility", "visible");
      tip.replaceChildren(make("b", "", x[i]), ...shown.map((one, k) => { const row = make("span", "", `${one.name ? `${one.name}  ` : ""}${tell(one.y[i], unit)}`); row.style.setProperty("--colour", `var(--data-${k + 1})`); return row; }));
      tip.hidden = false;
      tip.style.left = `${Math.min(wide - tip.offsetWidth - 4, Math.max(4, at(i) + (at(i) > wide / 2 ? -tip.offsetWidth - 12 : 12)))}px`;
    });
    picture.addEventListener("pointerleave", () => { tip.hidden = true; cross.setAttribute("visibility", "hidden"); });
    plot.querySelector("svg")?.remove();
    plot.prepend(picture);
  }
}
