// Everything shown is built with textContent, so text from you or Claude can never run as code.
"use strict";

let apart = null; // the small window on top of other apps, while it is open
const inApp = window.webkit?.messageHandlers?.cauta; // this page is the Mac app's window, not a browser tab
const byId = id => document.getElementById(id) ?? apart?.document.getElementById(id);
const make = (tag, className = "", text = "") => {
  const element = document.createElement(tag);
  element.className = className;
  element.textContent = text;
  return element;
};
const time = ms => (ms < 1000 ? `${ms.toFixed(ms < 10 ? 1 : 0)} ms` : `${(ms / 1000).toFixed(1)} s`);

// The Mac app and every browser tab are the same Cauta. Choices such as voice and colours are kept on the Pi, and what
// one page does, the others show. The microphone and speaker belong to this device, so they stay here.
const PAGE = Math.random().toString(36).slice(2);
const SHARED = ["voice", "speak", "loud", "pace", "answer-when", "wake", "theme"];
const shown = Object.fromEntries(SHARED.map(name => [name, localStorage.getItem(name)])); // by this page; tabs of one browser share the storage
let toShare = {}, sharing = 0;
function keep(name, value) {
  localStorage.setItem(name, value);
  shown[name] = String(value);
  toShare[name] = String(value);
  clearTimeout(sharing);
  sharing = setTimeout(() => {
    fetch(`/page?page=${PAGE}`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(toShare) }).catch(() => {});
    toShare = {};
  }, 300);
}
function follow(choices) { // take over what was chosen on another page
  const changed = Object.entries(choices).filter(([name, value]) => SHARED.includes(name) && shown[name] !== value);
  for (const [name, value] of changed) {
    localStorage.setItem(name, shown[name] = value);
    if (name === "loud" || name === "pace") { byId(name).value = value; byId(name).dispatchEvent(new Event("show")); if (name === "loud") turnTo(1); }
    if (name === "theme") showTheme(value);
    if (name === "voice") { phrases.clear(); listVoices(); }
    if (name === "speak") byId("speak").checked = value === "yes";
    if (name === "answer-when") { when = value; showWhen(); }
    if (name === "wake") { byId("auto-listen").checked = value !== "no"; if (value !== "no") waitForName(); else if (waiting) stopListening(); }
  }
}
let chosenVoice = false; // the Pi has told which voice was chosen; before that nothing is made ready in an old one
async function shareChoices() {
  const chosen = await (await ask("/page")).json();
  follow(chosen);
  chosenVoice = true;
  for (const name of SHARED) if (!(name in chosen) && localStorage.getItem(name) !== null) keep(name, localStorage.getItem(name)); // the first page tells the Pi
}
// Another page asked something or opened another conversation: show it here too, as soon as nothing goes on.
let catching = 0;
function catchUp() {
  clearTimeout(catching);
  if (busy || playing || question) return void (catching = setTimeout(catchUp, 1000));
  ask("/commands").then(reply => reply.json()).then(list => showTurns(list.reverse())).catch(() => {});
}

async function ask(path, options) {
  const reply = await fetch(path, { cache: "no-store", ...options });
  if (reply.status === 401) location = "/login";
  if (!reply.ok) throw new Error(await reply.text());
  return reply;
}

let playing = 0; // pieces of speech still to be heard
let listening = null; // { line, audio, stream } while the microphone is on
let waiting = false; // the microphone is on, but only for the name "Cauta"
let onCall = ""; // the app you are in a call with; then nothing is listened to
let lastTalk = -1e9; // when you and Cauta last said something to each other

function setState(state, words) {
  document.body.dataset.state = state;
  byId("state").textContent = byId("talk-state").textContent = words;
  if (state === "idle" && listening) byId("tell").textContent ||= "";
  mood();
}

const calmly = matchMedia("(prefers-reduced-motion: reduce)");
const SPRING = getComputedStyle(document.documentElement).getPropertyValue("--spring");
// The ring shows what Cauta is doing. It sits in the middle at the start, and beside the text later.
let inMyVoice = false; // does it speak with a copy of your voice? Then the ears close until it is silent again
// The moving background shares the graphics chip with Cauta's voice: on a big screen it took a third of it, and the voice stopped
// in the middle of sentences (2026-12-25). So it moves only while you use the page and Cauta has nothing to do.
let touched = performance.now();
for (const kind of ["pointermove", "pointerdown", "keydown", "wheel"]) addEventListener(kind, () => { touched = performance.now(); if (ring.resting) settleDown(); }, { passive: true });
function settleDown() {
  ring.resting = performance.now() - touched > 20_000;
  document.body.classList.toggle("still", ring.resting || ring.state !== "idle");
}
setInterval(settleDown, 2000);
function mood() {
  const state = document.body.dataset.state;
  ring.state = playing ? "speaking" : waiting ? "idle" : state === "idle" && listening ? "listening" : state;
  settleDown();
  // The ears must know, because Cauta's own voice can reach the microphone, above all when it is a copy of yours.
  const speaks = playing > 0 && (inMyVoice ? "speaking mine" : "speaking");
  if (listening && listening.speaks !== speaks && listening.line.readyState === WebSocket.OPEN) {
    listening.speaks = speaks;
    listening.line.send(speaks || "quiet");
  }
}
function showWelcome(on) {
  if (on) byId("newest").hidden = true;
  byId("welcome").hidden = !on;
  placeRing();
}
// There is one ring: in the voice window, in the middle of an empty page, or beside the text.
function placeRing() {
  const ringButton = byId("mic"), from = ringButton.getBoundingClientRect();
  if (!byId("talk").hidden) byId("talk-stage").append(ringButton);
  else if (!byId("welcome").hidden) byId("stage").append(ringButton);
  else document.querySelector(".box").prepend(ringButton);
  ring.restart();
  const to = ringButton.getBoundingClientRect(); // it glides there
  if (apart || !from.width || !to.width || calmly.matches || Math.hypot(from.x - to.x, from.y - to.y) < 8) return;
  const x = from.x + from.width / 2 - to.x - to.width / 2, y = from.y + from.height / 2 - to.y - to.height / 2;
  ringButton.animate([{ transform: `translate(${x}px, ${y}px) scale(${from.width / to.width})` }, { transform: "none" }], { duration: 650, easing: SPRING });
}

// Live: each thing Cauta does, with the second it happened.
let began = 0;
function addStep(words, isFirst = false) {
  if (isFirst) { began = performance.now(); byId("steps").replaceChildren(); }
  const step = make("li", "", words);
  if (!isFirst) step.append(make("time", "", time(performance.now() - began)));
  byId("steps").append(step);
  step.scrollIntoView({ block: "nearest" });
}

/* ---- Showing the conversation ---- */

const LINK = /^\[([^\]\n]+)\]\(((?:https?:\/\/|\/own\/file\/\d+\/)[^\s)]+)\)$/; // only web addresses and what Cauta's own computer handed over become links
function link(words, address, className = "") {
  const element = make("a", className, words);
  Object.assign(element, { href: address, target: "_blank", rel: "noreferrer" });
  return element;
}

// Splits an answer into its words, the web pages listed under "Sources:" and what you could ask next.
const NEXT = /\n*```next[^\n]*\n?([\s\S]*?)(?:```|$)/;
function split(text) {
  const next = (text.match(NEXT)?.[1] ?? "").split("\n").map(line => line.replace(/^\s*(?:[-*•]|\d+[.)])\s*/, "").trim()).filter(Boolean).slice(0, 4);
  return { ...splitSources(text.replace(NEXT, "")), next };
}
function splitSources(text) {
  const [words, list = ""] = text.split(/\n+\**Sources:?\**:?\s*(?=\n|\[)/);
  const sources = [...list.matchAll(/\[([^\]\n]+)\]\((https?:\/\/[^\s)]+)\)/g)].map(m => [m[1], m[2]]);
  return sources.length ? { words, sources } : { words: text, sources };
}

// Shows headings, lists, tables, **bold**, `code`, links and code blocks. Everything else stays as typed.
function write(element, text) {
  const fresh = make("div");
  draw(fresh, unspoken(text));
  const now = [...fresh.childNodes], before = [...element.childNodes].filter(part => part.className !== "photo");
  now.forEach((part, i) => { // only what changed is put in, so an answer that grows stands still
    if (!before[i]) element.append(part);
    else if (part.dataset?.chart && part.dataset.chart === before[i].dataset?.chart) return; // it is drawn already
    else if (!before[i].isEqualNode(part)) before[i].replaceWith(part);
  });
  before.slice(now.length).forEach(part => part.remove());
}
function draw(element, text) {
  text.split(/(```[^\n]*\n[\s\S]*?(?:```|$))/).forEach((part, i) => {
    if (i % 2 === 0) return writeLines(element, part);
    const [, kind, inside, end] = part.match(/^```([^\n]*)\n([\s\S]*?)(```|$)$/);
    element.append((/^(chart|map|quiz|try|steps|stats|line|bar|donut)$/.test(kind.trim()) && charts.draw(inside, !!end)) || code(inside.trimEnd()));
  });
}
function code(text) {
  const frame = make("div", "code"), copy = make("button", "", "Copy");
  copy.type = "button";
  copy.addEventListener("click", () => copyText(text, copy));
  frame.append(make("pre", "", text), copy);
  return frame;
}
// Browsers allow navigator.clipboard only at safe addresses. Elsewhere this uses the older way.
async function copyText(text, button) {
  const label = button.querySelector("span") ?? button;
  try {
    await navigator.clipboard.writeText(text);
    label.textContent = "Copied";
  } catch {
    const box = document.body.appendChild(make("textarea", "unseen", text));
    box.select();
    label.textContent = document.execCommand("copy") ? "Copied" : "Press ⌘C";
    box.remove();
  }
  setTimeout(() => (label.textContent = "Copy"), 1500);
}
const BLOCKS = [
  [/^#{1,6}\s+(.*)$/, () => "h4"],
  [/^\s*[-*•]\s+(.*)$/, () => "ul"],
  [/^\s*(?:\d+)[.)]\s+(.*)$/, () => "ol"],
  [/^\s*\|(.*)\|\s*$/, () => "table"],
  [/^>\s?(.*)$/, () => "blockquote"],
];
function writeLines(element, part) {
  let open = null; // the paragraph, list or table that the next line may belong to
  for (const line of part.split("\n")) {
    if (!line.trim()) { open = null; continue; }
    if (/^\s*([-*_])(\s*\1){2,}\s*$/.test(line)) { element.append(make("hr")); open = null; continue; }
    const [pattern, kind] = BLOCKS.find(([pattern]) => pattern.test(line)) ?? [/^(.*)$/, () => "p"];
    const name = kind(), words = line.match(pattern)[1];
    if (name === "table" && /^[\s|:-]+$/.test(words)) continue; // the line under a table's heading
    if (open?.localName !== name || name === "h4") {
      open = make(name);
      if (name === "ol") open.start = parseInt(line);
      element.append(open);
    }
    if (name === "ul" || name === "ol") {
      const item = open.appendChild(make("li")), deep = Math.min(4, Math.floor(line.search(/\S/) / 2));
      if (deep) item.style.marginLeft = `${deep * 1.2}rem`;
      writeWords(item, words);
    }
    else if (name === "table") {
      const row = open.appendChild(make("tr"));
      for (const cell of words.split("|")) writeWords(row.appendChild(make(open.children.length > 1 ? "td" : "th")), cell.trim());
    } else {
      if (open.childNodes.length) open.append(make("br"));
      writeWords(open, words);
    }
  }
}
function writeWords(element, words) {
  for (const piece of words.split(/(`[^`\n]+`|\*\*[^*\n]+\*\*|(?<![\w*])\*[^*\s][^*\n]*\*(?![\w*])|\[[^\]\n]+\]\((?:https?:\/\/|\/own\/file\/\d+\/)[^\s)]+\))/)) {
    if (/^`[^`]+`$/.test(piece)) element.append(make("code", "", piece.slice(1, -1)));
    else if (/^\*\*[^*]+\*\*$/.test(piece)) element.append(make("strong", "", piece.slice(2, -2)));
    else if (/^\*[^*]+\*$/.test(piece)) element.append(make("em", "", piece.slice(1, -1)));
    else if (LINK.test(piece)) element.append(link(...piece.match(LINK).slice(1)));
    else element.append(piece);
  }
}

const clock = at => new Date(at || Date.now()).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
function addTurn(asked, hidden = false, at = "") {
  const turn = make("div", "turn");
  turn.append(make("div", "asked", asked), make("div", "answer"), make("details", "trip"));
  turn.children[0].after(make("small", "at", clock(at)));
  turn.hidden = hidden;
  byId("log").append(turn);
  if (!hidden) reveal(turn);
  return turn;
}
function reveal(turn) {
  turn.hidden = false;
  if (!byId("welcome").hidden) showWelcome(false);
}

function finishTurn(turn, command, trip) {
  const [, , answer, times] = turn.children;
  turn.classList.toggle("cloud", ["claude", "gemini"].includes(command.result?.node));
  const picture = answer.querySelector("img");
  const { words: answerWords, sources, next } = split(command.result?.text ?? "Saved before Cauta could act on commands.");
  write(answer, answerWords);
  if (picture) answer.prepend(picture);
  const work = command.result?.node === "computer" && command.result.reason?.match(/^Job (\d+) /)?.[1];
  if (work) { // Cauta's own computer finished something: its name, how the screen looked, the result
    turn.classList.add("from-work");
    turn.children[0].textContent = command.text.replace(/^\(From my own computer\) /, "");
    const screen = make("img", "photo");
    screen.alt = "Its screen at the end";
    screen.loading = "lazy";
    screen.addEventListener("error", () => screen.remove());
    screen.src = `/own/screen/${work}`;
    if (answer.firstElementChild) answer.firstElementChild.after(screen); else answer.append(screen); // what it says comes first
  }
  if (sources.length) {
    const cards = make("div", "sources");
    for (const [title, address] of sources) {
      const card = link(title, address, "source");
      card.append(make("small", "", new URL(address).hostname.replace(/^www\./, "").replace(/^vertexaisearch.*/, "found by Gemini")));
      cards.append(card);
    }
    answer.append(cards);
  }
  if (next.length) {
    const more = make("div", "next");
    for (const words of next) { const button = make("button", "", words); button.type = "button"; button.addEventListener("click", () => busy || sendNext(words)); more.append(button); }
    answer.after(more);
  }

  const took = Object.fromEntries(command.steps.map(step => [step.name, step.ms]));
  const pieces = [];
  for (const step of command.steps) {
    if (step.node === "pi") pieces.push(["", step.ms, `${step.name} ${time(step.ms)}`]);
  }
  if ("whole answer" in took) {
    const wait = took["first words"] ?? took["whole answer"];
    pieces.push(["wait", wait, `thinking ${time(wait)}`]);
    pieces.push(["write", took["whole answer"] - wait, `writing ${time(took["whole answer"] - wait)}`]);
  }
  const bar = make("div", "bar");
  for (const [kind, ms] of pieces) {
    const piece = make("i", kind);
    piece.style.flexGrow = ms;
    bar.append(piece);
  }
  // One short line; the details open when it is clicked.
  const model = command.usage?.model.split(",")[0].replace(/^claude-|-\d.*$/g, "").replace(/^gemini-(\d-)?/, "Gemini ");
  const who = { pi: "On the Pi", camera: "Camera", mac: "Mac" }[command.result?.node] ?? (model ? model[0].toUpperCase() + model.slice(1) : "Cauta");
  const total = trip ?? pieces.reduce((sum, piece) => sum + piece[1], 0);
  const when = new Date(command.received_at).toLocaleTimeString([], { timeStyle: "short" });
  const more = pieces.map(piece => piece[2]);
  if (command.usage) more.push(command.usage.model);
  const facts = [who, time(total)];
  if (command.usage?.tokens_out) {
    const { tokens_in: read, tokens_out: written } = command.usage, whole = took["whole answer"];
    if (whole) more.push(`${Math.round(written / whole * 1000)} tokens/s`);
    more.push(`${read.toLocaleString()} tokens read, ${written.toLocaleString()} written`);
  }
  times.replaceChildren(make("summary", "", [...facts, when].join(" · ")), bar, more.join(" · "));
  turn.dataset.id = command.id;
  turn.querySelector(".tools")?.remove();
  if (command.result) times.before(answerTools(turn, command));
}

// Under every answer: hear it, copy it, or get another one.
function tool(icon, words, act, className = "") {
  const button = make("button", className);
  button.innerHTML = `<svg><use href="#${icon}"/></svg><span></span>`;
  button.lastChild.textContent = words;
  button.addEventListener("click", act);
  return button;
}
function answerTools(turn, command) {
  const row = make("div", "tools"), { words } = split(command.result.text);
  const speak = tool("i-sound", "Speak", async () => {
    const stopping = speak.dataset.on;
    hush();
    if (stopping) return;
    show(true);
    sayAlso(words);
    const mine = talk;
    await mine;
    talking = isSpeaking() || (!!listening && !waiting);
    show(false);
  });
  const show = on => {
    if (on) speak.dataset.on = "yes"; else delete speak.dataset.on;
    speak.querySelector("use").setAttribute("href", on ? "#i-stop" : "#i-sound");
    speak.lastChild.textContent = on ? "Stop" : "Speak";
  };
  const copy = tool("i-copy", "Copy", () => copyText(unspoken(command.result.text), copy));
  const pass = tool("i-send", "Send to", () => passOn(split(command.result.text).words, pass));
  row.append(speak, copy, pass);
  row.append(tool("i-again", "Again", () => busy || sendNext(command.text, false, null, turn), "again"));
  return row;
}

// From here to another of your devices: the glasses show it, the Mac and the iPhone keep it on the clipboard.
async function passOn(words, button) {
  const menu = byId("pass-menu"), label = button.lastChild, here = button.getBoundingClientRect();
  const list = (await (await ask("/devices")).json()).filter(one => ["glasses", "phone", "mac"].includes(one.kind));
  menu.replaceChildren(...list.map(one => {
    const choice = tool(`i-${one.kind}`, one.name, async () => {
      menu.hidePopover();
      label.textContent = "Sending";
      try { await ask(`/send/${one.kind === "phone" ? "iphone" : one.kind}`, { method: "POST", body: JSON.stringify({ words: aloudAndMore(words) }) }); label.textContent = "Sent"; }
      catch (error) { label.textContent = error.message.slice(0, 60); }
      setTimeout(() => (label.textContent = "Send to"), 2500);
    });
    choice.disabled = !one.here;
    choice.append(make("small", "", one.here ? { glasses: "shows it", phone: "on its clipboard", mac: "on its clipboard" }[one.kind] : one.help));
    return choice;
  }));
  menu.showPopover();
  menu.style.left = `${Math.max(12, Math.min(innerWidth - menu.offsetWidth - 12, here.left))}px`;
  menu.style.top = `${here.bottom + menu.offsetHeight + 12 > innerHeight ? here.top - menu.offsetHeight - 6 : here.bottom + 6}px`;
}
const aloudAndMore = text => unspoken(text).replace(/```[\s\S]*?(?:```|$)/g, "").replace(/^\s*-{3,}\s*$/gm, "").replace(/\n{3,}/g, "\n\n").trim(); // drawings stay here

document.querySelector("main").addEventListener("scroll", event => {
  const { scrollTop, scrollHeight, clientHeight } = event.target;
  byId("newest").hidden = !byId("welcome").hidden || scrollHeight - scrollTop - clientHeight < 400;
}, { passive: true });
byId("newest").addEventListener("click", () => toBottom());
const page = document.querySelector("main");
let sticks = true; // it follows the newest words, until you scroll up to read
const toBottom = () => { sticks = true; page.scrollTo({ top: 1e9, behavior: "smooth" }); };
for (const act of ["wheel", "touchmove"]) page.addEventListener(act, () => (sticks = page.scrollHeight - page.scrollTop - page.clientHeight < 60), { passive: true });

// Words come in lumps. They are shown as an even stream, about a third of a second behind.
function streamer(show) {
  let words = "", at = 0, before = 0, asked = 0;
  const step = now => {
    const left = words.length - at, rate = Math.max(60, left * 3.2);
    at = Math.min(words.length, at + rate * Math.min(0.1, (now - before) / 1000));
    before = now;
    show(words.slice(0, Math.floor(at)));
    if (sticks) page.scrollTop = 1e9;
    asked = at < words.length ? requestAnimationFrame(step) : 0;
  };
  return {
    add(all) {
      words = all;
      if (document.hidden || calmly.matches) { at = words.length; return show(words); } // nobody is watching
      if (!asked) { before = performance.now(); asked = requestAnimationFrame(step); }
    },
    stop() { cancelAnimationFrame(asked); asked = 0; },
  };
}

/* ---- Sending ---- */

// A new message while Cauta is still busy takes its place.
async function sendNext(text, spoken = false, overheard = null, instead = null, see = "") { // instead: the answer it replaces. see: "room" sends a picture along
  await stopAnswer();
  if (busy) return;
  finished = send(text, spoken, overheard, instead, see);
  await finished;
}
// overheard: seconds since you last talked with Cauta, when it is not sure that this was meant for it.
async function send(text, spoken = false, overheard = null, instead = null, see = "") {
  const start = performance.now();
  const turn = addTurn(text, overheard !== null);
  turn.classList.add("fresh");
  const answer = turn.querySelector(".answer");
  const waiting = make("div", "waiting");
  waiting.append(make("i"), make("i"));
  answer.append(waiting);
  toBottom();
  busy = true;
  sentAt = performance.now();
  sentText = spoken ? text : "";
  sentOverheard = overheard;
  showSend();
  setState("home", overheard === null ? "Working" : "Is that for me?");
  addStep("Heard you", true);
  byId("tell").textContent = "";
  hush();
  talking = spoken || isSpeaking();
  const stream = streamer(words => write(answer, words));
  let soFar = "", over = false, picture = null, ignored = false, firstWords = 0;
  // A person hums while thinking. So does Cauta, when the first words take longer than a moment.
  const thinking = setTimeout(() => !soFar && !turn.hidden && hum(), 1000);
  try {
    const reply = await ask("/commands", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, spoken, page: PAGE, cut: cutAt, ...(see && { see }), ...(overheard === null ? {} : { overheard }), ...(instead ? { again: Number(instead.dataset.id) } : {}) }),
    });
    const reader = reply.body.pipeThrough(new TextDecoderStream()).getReader();
    let half = "";
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      const lines = (half + value).split("\n");
      half = lines.pop(); // the last piece may be half a line
      for (const line of lines.map(line => JSON.parse(line))) {
        if (turn.hidden && !["started", "choice", "ignored"].includes(line.type)) {
          reveal(turn); // it was meant for Cauta
          lastTalk = performance.now();
        }
        if (line.type === "ignored") {
          ignored = over = true;
          turn.remove();
          addStep("That wasn't for me");
        } else if (line.type === "started" && line.node === "model") {
          turn.classList.add("cloud");
          if (overheard === null) setState("cloud", "Thinking");
        } else if (line.type === "choice") {
          if (!turn.hidden) setState("cloud", `${title(line.model)} is thinking`);
          addStep(line.reason === "quick start" ? `${title(line.model)} starts at once` : `${title(line.model)} takes over: ${line.reason}`);
        } else if (line.type === "working") {
          setState("cloud", line.text);
          addStep(line.text);
          if (!soFar) sayAtOnce(line.text);
        } else if (line.type === "approve") {
          askOwner(turn, line);
        } else if (line.type === "approved") {
          question?.remove();
        } else if (line.type === "sound") {
          useDevice(line.kind, line.words);
        } else if (line.type === "camera_off") {
          if (byId("camera").open) byId("camera").close();
        } else if (line.type === "file") {
          const open = make("button", "chip", `Open ${line.name.replace("files/", "")}`);
          open.addEventListener("click", () => openMemory(line.name));
          turn.append(open);
        } else if (line.type === "photo") {
          picture = make("img", "photo");
          Object.assign(picture, { src: `data:image/jpeg;base64,${line.data}`, alt: "Photo from Cauta's camera" });
          answer.replaceChildren(picture, waiting);
        } else if (line.type === "words") {
          soFar += line.text;
          firstWords ||= performance.now();
          showSpeed(turn, soFar, firstWords);
          waiting.remove();
          stream.add(split(soFar).words);
          sayNewSentences(split(soFar).words);
        } else if (line.type === "done") {
          showCamera(line.camera);
          stream.stop();
          over = true;
          addStep("Done");
          finishTurn(turn, line.command, performance.now() - start);
          if (instead && "whole answer" in Object.fromEntries(line.command.steps.map(step => [step.name, 1]))) instead.remove();
          const { words, sources } = split(soFar || line.command.result.text);
          sayNewSentences(words, true);
          if (sources.length && talking) say("I've put the results on your screen.");
        }
      }
      if (!soFar) toBottom();
    }
    if (!over) throw new Error("The connection closed early. Reload to see the saved answer.");
  } catch (error) {
    answer.append(make("p", "", `Something went wrong: ${error.message}`));
  }
  clearTimeout(thinking);
  stream.stop();
  waiting.remove();
  busy = false;
  cutAt = "";
  if (!ignored) { lastTalk = performance.now(); answered = unspoken(answer.textContent).trim(); }
  notForMe = ignored ? notForMe + 1 : 0;
  setState("idle", !listening || waiting ? (waiting ? hint() : "Ready") : ignored ? "Listening. That wasn't for me" : "Listening");
  if (ignored) byId("hear").textContent = "";
  if (notForMe >= 2 && listening && !waiting && when !== "always") { // you talk to somebody else: from now on only its name counts
    notForMe = 0;
    endTalk();
    setTimeout(() => waiting && setState("idle", "You're talking to someone. Say “Cauta” when you need me"), 800);
  }
  showSend();
  if (sticks) toBottom();
  showStatus();
  if (!ignored && document.body.classList.contains("wide")) listChats().catch(() => {});
  showReminders().catch(() => {});
}

// While it writes: about how many tokens, and how fast. The exact numbers come at the end.
function showSpeed(turn, text, since) {
  const tokens = Math.round(text.length / 4), seconds = (performance.now() - since) / 1000;
  const speed = seconds > 0.3 ? ` · about ${Math.round(tokens / seconds)} tokens/s` : "";
  turn.querySelector(".trip").replaceChildren(make("summary", "", `Writing · about ${tokens} tokens${speed}`));
}

// A Yes/No card, beside the answer and in the voice window. Nothing happens until Yes is pressed, or said by
// a voice Cauta knows.
let question = null;
function askOwner(turn, { id, text, detail }) {
  const cards = [turn, byId("talk-ask")].map(place => {
    const card = make("div", "approve"), buttons = make("div", "actions");
    card.dataset.card = id;
    for (const [words, answer] of [["Yes", "yes"], ["No", "no"]]) {
      const button = make("button", answer === "yes" ? "main" : "", words);
      button.addEventListener("click", () => question?.answer(answer));
      buttons.append(button);
    }
    card.append(make("p", "", text), make("pre", "", detail), buttons);
    place.append(card);
    return card;
  });
  question = {
    remove() { cards.forEach(card => card.remove()); question = null; },
    answer(answer) { this.remove(); ask(`/approve/${id}/${answer}`, { method: "POST" }).catch(() => {}); },
  };
  toBottom();
  setState("cloud", "Waiting for your Yes or No");
  addStep("Waiting for your Yes or No");
  if (talking) say(text);
}
const YES = /^(yes|yeah|yep|yes please|do it|go ahead|sure|okay|ok)( cauta| please| do it| go ahead)*$/, NO = /^(no|nope|don't|no don't|stop|cancel|never ?mind)( cauta| thanks| thank you| please| don't)*$/;

let busy = false;
const box = byId("text");
// While Cauta works, the send button becomes a stop button.
const showSend = () => {
  byId("send").disabled = !busy && !box.value.trim();
  byId("send").title = busy ? "Stop" : "Send";
  byId("send").setAttribute("aria-label", busy ? "Stop" : "Send");
  byId("send").querySelector("use").setAttribute("href", busy ? "#i-stop" : "#i-send");
};
let sentAt = 0, sentText = "", sentOverheard = null; // the newest spoken message
let finished = Promise.resolve(); // settles when the current answer is over
async function stopAnswer() {
  hush();
  if (busy) await ask("/stop", { method: "POST" }).catch(() => {});
  await finished;
}
const fit = () => { box.style.height = "auto"; box.style.height = `${box.scrollHeight + 2}px`; };
box.addEventListener("input", () => { fit(); showSend(); });
box.addEventListener("keydown", event => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    if (box.value.trim()) byId("form").requestSubmit();
  }
});
byId("form").addEventListener("submit", event => {
  event.preventDefault();
  const text = box.value.trim();
  if (busy && (!text || event.submitter)) return stopAnswer();
  if (!text) return;
  box.value = "";
  fit();
  sendNext(text);
});
document.querySelectorAll(".ideas button").forEach(idea =>
  idea.addEventListener("click", () => busy || sendNext(idea.dataset.say)));

/* ---- Reading aloud. The natural voice is made on the Mac; the others are stored on this device. ---- */

const canSpeak = "speechSynthesis" in window;
const isSpeaking = () => byId("speak").checked;
const NATURAL = "natural", MINE = "natural-vox-me";
const HUMAN = [ // name, choice, what to expect
  ["Deep, studio", "natural-vox-3", "A calm, deep man. Studio sound. 3 GB"],
  ["Deep, quick", "natural-turbo-5", "The same man, starts the soonest. 3 GB"],
  ["My voice", MINE, "A copy of your own voice, from your recordings. Only on your Mac. 3 GB"],
  ["Warm, studio", "natural-vox-4", "A younger man, easygoing. Studio sound. 3 GB"],
  ["Indian woman", "natural-vox-5", "Young and warm, says hmm and umm. 3 GB"],
  ["Simple", NATURAL, "Chatterbox Turbo's own voice. 3 GB"],
  ["VoxCPM2, woman", "natural-vox-1", "Studio sound, natural pauses. 3 GB"],
  ["VoxCPM2, man", "natural-vox-2", "Studio sound, natural pauses. 3 GB"],
  ["Orpheus, Tara", "natural-orpheus-1", "Barely quicker than speech. 3 GB"],
  ["Orpheus, Leah", "natural-orpheus-2", "Barely quicker than speech. 3 GB"],
  ["Orpheus, Leo", "natural-orpheus-3", "Barely quicker than speech. 3 GB"],
  ["Orpheus, Dan", "natural-orpheus-4", "Barely quicker than speech. 3 GB"],
  ["Drama, bright", "natural-drama-1", "Many moods, but it lags behind the text. 24 GB"],
  ["Drama, warm", "natural-drama-2", "Many moods, but it lags behind the text. 24 GB"],
  ["Drama, deep", "natural-drama-3", "Many moods, but it lags behind the text. 24 GB"],
];
let onMac = null; // the voices that are really on the Mac
const offered = () => HUMAN.filter(([, choice]) => choice === MINE ? onMac?.includes("owner") || localStorage.getItem("voice") === MINE
  : !onMac || onMac.includes(choice.split("-")[1] ?? "turbo"));
if (localStorage.getItem("voice") === "natural-turbo") localStorage.setItem("voice", NATURAL);
// "Quick Drama" sounded like a machine, so it is gone. The simple voice has the feelings now.
if (/^natural-turbo-[234]$/.test(localStorage.getItem("voice"))) localStorage.setItem("voice", NATURAL);

// How loud and how fast you want it. Both work at once, also in the middle of an answer.
const loudness = () => Number(localStorage.getItem("loud") ?? 1), pace = () => Number(localStorage.getItem("pace") ?? 1);
for (const [name, show] of [["loud", n => `${Math.round(n * 100)}%`], ["pace", n => n === 1 ? "normal" : `${n.toFixed(2)}×`]]) {
  const slider = byId(name), write = () => (byId(`${name}-now`).textContent = show(Number(slider.value)));
  slider.value = localStorage.getItem(name) ?? 1;
  write();
  slider.addEventListener("show", write);
  slider.addEventListener("input", () => { keep(name, slider.value); write(); if (name === "loud") turnTo(1); });
  slider.addEventListener("change", () => playing || busy || sayAlso("This is how I sound now."));
}
let quiet = 0;
function turnTo(part, soon = 0.03) { // 1 is as loud as you chose, less while you talk over it
  clearTimeout(quiet);
  output?.volume.gain.setTargetAtTime(part * loudness(), output.audio.currentTime, soon);
}

// Speaks faster or slower without changing how high the voice is: it lays short slices of the wave closer
// together or further apart, each one where it fits the slice before it best.
function stretcher(rate) {
  const half = Math.round(rate * .02), reach = Math.round(rate * .008), fade = Float32Array.from({ length: half }, (_, i) => i / half);
  let wave = new Float32Array(0), at = 0, end = null, next = 0; // end: how the last slice would have gone on, up to next
  return (more, last = false) => {
    if (more) { const all = new Float32Array(wave.length + more.length); all.set(wave); all.set(more, wave.length); wave = all; }
    const out = [];
    while (Math.round(at) + reach + 2 * half < wave.length) {
      let from = Math.round(at);
      if (end) {
        let best = -Infinity;
        for (let shift = -Math.min(reach, from), middle = from; shift <= reach; shift += 4) {
          let fits = 0;
          for (let i = 0; i < half; i += 4) fits += end[i] * wave[middle + shift + i];
          if (fits > best) { best = fits; from = middle + shift; }
        }
      }
      const slice = wave.slice(from, from + half);
      if (end) for (let i = 0; i < half; i++) slice[i] = end[i] * (1 - fade[i]) + slice[i] * fade[i];
      out.push(slice);
      next = from + 2 * half;
      end = wave.slice(from + half, next);
      at += half * pace();
    }
    if (last) out.push(...(end ? [end] : []), wave.slice(next));
    else { const cut = Math.max(0, Math.min(Math.round(at) - reach, next)); wave = wave.slice(cut); at -= cut; next -= cut; }
    const all = new Float32Array(out.reduce((sum, slice) => sum + slice.length, 0));
    out.reduce((place, slice) => { all.set(slice, place); return place + slice.length; }, 0);
    return all;
  };
}
const SOUNDS = /\s*\[(clear throat|sigh|shush|cough|groan|sniff|gasp|chuckle|laugh|breath|pause|happy|cheerful|amused|curious|gentle|serious|excited|surprised|sad|whispering|sarcastic|angry|scared|dramatic|sneeze|swallow|yawn)\]/gi;
// Sounds and moods are for the voice, not for reading. The last one may still be half written.
const unspoken = text => text.replace(SOUNDS, "").replace(/\s*\[[a-z ]{0,12}$/i, "").trimStart();
let talking = false; // is this answer being read aloud?
let nowSaying = "", cutAt = ""; // what is being read out, and where you interrupted it
let said = 0, naturalReady = false, stopTalking = new AbortController(), talk = Promise.resolve();

function hush() {
  said = 0;
  stopTalking.abort();
  stopTalking = new AbortController();
  talk = Promise.resolve();
  playing = 0;
  mood();
  setTimeout(() => turnTo(1), 50);
  if (canSpeak) speechSynthesis.cancel();
}

// Speak the first sentence as soon as it is written, then longer pieces, which sound more natural.
// Below a line with --- come the details: shown, but not read aloud.
const aloud = text => text.replace(/```[\s\S]*?(?:```|$)/g, "").split(/^\s*-{3,}\s*$/m)[0];
function sayNewSentences(text, isLast = false) {
  if (!talking) return;
  text = aloud(text);
  for (;;) {
    const fresh = text.slice(said);
    const ends = [...fresh.matchAll(/[.!?]["')\]]*(?=\s)|\n+/g)].map(m => m.index + m[0].length);
    if (isLast) ends.push(fresh.length);
    const usable = ends.filter(end => fresh.slice(0, end).trim().length > 1);
    if (!usable.length) return;
    let end = said ? usable.filter(end => end <= 300).pop() ?? usable[0] : usable[0];
    if (said && !isLast && end < 120) return; // wait for a little more
    if (end > 580) end = fresh.lastIndexOf(" ", 580) + 1 || 580;
    said += end;
    const piece = fresh.slice(0, end).trim(), tone = text.match(/^\s*\[(happy|gentle|serious|surprised)\]/i)?.[0].trim();
    say(tone && !piece.startsWith("[") ? `${tone} ${piece}` : piece); // the tone holds for the whole answer
  }
}

const spokenLately = []; // Cauta's own words, so it does not answer itself
function say(words) {
  spokenLately.push(...plain(unspoken(words)));
  spokenLately.splice(0, Math.max(0, spokenLately.length - 120));
  if (naturalReady && byId("voice").value.startsWith(NATURAL)) return sayNaturally(words);
  const voice = canSpeak && speechSynthesis.getVoices().find(voice => voice.voiceURI === byId("voice").value);
  if (!voice) return;
  const speech = new SpeechSynthesisUtterance(words.replace(SOUNDS, "").replace(/[`*#]/g, ""));
  speech.voice = voice;
  speech.lang = voice.lang;
  speechSynthesis.speak(speech);
}

// Ask for every piece at once, but play them in order.
function sayNaturally(words) {
  const { signal } = stopTalking;
  if (phrases.get(words)?.error) phrases.clear(); // the Mac was away when it was made
  const speech = phrases.get(words) ?? makeSpeech(words, signal);
  playing += 1;
  talk = talk.then(async () => {
    if (signal.aborted) return;
    nowSaying = words;
    byId("tell").textContent = unspoken(words).replace(/[*`#]/g, "");
    mood();
    await playSpeech(speech, signal);
  }).catch(error => {
    if (!signal.aborted) byId("voice-note").textContent = `The natural voice stopped: ${error.message ?? error}`;
  }).finally(() => { if (!signal.aborted) { playing -= 1; mood(); if (!playing) lastTalk = performance.now(); } });
}

// A browser opens only six lines to one address, and the news and the microphone need theirs. So speech uses two at a time
// and the short phrases one; else a click on another chat waits until all of them are made.
const lanes = { talk: [Promise.resolve(), Promise.resolve()], later: [Promise.resolve()] }, used = { talk: 0, later: 0 };
function inTurn(kind, act) {
  const all = lanes[kind], n = used[kind]++ % all.length;
  return all[n] = all[n].catch(() => {}).then(act);
}

// Speech arrives in pieces, and plays while the rest is still being made on the Mac.
function makeSpeech(words, signal, later = "", choice = byId("voice").value) { // later: anything you wait for goes first
  const slow = /orpheus|drama/.test(choice); // barely quicker than speech, so it needs more in reserve
  const speech = { slow, choice, pieces: [], over: false, error: null, wake() {}, asked: performance.now(), first: 0, took: 0, seconds: 0 };
  const [voice, speaker = ""] = choice.split("-").slice(1);
  inTurn(later ? "later" : "talk", async () => {
    signal.throwIfAborted();
    const reply = await fetch(`/voice?voice=${voice ?? ""}&speaker=${speaker}${later}`, { method: "POST", body: words, signal });
    if (!reply.ok) throw new Error(await reply.text());
    const rate = Number(reply.headers.get("X-Rate")), reader = reply.body.getReader();
    let rest = new Uint8Array(0);
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      const all = new Uint8Array(rest.length + value.length);
      all.set(rest);
      all.set(value, rest.length);
      rest = all.slice(all.length & ~1);
      const wave = Float32Array.from(new Int16Array(all.buffer, 0, all.length >> 1), n => n / 32768);
      if (!wave.length) continue;
      const sound = speakers().audio.createBuffer(1, wave.length, rate);
      sound.copyToChannel(wave, 0);
      speech.first ||= performance.now() - speech.asked;
      speech.seconds += sound.duration;
      speech.pieces.push(sound);
      speech.wake();
    }
  }).catch(error => (speech.error = error)).finally(() => { speech.over = true; speech.took = performance.now() - speech.asked; speech.wake(); });
  return speech;
}
async function playSpeech(speech, signal) {
  inMyVoice = speech.choice === MINE;
  mood();
  const { audio, volume } = speakers(), sources = [], stop = watchLoudness();
  signal.addEventListener("abort", () => { sources.forEach(source => source.stop()); speech.wake(); });
  await audio.resume();
  await output.player?.play().catch(() => {});
  let at = 0, last = Promise.resolve(), stretch = null, rate = 0;
  for (let i = 0; !signal.aborted; i++) {
    while (!speech.pieces[i] && !speech.over && !signal.aborted) await new Promise(next => (speech.wake = next));
    if (signal.aborted || i > speech.pieces.length || !speech.pieces.length) break;
    const piece = speech.pieces[i]; // after the last one, the stretcher still holds a little
    if (piece) rate = piece.sampleRate;
    if (!stretch && pace() !== 1) stretch = stretcher(rate); // at the normal pace the voice stays untouched
    const wave = stretch ? stretch(piece?.getChannelData(0), !piece) : piece?.getChannelData(0) ?? [];
    if (!wave.length) continue;
    const source = audio.createBufferSource();
    source.buffer = audio.createBuffer(1, wave.length, rate);
    source.buffer.copyToChannel(wave, 0);
    source.connect(volume);
    // A little in reserve at the start. If it runs dry, wait once for a bigger one instead of stuttering.
    if (at < audio.currentTime + 0.01) at = audio.currentTime + (i ? 0.4 : speech.slow ? 0.5 : 0.12);
    source.start(at);
    at += source.buffer.duration;
    last = new Promise(done => source.addEventListener("ended", done));
    sources.push(source);
  }
  if (!signal.aborted) await last;
  stop();
  if (speech.error && !signal.aborted) throw speech.error;
}

// Everything Cauta says goes through here, to the speaker you chose, and moves the ring.
let output = null;
function speakers() {
  if (!output) {
    const audio = new AudioContext(), meter = audio.createAnalyser();
    meter.fftSize = 512;
    output = { audio, meter, player: null };
    const volume = output.volume = audio.createGain();
    volume.gain.value = loudness();
    const limit = audio.createDynamicsCompressor(); // so “louder” never crackles
    Object.assign(limit.threshold, { value: -4 }); Object.assign(limit.ratio, { value: 16 });
    Object.assign(limit.attack, { value: .002 }); Object.assign(limit.release, { value: .12 }); Object.assign(limit.knee, { value: 3 });
    volume.connect(limit).connect(meter);
    if (audio.setSinkId) meter.connect(audio.destination);
    else { // Safari and Firefox choose the speaker on a player instead
      const way = audio.createMediaStreamDestination();
      meter.connect(way);
      output.player = Object.assign(new Audio(), { srcObject: way.stream, autoplay: true });
    }
    audio.audioWorklet?.addModule("/web/mic.js").then(() => { // the ears take what it plays out of what they hear
      const tap = output.tap = new AudioWorkletNode(audio, "played", { numberOfOutputs: 0 });
      meter.connect(tap);
      tap.port.onmessage = ({ data }) => {
        if (listening?.webcam && listening.line.readyState === WebSocket.OPEN) {
          listening.line.send(`played ${data.at} ${Math.round(audio.currentTime * 16000)} ${btoa(String.fromCharCode(...new Uint8Array(data.sound)))}`);
        }
      };
    }).catch(() => {});
    useSpeaker();
    inApp?.postMessage("wake");
  }
  return output;
}
// A browser keeps sound asleep until you click. The Mac app calls this in your place, so no click is needed.
function wakeSound() {
  output?.audio.resume();
  output?.player?.play().catch(() => {});
  listening?.audio?.resume().then(() => setState(document.body.dataset.state, hint()));
}
async function useSpeaker() {
  const way = output?.player ?? output?.audio;
  if (!way?.setSinkId) return;
  try {
    await way.setSinkId(localStorage.getItem("speaker") ?? "");
  } catch {
    byId("sound-note").textContent = "That speaker isn't connected, so the usual one is used.";
    await way.setSinkId("");
  }
}
async function playSound(sound) {
  const { audio } = speakers(), source = audio.createBufferSource(), stop = watchLoudness();
  await audio.resume();
  await output.player?.play().catch(() => {});
  source.buffer = sound;
  source.connect(output.volume);
  await new Promise(done => { source.addEventListener("ended", done); source.start(); });
  stop();
}
function watchLoudness() { // it moves the ring
  const { meter } = speakers(), waves = new Float32Array(meter.fftSize);
  const beat = setInterval(() => {
    meter.getFloatTimeDomainData(waves);
    ring.loud = Math.min(1, Math.sqrt(waves.reduce((sum, wave) => sum + wave * wave, 0) / waves.length) * 5);
  }, 40);
  return () => { clearInterval(beat); ring.loud = 0; };
}

// Short phrases made ready beforehand, so there is no silence while Cauta thinks or starts on something longer.
const phrases = new Map();
const HUMS = ["One second.", "Let me think.", "Hold on."];
const STARTS = { // what it says at once when it begins to do something, before the model has written a word
  play: () => ["Putting it on.", "Alright, one second."],
  look: () => ["Let me look at your screen.", "Let me see."],
  camera: () => ["Let me have a look."],
  other: () => ["On it.", "Give me a second.", "Let me check."],
};
const kindOf = words => /^finding/i.test(words) ? "play" : /camera/i.test(words) ? "camera" : /^mac: looking|screen/i.test(words) ? "look" : "other";
function preparePhrases() {
  if (!chosenVoice || !naturalReady || [...phrases.values()].some(speech => speech.pieces.length || !speech.over)) return;
  for (const words of [...HUMS, ...Object.values(STARTS).flatMap(list => list())]) phrases.set(words, makeSpeech(words, new AbortController().signal, "&later=1"));
}
let turns = 0;
function sayReady(list) {
  if (!talking || playing || !naturalReady) return;
  const words = list[turns++ % list.length];
  if (phrases.get(words)?.pieces.length) say(words);
}
const sayAtOnce = doing => sayReady(STARTS[kindOf(doing)]()), hum = () => sayReady(HUMS);

function sayAlso(words) {
  talking = true;
  said = 0;
  sayNewSentences(words, true);
}

function listVoices() {
  if (document.activeElement === byId("voice")) return;
  const voices = canSpeak ? speechSynthesis.getVoices().filter(voice => voice.localService && voice.lang.startsWith("en")) : [];
  voices.sort((a, b) => a.name.localeCompare(b.name));
  const favourite = localStorage.getItem("voice") ?? NATURAL;
  byId("voice").replaceChildren(
    ...offered().map(([name, value]) => Object.assign(new Option(naturalReady ? name : `${name} (Mac not connected)`, value, value === NATURAL, value === favourite), { disabled: !naturalReady })),
    ...voices.map(voice => new Option(`${voice.name} (${voice.lang})`, voice.voiceURI, false, voice.voiceURI === favourite)));
  byId("speak").disabled = !naturalReady && !voices.length;
  byId("voice-note").textContent = naturalReady
    ? "The natural voice is made on your Mac. Nothing you hear is sent to the cloud."
    : "The natural voice starts by itself when your Mac is on.";
}
byId("speak").checked = localStorage.getItem("speak") === "yes";
byId("speak").addEventListener("change", () => {
  keep("speak", isSpeaking() ? "yes" : "no");
  hush();
  if (isSpeaking()) sayAlso("Okay, I'll read my answers aloud.");
  said = 0;
});
byId("voice").addEventListener("change", event => {
  keep("voice", event.target.value);
  phrases.clear();
  hush();
  sayAlso("This is how I sound.");
  said = 0;
});
if (canSpeak) speechSynthesis.addEventListener("voiceschanged", listVoices);
listVoices();

/* ---- Talking to Cauta. Sound goes to your own machines, and only while the microphone is on. ---- */


const PRETEND = /\((virtual|aggregate)\)|virtual|blackhole|loopback|soundflower|zoomaudio|teams audio|webexmedia|speakeramp|quick ?time input|screen recording|multi-output/i; // made by apps, mostly silent
const isReal = device => device.deviceId && !["default", "communications"].includes(device.deviceId) && device.label && !PRETEND.test(device.label);
const WEBCAM = "pi"; // its microphone is plugged into the Pi, so the sound does not pass through this page
const EAR = "ear"; // the reSpeaker on the Mac's cable, and the webcam while it is not there. Neither passes through this page
const isAway = chosen => [WEBCAM, EAR].includes(chosen);
if (localStorage.getItem("microphone") === WEBCAM && !localStorage.getItem("ear-first")) localStorage.setItem("microphone", EAR);
localStorage.setItem("ear-first", "yes"); // once. After that your own choice stays
// “EMEET Virtual Audio” on the Mac belongs to the camera's own app. It is silent, because the camera is on the Pi.
const EMPTY = /emeet.*virtual/i;
async function chosenMicrophone() {
  const chosen = localStorage.getItem("microphone");
  if (!chosen || isAway(chosen)) return chosen;
  const device = (await navigator.mediaDevices?.enumerateDevices() ?? []).find(device => device.kind === "audioinput" && device.deviceId === chosen);
  if (!EMPTY.test(device?.label ?? "")) return chosen;
  localStorage.setItem("microphone", WEBCAM);
  return WEBCAM;
}
async function openMicrophone() {
  const audio = { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 };
  const chosen = localStorage.getItem("microphone");
  try {
    if (chosen) return await navigator.mediaDevices.getUserMedia({ audio: { ...audio, deviceId: { exact: chosen } } });
    const stream = await navigator.mediaDevices.getUserMedia({ audio });
    // Some apps make a pretend microphone the usual one, and it is silent. Then take a real one.
    if (!PRETEND.test(stream.getAudioTracks()[0].label)) return stream;
    const real = (await navigator.mediaDevices.enumerateDevices()).find(device => device.kind === "audioinput" && isReal(device));
    if (!real) return stream;
    stream.getTracks().forEach(track => track.stop());
    return navigator.mediaDevices.getUserMedia({ audio: { ...audio, deviceId: { exact: real.deviceId } } });
  } catch (error) {
    if (!chosen || error.name === "NotAllowedError") throw error;
    byId("sound-note").textContent = "That microphone isn't connected, so the usual one is used.";
    return navigator.mediaDevices.getUserMedia({ audio });
  }
}

// The lists of microphones and speakers. The browser names them only once the microphone is allowed.
async function listDevices(askFirst = false) {
  const note = byId("sound-note"), fix = byId("sound-fix");
  fix.hidden = true;
  if (!navigator.mediaDevices) {
    note.textContent = "Browsers hide microphones and speakers at this address. Cauta has another address on your Mac where they work.";
    return offerFix("Open http://localhost:8420", () => (location = "http://localhost:8420/"));
  }
  let devices = await navigator.mediaDevices.enumerateDevices();
  if (askFirst && !devices.some(device => device.label)) {
    note.textContent = "Your browser is asking if Cauta may use the microphone. Allow it to see your devices.";
    try {
      (await navigator.mediaDevices.getUserMedia({ audio: true })).getTracks().forEach(track => track.stop());
      devices = await navigator.mediaDevices.enumerateDevices();
      note.textContent = "";
    } catch (error) {
      note.textContent = error.name === "NotFoundError" ? "No microphone is plugged in."
        : "The microphone is blocked. Allow it with the icon beside the address. On a Mac, also look in System Settings, Privacy & Security, Microphone.";
      offerFix("Try again", () => listDevices(true));
    }
  }
  for (const [id, kind] of [["microphone", "audioinput"], ["speaker", "audiooutput"]]) {
    const chosen = (id === "microphone" ? await chosenMicrophone() : localStorage.getItem(id)) ?? "", all = devices.filter(device => device.kind === kind);
    const short = label => label.replace(/^Default - /, "").replace(/ \((built-in|displayport|bluetooth|usb|hdmi|airplay|virtual|aggregate|[0-9a-f]{4}:[0-9a-f]{4})\)$/i, "");
    const found = all.filter(device => device.deviceId && !["default", "communications"].includes(device.deviceId) && !EMPTY.test(device.label));
    const real = found.filter(device => !PRETEND.test(device.label)), pretend = found.filter(device => PRETEND.test(device.label));
    let usual = all.find(device => device.deviceId === "default")?.label ?? "";
    if (id === "microphone" && PRETEND.test(usual) && real.length) usual = real[0].label;
    const option = (device, i) => new Option(short(device.label) || `${title(id)} ${i + 1}`, device.deviceId, false, device.deviceId === chosen);
    byId(id).replaceChildren(new Option(usual ? `Automatic (${short(usual)})` : "Automatic", ""), ...real.map(option));
    if (id === "microphone") byId(id).append(new Option("Cauta Ear (reSpeaker), else the webcam", EAR, false, chosen === EAR), new Option("Webcam (on the Pi)", WEBCAM, false, chosen === WEBCAM));
    byId(id).append(...pretend.filter(device => device.deviceId === chosen).map(option)); // only one that is in use
    if (chosen && !isAway(chosen) && !found.some(device => device.deviceId === chosen)) byId(id).append(new Option("Your last choice (not connected)", chosen, false, true));
  }
}
// Cauta changed the Mac's microphone or speaker: use the same one here.
async function useDevice(kind, words) {
  const devices = await navigator.mediaDevices?.enumerateDevices() ?? [], wish = words.toLowerCase().replace(/s\b/g, "");
  const found = devices.find(device => device.kind === (kind === "speaker" ? "audiooutput" : "audioinput") && isReal(device) && device.label.toLowerCase().includes(wish));
  localStorage.setItem(kind, words === "webcam" ? WEBCAM : words === EAR ? EAR : found?.deviceId ?? "");
  listDevices();
  if (kind === "speaker") return useSpeaker();
  if (listening) { const onlyName = waiting; stopListening(); await startListening(onlyName); }
}
function offerFix(words, action) {
  Object.assign(byId("sound-fix"), { hidden: false, textContent: words, onclick: action });
}
navigator.mediaDevices?.addEventListener("devicechange", () => { listDevices(); useSpeaker(); });
byId("sound-menu").addEventListener("toggle", event => { if (event.newState === "open") listDevices(true); });
byId("microphone").addEventListener("change", async event => {
  localStorage.setItem("microphone", event.target.value);
  if (listening) { const onlyName = waiting; stopListening(); await startListening(onlyName); }
});
byId("speaker").addEventListener("change", event => {
  localStorage.setItem("speaker", event.target.value);
  byId("sound-note").textContent = "";
  useSpeaker().then(chime);
});
byId("try-sound").addEventListener("click", () => chime());

byId("lend").addEventListener("change", event => ask(`/choice/lend/${event.target.checked ? "yes" : "no"}`, { method: "PUT" }).then(showStatus));
async function chime() { // two soft notes
  const { audio } = speakers(), sound = audio.createBuffer(1, audio.sampleRate * 0.9, audio.sampleRate), wave = sound.getChannelData(0);
  for (let i = 0; i < wave.length; i++) {
    const at = i / audio.sampleRate;
    wave[i] = 0.18 * Math.sin(at * 2 * Math.PI * 523) * Math.exp(-at * 6) + (at > 0.18 ? 0.18 * Math.sin(at * 2 * Math.PI * 784) * Math.exp(-(at - 0.18) * 6) : 0);
  }
  await playSound(sound);
}

async function startListening(quietly = false) { // quietly: only wait for the name "Cauta"
  const chosen = await chosenMicrophone(), webcam = isAway(chosen);
  if (!webcam && !navigator.mediaDevices) {
    return setState("idle", "This browser allows the microphone only at http://localhost:8420 or on the Pi");
  }
  let stream;
  try {
    if (!webcam) stream = await openMicrophone();
  } catch {
    return setState("idle", quietly ? "Ready" : "The microphone is not allowed or not plugged in");
  }
  if (listening) return stream?.getTracks().forEach(track => track.stop()); // it was switched on meanwhile
  waiting = quietly;
  const audio = webcam ? null : new AudioContext({ sampleRate: 16000 });
  await audio?.audioWorklet.addModule("/web/mic.js");
  const line = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/listen?${new URLSearchParams({ page: PAGE, app: inApp ? 1 : 0, waits: quietly ? 1 : 0, mic: webcam ? chosen : "" })}`);
  const mic = audio && new AudioWorkletNode(audio, "mic");
  const source = audio?.createMediaStreamSource(stream);
  source?.connect(mic);
  listening = { line, audio, stream, source, mic, webcam }; // held here, or Safari's engine clears them away while they work
  byId("mic").setAttribute("aria-pressed", !waiting);
  watchPocket(stream?.getAudioTracks()[0]);
  if (!waiting) lastTalk = performance.now();
  justOpened = !waiting; // you pressed the button, so the first sentence is for Cauta
  mute(false);
  setState("idle", hint());
  if (!waiting) preparePhrases(); // waiting for the name must not load a voice
  const show = loud => { if (!playing) ring.loud = busy || muted || waiting ? 0 : Math.min(1, loud * 8); };
  if (mic) mic.port.onmessage = ({ data }) => {
    show(data.loud);
    if (line.readyState === WebSocket.OPEN && !onCall && !muted) line.send(data.sound); // also while it speaks, so you can interrupt
  };
  line.addEventListener("message", ({ data }) => {
    const news = JSON.parse(data), { partial, final, error } = news;
    if ("loud" in news) return show(news.loud);
    if (news.through) return (byId("sound-note").textContent = `Listening through the ${news.through === "Webcam" ? "webcam" : news.through} now.`);
    if (error) { // the ears are starting again, or a cable is out: it waits for its name again as soon as they are back
      const quietly = waiting;
      stopListening();
      setTimeout(waitForName, 4000);
      return quietly ? undefined : setState("idle", error);
    }
    if (news.elsewhere) { stopListening(); setTimeout(waitForName, 60000); return setState("idle", "Cauta's Mac app is listening"); }
    if (news.interrupt) return cutIn();
    if (news.perhaps) { // it may be you: quieter at once, and back to normal if it was not
      if (!playing) return;
      turnTo(0.15);
      clearTimeout(quiet);
      quiet = setTimeout(() => turnTo(1), 900);
      return;
    }
    if (news.other) {
      if (!busy && !waiting) { byId("hear").textContent = ""; setState("idle", "Listening. Someone else spoke, so I ignored it"); }
      return;
    }
    if ("call" in news) {
      onCall = news.call;
      byId("hear").textContent = "";
      return setState("idle", onCall ? `You're in a call (${onCall}), so I'm not listening` : hint());
    }
    if (news.tested || news.report) return void testing?.(news);
    if (news.learned) return learned(news);
    if (byId("learn").open || byId("test").open) return;
    heard(partial ?? "", final, (news.alike ?? 1) >= 0.3); // a yes needs a voice that fits; the name alone is not enough
  });
  line.addEventListener("open", () => { if (byId("learn").open) line.send("learn"); else if (!waiting) { line.send("mine"); wakeVoice(); } mood(); });
  line.addEventListener("close", () => { // the Pi restarted, or the network blinked: keep listening
    if (listening?.line !== line) return;
    const onlyName = waiting;
    stopListening();
    if (byId("learn").open) return;
    if (!onlyName) setState("idle", "Lost the line. Trying again");
    setTimeout(() => listening || startListening(onlyName), 2500);
  });
  if (!audio) return;
  if (audio.state === "suspended" && inApp) inApp.postMessage("wake");
  else if (audio.state === "suspended") { // the browser wants one click before it lets a page listen
    setState("idle", waiting ? "Click once, then “Cauta” wakes me" : "Click anywhere to start listening");
    for (const act of ["pointerdown", "keydown"]) addEventListener(act, () => audio.state === "suspended" && audio.resume().then(() => setState("idle", hint())), { once: true });
  }
}

const plain = words => words.toLowerCase().replace(/[^a-z' ]/g, " ").split(/\s+/).filter(Boolean);
// Its own voice can come back through the microphone. Then most of the words are ones it just said.
function isEcho(words) {
  const mine = new Set(spokenLately);
  return words.filter(word => mine.has(word)).length > words.length * 0.7;
}
const NAMED = /\bcauta\b/i, HALT = /^(hey |ok(ay)? )?(cauta[, ]*)?(please )?(stop|wait|pause|shut up|be quiet|quiet|enough|hold on|never ?mind|cancel)( it| that| talking| please| now)*$/i;
// "Okay. Bye.", "alright, good night", "thanks, that's all": the talk ends, and it waits for its name again.
const BYE = /^((ok|okay|alright|right|yeah|no|cool|thanks|thank you|cauta|and|so|well) )*(stop listening|good ?bye|bye( bye)*|good ?night|see you( later| soon| tomorrow)?|talk to you later|that's (all|it)|that is all|go to sleep|close yourself|you can (go|sleep|close)( now)?)( (for now|now|then|cauta|buddy|bro|man|thanks|thank you|bye))*$/;
const NOTED = /^((ok|okay|alright|right|cool|nice|hmm|hm|mm|mhm|ah|oh|yeah|good|fine|great)( |$))+$/;
let answered = ""; // its last answer
let notForMe = 0; // how many sentences in a row were not meant for it
// A sentence that asks for something. Without your name for it, anything else said long after you last talked
// never leaves your machines.
const ASKS = /^(so |and |ok(ay)? |hey |um |uh |well |right |please )*(what|who|when|where|why|how|which|can you|could you|would you|will you|is it|is there|are there|does|did|tell|show|play|open|find|search|look|set|turn|remind|read|explain|convert|translate|write|make|add|start|send|check|give|take|zoom|follow|track|calculate|i need you to|i want you to|let's)\b/;
const WHEN = {
  smart: ["Smart", "Talk freely. It answers what is meant for it and ignores the rest. When it isn't sure, the quick model decides, so such a sentence does go to the cloud."],
  name: ["After “Cauta”", "Say “Cauta” first, then talk freely for a minute. Nothing else leaves your machines."],
  always: ["Everything", "It answers every sentence it hears."],
};
let when = localStorage.getItem("answer-when") ?? "smart", justOpened = false;
function meantForCauta(text) { // "yes", "no", or the seconds since you last talked when it isn't sure
  const since = Math.round((performance.now() - lastTalk) / 1000), together = busy || playing > 0 || since < 90;
  if (NAMED.test(text) || when === "always" || justOpened) return "yes";
  if (when === "name") return busy || playing || since < 60 ? "yes" : "no";
  return together || ASKS.test(text) ? Math.max(0, together ? Math.min(since, 89) : since) : "no";
}

// A talk begins: load the chosen voice now, so the first answer does not wait for it.
function wakeVoice() {
  if (naturalReady && listening?.line.readyState === WebSocket.OPEN) listening.line.send(`awake ${byId("voice").value.split("-")[1] ?? "turbo"}`);
}
const hint = () => waiting ? "Say “Cauta”" : "Listening";

// You talk over Cauta: it is silent at once, and what you say next is meant for it.
let cutInAt = -1e9, almost = 0;
// "No, wait..." is only the start of what you want to say. Cauta stays silent and waits for the rest.
const STARTING = /^((no|wait|stop|actually|sorry|um|uh|uhm|hm+|well|ok|okay|hey|cauta|hold on|but|so|and|i mean|listen|let me|one second|hang on)\b ?)+$/;
function cutIn() {
  if (!playing) return;
  cutInAt = performance.now();
  cutAt = nowSaying;
  hush();
  byId("hear").textContent = "";
  byId("log").lastElementChild?.classList.add("cut");
  setState(document.body.dataset.state, "Go on, I'm listening");
}
// The start of your sentence can still hold a few of Cauta's last words. Take those away.
function withoutEcho(text) {
  const parts = text.split(/\s+/), mine = ` ${spokenLately.join(" ")} `;
  for (let n = Math.min(8, parts.length - 1); n > 1; n--) {
    if (mine.includes(` ${plain(parts.slice(0, n).join(" ")).join(" ")} `)) return parts.slice(n).join(" ");
  }
  return text;
}
// The name at the start or the end of a sentence wakes it. In the middle it must be a call ("please, Cauta, turn...")
// or stand in a request. Otherwise it is only talk about Cauta.
const WAKES = /^(\w+ ){0,2}cauta\b|\bcauta( please)?$/, CALLS = /[.,!?] (hey |hi |ok |okay )?cauta\b[.,!?]/i;

// Words arrive while you speak. final is the whole sentence, once you have finished.
function heard(partial, final, sure = true) {
  const broke = performance.now() - cutInAt < 15000; // you have just talked over it
  if (broke && final) final = withoutEcho(final);
  const words = plain(final ?? partial), text = words.join(" ");
  if (!words.length) return;
  if (waiting) {
    if (!WAKES.test(text) && !broke && !(NAMED.test(text) && (CALLS.test(final ?? "") || ASKS.test(text)))) return;
    waiting = false;
    wokenByName = true;
    lastTalk = performance.now();
    byId("mic").setAttribute("aria-pressed", true);
    byId("hear").textContent = byId("tell").textContent = "";
    showTalk(true);
    inApp?.postMessage("woke");
    if (listening?.line.readyState === WebSocket.OPEN) listening.line.send("woke");
    setState("idle", "Listening");
    wakeVoice();
    preparePhrases();
  }
  clearTimeout(almost);
  const talkingNow = playing > 0, halt = HALT.test(text);
  if (talkingNow && (halt ? spokenLately.slice(-40).includes(words.at(-1)) : isEcho(words))) return;
  if (question) { // it waits for your yes. A yes counts only from a voice it knows
    if (final && NO.test(text)) question.answer("no");
    else if (final && YES.test(text) && sure) knowsVoice ? question.answer("yes") : setState("cloud", "Press Yes. By voice it works once I know your voice");
    if (final || YES.test(text) || NO.test(text)) return;
  }
  const meant = meantForCauta(text);
  if (meant === "no") {
    if (final) setState("idle", when === "name" ? "Say “Cauta” first" : "Listening. That wasn't for me");
    byId("hear").textContent = "";
    return;
  }
  // You talk while it speaks: it gets quieter at once, and stops after a second word.
  if (talkingNow) {
    turnTo(0.25);
    quiet = setTimeout(() => turnTo(1), 1200); // it was only a noise or a single word
    if (words.length > 1 || halt || final) cutIn();
  }
  byId("hear").textContent = final ?? partial;
  if (halt && (busy || talkingNow || broke)) {
    if (final) { cutInAt = -1e9; stopAnswer().then(() => setState("idle", hint())); setState("idle", "Stopped"); }
    return;
  }
  if (!final) return;
  if (broke && STARTING.test(text)) {
    setState("idle", "Go on, I'm listening");
    almost = setTimeout(() => sendNext(final, true, null), 3000); // nothing more came, so it was all you wanted to say
    return;
  }
  if (BYE.test(text)) return endTalk();
  if (NOTED.test(text) && !busy && !answered.endsWith("?")) { // only a nod: nothing to answer
    lastTalk = performance.now();
    return setState("idle", "Listening");
  }
  // You went on after a short pause: it stops, and answers both parts together.
  const goesOn = sentText && ((busy && performance.now() - sentAt < 2500) || (broke && cutInAt - sentAt < 3500));
  if (goesOn) cutAt = ""; // it was too early, not interrupted
  // Talking over it does not mean that you talk to it: on the phone you go on with your call. So the model judges that too.
  const unsure = meant === "yes" || (goesOn && sentOverheard === null) ? null : meant;
  justOpened = false;
  cutInAt = -1e9;
  if (unsure === null) lastTalk = performance.now();
  if (/^(hey |hi |ok |okay |hello )?cauta$/.test(text)) { setState("idle", "Yes? I'm listening"); return chime(); }
  sendNext(goesOn ? `${sentText} ${final}` : final, true, unsure);
}

function stopListening() {
  const open = listening;
  listening = null;
  waiting = false;
  onCall = "";
  byId("mic").setAttribute("aria-pressed", false);
  ring.loud = 0;
  open?.stream?.getTracks().forEach(track => track.stop());
  open?.audio?.close();
  open?.line.close();
  stayAwake();
  setState("idle", "Ready");
}

/* ---- The voice window. It keeps listening until you end it, also small or on top of other apps. ---- */

let muted = false;
function mute(on) {
  muted = on;
  byId("mute").setAttribute("aria-pressed", on);
  byId("mute").querySelector("span").textContent = on ? "Unmute" : "Mute";
  byId("mute").querySelector("use").setAttribute("href", on ? "#i-micoff" : "#i-mic");
  if (listening?.line.readyState === WebSocket.OPEN) listening.line.send(on ? "mute" : "unmute");
  if (listening) { ring.loud = 0; setState(document.body.dataset.state, on ? "Muted" : hint()); }
}
function showTalk(on) {
  byId("talk").hidden = !on;
  document.body.classList.toggle("talking", on && !apart);
  placeRing();
  if (!on) inApp?.postMessage("slept");
}
async function beginTalk() {
  showTalk(true);
  byId("hear").textContent = byId("tell").textContent = "";
  if (waiting) stopListening();
  wokenByName = false;
  if (!listening) await startListening();
}
function endTalk() {
  hush();
  if (listening?.line.readyState === WebSocket.OPEN) listening.line.send("free"); // now the other devices may hear you again
  apart?.close();
  showTalk(false);
  stopListening();
  waitForName();
}

// On the normal screen it waits for its name. Until then nothing is shown, kept or sent to the cloud. Only one
// open page listens, or two would answer.
let wokenByName = false, holding = false;
async function waitForName() {
  if (!byId("auto-listen").checked || listening || !navigator.mediaDevices || !navigator.locks) return;
  const allowed = await navigator.permissions.query({ name: "microphone" }).catch(() => null);
  if (inApp ? !window.microphoneAllowed : allowed?.state !== "granted") return; // the first time, you press the ring and allow it
  if (!holding) {
    holding = await new Promise(told => navigator.locks.request("cauta-waits-for-its-name", { ifAvailable: true }, lock => {
      told(!!lock);
      return lock && new Promise(() => {}); // kept until this page closes
    }));
  }
  if (holding) { if (!listening) await startListening(true); } else setTimeout(waitForName, 15000);
}
setInterval(() => { // a talk that began with its name ends by itself after a quiet minute
  if (!wokenByName || !listening || waiting || busy || playing || question || performance.now() - lastTalk < 60000) return;
  wokenByName = false;
  apart?.close();
  showTalk(false);
  stopListening();
  waitForName();
}, 5000);
// The ring opens the voice window. While Cauta is speaking, it interrupts.
byId("mic").addEventListener("click", () => {
  if (playing) return hush();
  if (byId("talk").hidden || waiting) beginTalk(); else if (!listening) startListening(); else mute(!muted);
});
byId("mute").addEventListener("click", () => listening ? mute(!muted) : startListening());
byId("talk-end").addEventListener("click", endTalk);
byId("talk-small").addEventListener("click", () => showTalk(false));
addEventListener("keydown", event => {
  if (event.key === "Escape" && (playing || busy) && !document.querySelector("dialog[open], :popover-open")) { event.preventDefault(); stopAnswer(); setState("idle", "Stopped"); }
  if (event.key.toLowerCase() === "j" && (event.metaKey || event.ctrlKey)) { event.preventDefault(); listening && !waiting ? endTalk() : beginTalk(); }
});
function showWhen() {
  choose("answer-when", Object.keys(WHEN), when, key => WHEN[key][0], key => {
    keep("answer-when", when = key);
    showWhen();
  });
  byId("when-note").textContent = WHEN[when][1];
}
showWhen();
byId("auto-listen").checked = localStorage.getItem("wake") !== "no";
byId("auto-listen").addEventListener("change", event => {
  keep("wake", event.target.checked ? "yes" : "no");
  if (event.target.checked) waitForName(); else if (waiting) stopListening();
});

// In the Mac app, the empty places around the buttons move the window.
let grabbed = null;
function mayGrab(target) {
  if (target.closest("button, a, input, textarea, select, label, [tabindex]")) return false;
  return target === document.body || Boolean(target.closest("header, .rail, .talk-top"));
}
if (inApp) {
  addEventListener("pointerdown", event => { grabbed = event.button === 0 && mayGrab(event.target) ? [event.screenX, event.screenY] : null; });
  addEventListener("pointermove", event => {
    if (!grabbed || !(event.buttons & 1) || Math.hypot(event.screenX - grabbed[0], event.screenY - grabbed[1]) < 3) return;
    grabbed = null; // a click stays a click: only moving counts
    inApp.postMessage("drag");
  });
}

// Chrome can float a small window above every other app. The voice window moves into it, and back.
byId("talk-pin").hidden = !inApp && !("documentPictureInPicture" in window);
byId("talk-pin").addEventListener("click", async () => {
  if (inApp) return inApp.postMessage("pin");
  const talk = byId("talk");
  try {
    apart = await documentPictureInPicture.requestWindow({ width: 340, height: 560 });
  } catch (error) {
    return (byId("when-note").textContent = `The small window did not open: ${error.message}`);
  }
  const page = apart.document;
  page.title = "Cauta";
  page.head.append(Object.assign(page.createElement("link"), { rel: "stylesheet", href: `${location.origin}/web/style.css` }));
  page.body.className = "pip";
  page.body.append(document.querySelector("svg[hidden]").cloneNode(true), talk);
  document.body.classList.remove("talking");
  showTheme();
  ring.restart();
  apart.addEventListener("pagehide", () => { // closed: back into the page
    document.body.insertBefore(talk, document.querySelector("main"));
    apart = null;
    showTalk(!talk.hidden);
  });
});

/* ---- Reminders ---- */

async function showReminders(list) {
  list ??= await (await ask("/reminders")).json();
  byId("coming").hidden = !list.length;
  byId("reminders").replaceChildren(...list.map(reminder => {
    const row = make("li"), words = make("span", "", reminder.text.replace(/^Your (timer for .*) is done$/, (_, timer) => title(timer))), away = make("button", "icon");
    const due = new Date(reminder.due), today = due.toDateString() === new Date().toDateString();
    words.append(make("small", "", due.toLocaleString([], { ...(today ? {} : { weekday: "short", day: "numeric", month: "short" }), hour: "2-digit", minute: "2-digit" }) + (reminder.repeat ? `, ${reminder.repeat}` : "")));
    const svg = CHECK.cloneNode(true);
    svg.firstChild.setAttribute("href", "#i-close");
    away.append(svg);
    away.setAttribute("aria-label", `Cancel: ${reminder.text}`);
    away.addEventListener("click", async () => showReminders(await (await ask(`/reminders/${reminder.id}`, { method: "DELETE" })).json()));
    row.append(words, away);
    return row;
  }));
}
function listenForNews() {
  const line = new EventSource(`/news?page=${PAGE}`);
  let version = "";
  line.addEventListener("version", ({ data }) => { // Cauta was updated: take the new page as soon as nothing is going on
    if (version && version !== data) {
      const fresh = setInterval(() => {
        if (busy || playing || question || box.value || (listening && !waiting) || document.querySelector("dialog[open]")) return;
        clearInterval(fresh);
        location.reload();
      }, 1000);
    }
    if (version) shareChoices().catch(() => {}); // the line was gone for a moment: was another voice chosen meanwhile?
    version = data;
  });
  line.addEventListener("message", ({ data }) => {
    const news = JSON.parse(data), { text, due, missed } = news;
    if (news.choices) return follow(news.choices);
    if (news.chat) return catchUp();
    if (news.job) return showWork(news.job);
    if (news.morning) return void (busy || playing || box.value || (listening && !waiting) || openChat());
    const card = make("div", "reminder"), words = make("span", "", text), svg = CHECK.cloneNode(true);
    words.append(make("small", "", `${missed ? "While you were away, " : ""}${new Date(due).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}`));
    card.append(svg, words);
    if (!byId("welcome").hidden) byId("welcome").append(card); else byId("log").append(card);
    toBottom();
    showReminders();
    if (missed) return;
    chime();
    lastTalk = performance.now(); // you may answer without saying its name
    if (isSpeaking() || (listening && !waiting)) { talking = true; say(`${text}.`.replace(/\.\.$/, ".")); }
  });
}

/* ---- Comparing the voices ---- */

async function findVoices() {
  onMac = await ask("/voices").then(reply => reply.json()).catch(() => null);
  listVoices();
}
byId("compare-open").addEventListener("click", async () => {
  byId("sound-menu").hidePopover();
  byId("compare").showModal();
  await findVoices();
  byId("compare-list").replaceChildren(...offered().map(([name, choice, about]) => {
    const row = make("div", "voice"), play = make("button", "play"), use = make("button", "use", "Use"), facts = make("small", "", about);
    play.setAttribute("aria-label", `Play ${name}`);
    const icon = on => (play.innerHTML = `<svg><use href="#${on ? "i-stop" : "i-sound"}"/></svg>`);
    icon(false);
    play.addEventListener("click", async () => {
      const stopping = play.dataset.on;
      hush();
      if (stopping) return;
      const { signal } = stopTalking;
      play.dataset.on = "yes";
      icon(true);
      facts.textContent = "Making it…";
      const speech = makeSpeech(byId("compare-words").value, signal, "", choice);
      playing += 1;
      try {
        await playSpeech(speech, signal);
        if (speech.first) facts.textContent = `First sound after ${time(speech.first)} · made ${(speech.seconds * 1000 / speech.took).toFixed(1)} times as fast as it speaks`;
      } catch (error) {
        facts.textContent = error.message;
      }
      if (signal.aborted) facts.textContent = about; else { playing -= 1; mood(); }
      delete play.dataset.on;
      icon(false);
    });
    use.addEventListener("click", () => {
      keep("voice", choice);
      phrases.clear();
      byId("voice").value = choice;
      mark();
    });
    row.dataset.choice = choice;
    row.append(play, make("strong", "", name), use, facts);
    return row;
  }));
  mark();
});
function mark() {
  const now = localStorage.getItem("voice") ?? NATURAL;
  for (const row of byId("compare-list").children) {
    const chosen = row.dataset.choice === now, use = row.querySelector(".use");
    use.textContent = chosen ? "In use" : "Use";
    use.classList.toggle("chosen", chosen);
  }
}
byId("compare").addEventListener("close", () => hush());

/* ---- May it see the Mac's screen? Only you can allow that, in macOS itself. ---- */

async function showScreen(method = "GET") {
  const note = byId("screen-detail");
  try {
    const may = await (await ask("/screen", { method })).json(), all = may.accessibility && may.screen;
    note.textContent = all
      ? "Allowed. Cauta looks only when a task needs it, and stops when you move the mouse. It never touches passwords, Claude or its own Yes button."
      : `Not allowed yet: ${[may.accessibility || "Accessibility", may.screen || "Screen & System Audio Recording"].filter(n => n !== true).join(" and ")}. Switch on “Cauta Hands” in System Settings, Privacy & Security.`;
    byId("screen-ask").hidden = all;
  } catch (error) {
    note.textContent = error.message;
  }
}
byId("screen-ask").addEventListener("click", () => showScreen("POST"));

/* ---- Your own voice ---- */

const TO_READ = [
  "Good morning. I slept quite well, and now I'd like to plan the day with you.",
  "Could you play some music, and then show me what's new in science this week?",
  "I think the best way to learn something is to build it with your own hands.",
  "Remind me to call my friend on Thursday, just after lunch, if it isn't raining.",
  "Right, that's enough for now. Let's have a look at this together tomorrow.",
];
byId("learn-voice").addEventListener("click", async () => {
  if (byId("learn-voice").dataset.known) {
    if (confirm("Forget my voice? Cauta will then listen to everyone again.")) await ask("/voice-print", { method: "DELETE" });
    return showStatus();
  }
  teach();
});
byId("learn-webcam").addEventListener("click", teach);
byId("reach").addEventListener("change", event => ask(`/choice/reach/${event.target.value}`, { method: "PUT" }).then(showStatus));
async function teach() { // through the microphone that is chosen now
  byId("sound-menu").hidePopover();
  hush();
  stopListening();
  learned({ learned: 0 });
  byId("learn").showModal();
  await startListening();
  if (!listening) byId("learn-line").textContent = byId("state").textContent;
}
function learned({ learned, enough }) {
  document.querySelectorAll("#learn-dots li").forEach((dot, i) => dot.classList.toggle("done", i < learned));
  byId("learn-line").textContent = enough ? "Thank you. I know your voice now." : TO_READ[learned];
  if (enough) { setTimeout(() => byId("learn").close(), 1800); showStatus(); }
}
byId("learn").addEventListener("close", () => listening?.line.readyState === WebSocket.OPEN && listening.line.send("done"));
byId("keep-voice").addEventListener("change", event => ask(`/choice/keep_voice/${event.target.checked ? "yes" : "no"}`, { method: "PUT" }).then(showStatus));
let knowsVoice = false;
const DIARY = {
  off: ["Off", "Nothing is noted."],
  private: ["Only on my Pi", "Which app is in front, and in Chrome the page, the site and what you search for. Never private windows, sign-in pages, banks, mail or messages. No model sees it. Each day gets a page in Memory."],
  shared: ["Cauta may use it", "The same, and Claude or Gemini may read it to help you, so it then goes to the cloud. In the evening you get the day in short and ideas for tomorrow."],
};
byId("nudge").addEventListener("change", event => ask(`/choice/nudge/${event.target.checked ? "yes" : "no"}`, { method: "PUT" }).then(showStatus));
function showDiary({ backup_trouble: waits, nudge, diary, diary_drive: drive, diary_trouble: trouble }) {
  fill("diary", Object.keys(DIARY), diary, value => DIARY[value][0]);
  byId("diary-note").textContent = DIARY[diary][1] + (trouble && diary !== "off" ? ` Right now it can't look: ${trouble}` : "");
  byId("diary-drive").checked = drive === "yes";
  byId("nudge").checked = nudge === "yes";
  byId("drive-note").hidden = !(waits && drive === "yes");
  byId("drive-note").textContent = `The copy is waiting: ${waits}`;
  byId("diary-more").hidden = diary === "off";
}
byId("diary-drive").addEventListener("change", event => ask(`/choice/diary_drive/${event.target.checked ? "yes" : "no"}`, { method: "PUT" }).then(showStatus));
byId("diary-forget").addEventListener("click", async () => {
  if (!confirm("Take the last hour out of your diary? It can't be brought back.")) return;
  await ask("/diary?hours=1", { method: "DELETE" });
  byId("diary-note").textContent = "The last hour is gone.";
});

function showVoice({ knows_voice: known, knows_webcam_voice: knownThere, reach, keep_voice: keep, lend, recordings }) {
  knowsVoice = known;
  byId("learn-voice").textContent = known ? "Forget my voice" : "Teach it my voice";
  byId("learn-voice").dataset.known = known ? "yes" : "";
  byId("learn-note").textContent = known ? "Only your voice is answered." : "Five sentences, about a minute. Until then it listens to everyone.";
  byId("keep-voice").checked = keep === "yes";
  byId("lend").checked = lend === "yes";
  byId("reach").value = reach;
  byId("reach-row").hidden = !isAway(localStorage.getItem("microphone"));
  byId("learn-webcam").hidden = !known;
  byId("learn-webcam").textContent = knownThere ? "Teach it again through the webcam" : "Teach it my voice through the webcam";
  byId("keep-note").textContent = `${recordings.sentences} ${recordings.sentences === 1 ? "sentence" : "sentences"} (${recordings.minutes} minutes) kept on your Pi. Only what you say to Cauta.`;
}

/* ---- Memory and files ---- */

let openFile = "me.md";
async function openMemory(name = "me.md") {
  if (!byId("memory").open) byId("memory").showModal();
  const files = await (await ask("/memory")).json();
  const groups = [
    ["You", files.filter(file => !file.name.includes("/"))],
    ["Files", files.filter(file => file.name.startsWith("files/"))],
    ["Diary", files.filter(file => file.name.startsWith("diary/")).reverse()],
    ["Conversations", files.filter(file => file.name.startsWith("days/")).reverse()],
  ];
  byId("files").replaceChildren(...groups.flatMap(([heading, list]) => !list.length ? [] : [make("h3", "", heading), ...list.map(file => {
    const names = { "me.md": "About me", "now.md": "What we're working on", "diary/habits.md": "What I've learned about your days" };
    const button = make("button", "", names[file.name] ?? file.name.replace(/^\w+\//, "").replace(/\.md$/, ""));
    button.setAttribute("aria-current", file.name === name);
    button.addEventListener("click", () => openMemory(file.name));
    return button;
  })]));
  const address = `/memory/file?name=${encodeURIComponent(name)}`;
  openFile = name;
  byId("file-text").value = await (await ask(address)).text();
  editFile(false);
  byId("file-view").scrollTop = 0;
  byId("file-edit").hidden = /^(days|diary)\//.test(name);
  byId("file-remove").hidden = !name.startsWith("files/");
  byId("file-download").href = address;
  byId("file-download").download = name.split("/").pop();
  byId("file-note").textContent = name === "me.md" ? "Every model reads this. Cauta adds to it after conversations, and you can change it at any time."
    : name === "diary/habits.md" ? "Written again every evening from your diary." : name.startsWith("diary/") ? "What you did on your Mac that day. It is kept on your Pi." : name.startsWith("days/") ? "Everything you and Cauta said that day." : "You and Cauta can both change this file.";
}
// A file is shown nicely, and as plain text only while you change it.
function editFile(on) {
  const text = byId("file-text").value;
  write(byId("file-view"), text.replace(/^#+ .*\n+(?=#|\s*$)/gm, heading => openFile === "me.md" && !/^# /.test(heading) ? "" : heading));
  if (!text.trim()) byId("file-view").append(make("p", "quiet", "Nothing here yet."));
  byId("file-view").hidden = on;
  byId("file-text").hidden = byId("file-save").hidden = !on;
  byId("file-edit").hidden = on;
  if (on) byId("file-text").focus();
}
byId("file-edit").addEventListener("click", () => editFile(true));
byId("open-memory").addEventListener("click", () => openMemory());
byId("file-save").addEventListener("click", async () => {
  await ask(`/memory/file?name=${encodeURIComponent(openFile)}`, { method: "PUT", body: byId("file-text").value });
  editFile(false);
  byId("file-note").textContent = "Saved.";
});
byId("file-remove").addEventListener("click", async () => {
  if (!confirm(`Remove ${openFile.replace("files/", "")}?`)) return;
  await ask(`/memory/file?name=${encodeURIComponent(openFile)}`, { method: "DELETE" });
  openMemory();
});

/* ---- Settings panel ---- */

const about = {
  auto: "Judges each question by its meaning", haiku: "Simplest, uses the least", sonnet: "Quick and careful", opus: "Deepest thinking",
  helium: "Google, quick", hydrogen: "Google, deeper",
};
const CONTROL = {
  ask: "Cauta asks before it runs any script or command.",
  full: "Cauta acts at once. It asks only before it deletes something or spends money, and if a website, not you, gave it the idea to send something.",
};
const title = word => word[0].toUpperCase() + word.slice(1);

// One row of buttons where one is chosen.
function choose(id, values, chosen, words, picked, notes = {}) {
  byId(id).replaceChildren(...values.map(value => {
    const button = make("button", "", words(value));
    button.setAttribute("role", "radio");
    button.setAttribute("aria-checked", value === chosen);
    if (notes[value]) button.append(make("small", "", notes[value]));
    if (byId(id).matches(".choices")) button.append(CHECK.cloneNode(true));
    button.addEventListener("click", () => picked(value));
    return button;
  }));
}
// Here choosing saves it on the Pi at once.
function fill(id, values, chosen, words, notes) {
  choose(id, values, chosen, words, async value => {
    await ask(`/choice/${id}/${value}`, { method: "PUT" }).catch(error => (byId("state").textContent = error.message));
    showStatus();
  }, notes);
}
const CHECK = document.createElementNS("http://www.w3.org/2000/svg", "svg");
CHECK.append(document.createElementNS("http://www.w3.org/2000/svg", "use"));
CHECK.firstChild.setAttribute("href", "#i-check");

// How full the conversation is. Claude Code summarises the older part long before it is full.
function showFull({ used, room } = {}) {
  byId("full").style.width = `${used ? Math.max(1.5, Math.min(100, used / 1200)) : 0}%`;
  byId("full-note").textContent = !used ? "Measured in quiet moments." : `${Math.round(used / 1000)} thousand of 120 thousand tokens. Then the older part is summarised by itself.`;
}

function tag(id, words, kind = "") {
  byId(id).textContent = words;
  byId(id).className = `tag ${kind}`;
}

for (const name of ["name", "town", "accent", "chrome"]) byId(`your-${name}`).addEventListener("change", async event => {
  await ask("/owner", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ [name]: event.target.value }) }).catch(error => (byId("your-note").textContent = error.message));
  showStatus();
});

// The people whose faces the live camera recognises
async function showPeople(note = "") {
  const { ready, names } = await (await ask("/faces")).json();
  byId("people").hidden = !ready;
  if (note) byId("people-note").textContent = note;
  byId("people-list").replaceChildren(...names.map(name => {
    const row = make("div", "person", ""), remove = make("button", "", "Forget");
    remove.setAttribute("aria-label", `Forget ${name}`);
    remove.addEventListener("click", async () => {
      if (!confirm(`Forget ${name}'s face?`)) return;
      await ask(`/faces/${encodeURIComponent(name)}`, { method: "DELETE" });
      showPeople(`I forgot ${name}'s face.`);
    });
    row.append(make("span", "", name), remove);
    return row;
  }));
}
byId("people-add").addEventListener("click", () => byId("people-file").click());
for (const [button, order] of [["keys-pair", "connect"], ["keys-now", "now"]]) {
  byId(button).addEventListener("click", async () => {
    const reply = await fetch(`/phone-music/${order}`, { method: "POST" }).catch(() => null);
    byId("keys-note").textContent = !reply ? "No line to your Pi just now." : reply.ok ? (await reply.json()).text : await reply.text();
  });
}
byId("people-file").addEventListener("change", async event => {
  const file = event.target.files[0];
  event.target.value = "";
  const name = file && prompt("Who is it?")?.trim();
  if (!name) return;
  try {
    const image = await createImageBitmap(file), part = Math.min(1, 1024 / Math.max(image.width, image.height));
    const canvas = Object.assign(document.createElement("canvas"), { width: image.width * part, height: image.height * part });
    canvas.getContext("2d").drawImage(image, 0, 0, canvas.width, canvas.height);
    await ask("/faces", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name, picture: canvas.toDataURL("image/jpeg", .85).split(",")[1] }) });
    showPeople(`I'll know ${name} from now on. Two or three more pictures in other light make it surer.`);
  } catch (error) { byId("people-note").textContent = error.message; }
});

async function showStatus() {
  try {
    const status = await (await ask("/status")).json();
    const claude = status.claude;
    tag("claude-state", claude.state, claude.state === "ready" ? "" : "off");
    byId("claude-detail").textContent = claude.state !== "ready" ? "Questions can't go to Claude now."
      : `${claude.plan ?? "Unknown"} plan` + (claude.ends ? `, sign in again by ${new Date(claude.ends).toLocaleDateString([], { dateStyle: "medium" })}` : "");
    fill("model", status.models, status.model, title, about);
    fill("effort", status.efforts[status.model], status.effort, value => ({ xhigh: "Higher" })[value] ?? title(value));
    byId("effort-note").textContent = status.model === "auto"
      ? "Sonnet always starts. Your choice counts when Opus takes over."
      : `These are the levels ${title(status.model)} really has. More effort means better thinking and a longer wait.`;
    showFull(status.context);
    fill("control", ["ask", "full"], status.control, value => value === "ask" ? "Ask me first" : "Full control");
    byId("control-note").textContent = CONTROL[status.control];
    for (const name of ["name", "town", "accent", "chrome"]) if (document.activeElement !== byId(`your-${name}`)) byId(`your-${name}`).value = status[name] ?? "";
    byId("model-name").textContent = title(status.model);
    const gemini = status.gemini.state;
    tag("gemini-state", gemini, gemini === "signed in" ? "" : "off");
    byId("gemini-detail").textContent = gemini === "signed in" ? "Signed in. Choose Helium or Hydrogen, or say \"ask Gemini\"."
      : gemini === "signed out" ? "Sign in to use it." : "Google's Antigravity program isn't answering.";
    tag("pi-state", "online");
    showCamera(status.camera);
    naturalReady = status.voice;
    if (naturalReady && !onMac) findVoices();
    listVoices();
    if (isSpeaking() || (listening && !waiting)) preparePhrases();
    tag("mac-state", status.mac ? status.control === "full" ? "full control" : "asks first" : "not connected", status.mac ? "" : "off");
    tag("voice-state", status.voice ? "on your Mac" : "not connected", status.voice ? "" : "off");
    tag("ears-state", status.ears ? `on your ${status.ears}` : "not connected", status.ears ? "" : "off");
    showVoice(status);
    showDiary(status);
    byId("open-light").hidden = !status.light;
    byId("pi-detail").textContent = status.pi_heat ? `Running Cauta at ${status.pi_heat} °C.` : "Running Cauta.";
    byId("usage").replaceChildren(...(status.used_today.length
      ? status.used_today.map(use => make("p", "", `${use.backend[0].toUpperCase() + use.backend.slice(1)}: ${use.questions} ${use.questions === 1 ? "question" : "questions"}, ${use.tokens_in.toLocaleString()} tokens read, ${use.tokens_out.toLocaleString()} written`))
      : [make("p", "", "No questions to a model yet.")]));
    return status;
  } catch (error) {
    tag("pi-state", "no answer", "off");
    setState("idle", "Cannot reach Cauta");
  }
}

// Each menu opens under its own button.
for (const name of ["model", "sound"]) {
  byId(`${name}-menu`).addEventListener("beforetoggle", event => {
    const button = byId(`${name}-button`).getBoundingClientRect();
    event.target.style.right = `${Math.max(16, Math.min(innerWidth - button.right, innerWidth - 352))}px`;
    event.target.style.top = `${button.bottom + 10}px`;
  });
}

// The light in the room.
const LAMPS = { "warm white": "#ffd9a0", white: "#fff4e0", "cold white": "#e3efff", red: "#ff3b30", orange: "#ff8a1f", yellow: "#ffd60a",
  green: "#30d158", turquoise: "#2ee6b8", cyan: "#3fd8ff", blue: "#3b5bff", purple: "#9b4dff", pink: "#ff6fb5" };
let lampAsked = 0; // only the newest answer counts, so the slider does not jump back
let lamps = {}, only = "", scenes = null; // how all of them shine, the one you chose ("" is all), and every scene
function showLamp(all) {
  lamps = all;
  const each = all.lamps ?? [];
  if (!each.some(one => one.name === only)) only = "";
  const lamp = each.find(one => one.name === only) ?? all, lost = lamp.there === false;
  byId("light-key").hidden = !all.locked;
  byId("light-lamps").hidden = each.length < 2;
  byId("light-lamps").replaceChildren(...(each.length > 1 ? [{ name: "", look: "", on: all.on }, ...each] : []).map(one => {
    const button = make("button", one.there === false ? "lost" : "", one.name || "All");
    button.setAttribute("role", "radio");
    button.setAttribute("aria-checked", one.name === only);
    button.prepend(make("i"));
    button.style.setProperty("--lamp", !one.on ? "transparent" : one.look || `conic-gradient(${[...each.filter(lit => lit.on), each.find(lit => lit.on)].map(lit => lit.look).join(", ")})`);
    if (one.there === false) button.title = "Does not answer. Is it switched on at the wall?";
    button.addEventListener("click", () => { only = one.name; showLamp(lamps); });
    return button;
  }));
  byId("light-edit").hidden = !only;
  byId("light-note").textContent = lost ? `${only} does not answer. Is it switched on at the wall?` : "";
  byId("light-pace").hidden = !(lamp.on && lamp.scene && scenes?.find(one => one.name === lamp.scene)?.moves);
  byId("light-speed").value = lamp.speed ?? 100;
  byId("light-fast").textContent = `${lamp.speed ?? 100}%`;
  if (lamp.kelvin) byId("light-warm").value = lamp.kelvin;
  byId("light-more").hidden = !each.length;
  for (const button of byId("light-scenes").querySelectorAll("button")) button.setAttribute("aria-checked", Boolean(lamp.on && button.dataset.scene === lamp.scene));
  if (lost) return;
  byId("light-on").checked = lamp.on;
  byId("light-menu").classList.toggle("off", !lamp.on);
  byId("open-light").classList.toggle("on", lamp.on);
  byId("light-bright").value = lamp.brightness;
  byId("light-now").textContent = `${lamp.brightness}%`;
  for (const button of byId("light-colours").children) button.setAttribute("aria-checked", Boolean(lamp.colour) && button.title === title(lamp.colour));
}
async function showScenes() {
  if (scenes) return;
  scenes = await (await ask("/light/scenes")).json();
  const groups = Object.groupBy(scenes, scene => scene.group);
  byId("light-scenes").replaceChildren(...Object.entries(groups).flatMap(([name, group]) => {
    const tiles = make("div", "scenes");
    tiles.setAttribute("role", "radiogroup");
    tiles.setAttribute("aria-label", name);
    tiles.append(...group.map(scene => {
      const button = make("button", scene.moves ? "moves" : "", title(scene.name));
      button.dataset.scene = scene.name;
      button.setAttribute("role", "radio");
      button.style.setProperty("--a", scene.looks[0]);
      button.style.setProperty("--b", scene.looks[1]);
      button.style.setProperty("--c", scene.looks[2] ?? scene.looks[0]);
      button.prepend(make("i"));
      button.addEventListener("click", () => lamp({ scene: scene.name }, scene.together));
      return button;
    }));
    return [make("h2", "", name), tiles];
  }));
}
async function lamp(wish, everywhere = false) {
  if (wish && everywhere) only = "";
  if (wish && only) wish.lamp = only;
  const mine = ++lampAsked;
  try {
    const options = wish && { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(wish) };
    const now = await (await ask("/light", options)).json();
    if (mine !== lampAsked) return;
    showLamp(now);
  } catch (error) {
    if (mine === lampAsked) byId("light-note").textContent = error.message;
  }
}
byId("light-colours").append(...Object.entries(LAMPS).map(([name, look]) => {
  const button = make("button");
  Object.assign(button, { title: title(name), onclick: () => lamp({ colour: name }) });
  button.style.setProperty("--lamp", look);
  button.setAttribute("role", "radio");
  button.setAttribute("aria-label", title(name));
  return button;
}));
const anyColour = make("label", "any");
anyColour.title = "Any colour";
anyColour.innerHTML = `<input type="color" value="#14ff78" aria-label="Any colour">`;
anyColour.firstChild.addEventListener("input", event => later(() => lamp({ colour: event.target.value })));
byId("light-colours").append(anyColour);
byId("light-on").addEventListener("change", event => lamp({ on: event.target.checked }));
let dimming = 0;
const later = act => { clearTimeout(dimming); dimming = setTimeout(act, 150); }; // while you drag, not at every step
byId("light-bright").addEventListener("input", event => {
  byId("light-now").textContent = `${event.target.value}%`;
  later(() => lamp({ brightness: Number(event.target.value) }));
});
byId("light-warm").addEventListener("input", event => later(() => lamp({ colour: `${event.target.value}K` })));
byId("light-speed").addEventListener("input", event => {
  byId("light-fast").textContent = `${event.target.value}%`;
  later(() => lamp({ speed: Number(event.target.value) }));
});
async function setUpLamps(what, wish) {
  try {
    const { names } = await (await ask(`/light/${what}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(wish) })).json();
    if (what !== "blink") await lamp();
    return names;
  } catch (error) { byId("light-note").textContent = error.message; }
}
const giveKey = async file => { if (await setUpLamps("find", { file })) byId("light-note").textContent = "Your lamps are ready."; };
byId("light-file").addEventListener("click", () => byId("light-files").click());
byId("light-files").addEventListener("change", async event => { const [file] = event.target.files; event.target.value = ""; if (file) giveKey(await file.text()); });
byId("light-key").addEventListener("submit", event => { event.preventDefault(); const typed = byId("light-typed"); giveKey(typed.value); typed.value = ""; });
byId("light-blink").addEventListener("click", () => setUpLamps("blink", { lamp: only }));
byId("light-rename").addEventListener("click", async () => {
  const name = prompt("What do you call this lamp?", only)?.trim();
  if (!name || name === only) return;
  const old = only;
  only = name;
  if (!await setUpLamps("name", { lamp: old, name })) only = old;
});
byId("light-menu").addEventListener("beforetoggle", event => {
  if (event.newState !== "open") return;
  const button = byId("open-light").getBoundingClientRect(); // beside the button; on a phone style.css puts it above the menu
  event.target.style.left = `${button.right + 18}px`;
  event.target.style.top = `${Math.max(48, Math.min(button.top - 20, innerHeight - 720))}px`;
  showScenes().catch(() => {}).then(() => lamp());
});

byId("open-live").addEventListener("click", () => showLive(!document.body.classList.contains("live")));
// Light, dark, or the same as your computer.
const systemLight = matchMedia("(prefers-color-scheme: light)");
function showTheme(theme = localStorage.getItem("theme") ?? "auto") {
  if (localStorage.getItem("theme") !== theme) keep("theme", theme);
  const light = theme === "light" || (theme === "auto" && systemLight.matches);
  for (const page of [document, apart?.document]) if (page) page.documentElement.dataset.theme = theme;
  ring.light = light;
  document.querySelector('meta[name="theme-color"]').content = light ? "#f7f8f7" : "#0b0d0c";
  byId("theme-button").querySelector("use").setAttribute("href", light ? "#i-moon" : "#i-sun");
  byId("theme-button").title = light ? "Switch to dark" : "Switch to light";
  byId("theme-button").onclick = () => showTheme(light ? "dark" : "light");
  choose("theme", ["auto", "light", "dark"], theme, value => value === "auto" ? "Like my computer" : title(value), showTheme);
}
systemLight.addEventListener("change", () => showTheme());
showTheme();

const small = matchMedia("(max-width: 62rem)"); // then Live lies over the page, and is not opened by itself
function showLive(on) {
  document.body.classList.toggle("live", on);
  byId("open-live").setAttribute("aria-pressed", on);
  if (!small.matches) localStorage.setItem("live", on ? "yes" : "no");
}
small.addEventListener("change", () => small.matches && showLive(false));
byId("live-close").addEventListener("click", () => showLive(false));
byId("state-button").addEventListener("click", () => showLive(!document.body.classList.contains("live")));
page.addEventListener("click", () => small.matches && showLive(false));
// On a small computer such as the Pi the background stands still, so the rest stays smooth.
if (navigator.hardwareConcurrency <= 4) document.body.classList.add("calm");
showLive((localStorage.getItem("live") ?? (innerWidth > 1200 ? "yes" : "no")) === "yes" && innerWidth > 992);

/* ---- Camera. It is on only while this window is open. ---- */

const view = byId("view");
view.addEventListener("load", () => {
  view.style.opacity = 1;
  byId("view-note").textContent = `Live, ${view.naturalWidth} × ${view.naturalHeight}`;
});
byId("view-large").addEventListener("click", () => document.fullscreenElement ? document.exitFullscreen() : view.parentElement.requestFullscreen());
view.addEventListener("error", async () => {
  view.style.opacity = 0; // no broken-picture sign
  if (!byId("camera").open) return;
  const stop = new AbortController(); // ask again, only to read the reason
  const reply = await fetch("/camera/live", { signal: stop.signal }).catch(() => null);
  byId("view-note").textContent = reply && !reply.ok ? await reply.text() : "The live view stopped. Close and open it again.";
  if (reply?.ok) stop.abort();
});
byId("open-camera").addEventListener("click", () => {
  byId("view-note").textContent = "Waking the camera…";
  view.src = `/camera/live?${document.body.classList.contains("calm") ? "calm&" : ""}${Date.now()}`;
  byId("camera").showModal();
  steering = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/camera/steer`);
  steering.addEventListener("message", event => showCamera(JSON.parse(event.data)));
  steering.addEventListener("close", event => { if (event.reason) byId("view-note").textContent = event.reason; });
});
byId("camera").addEventListener("close", () => { // this switches it off
  view.src = "data:,";
  hold();
  steering?.close();
});

let steering = null;
function showCamera(state) {
  view.style.transform = state.zoom > 100 ? `scale(${state.zoom / 100})` : "";
  byId("track").setAttribute("aria-pressed", state.tracking);
  byId("track").textContent = state.tracking ? "Stop following" : "Follow me";
  byId("track").dataset.move = state.tracking ? "untrack" : "track";
  byId("following").hidden = !state.tracking;
}
byId("following").addEventListener("click", () => steer("untrack"));

async function steer(direction, angles) {
  try {
    showCamera(await (await ask(`/camera/${direction}`, { method: "POST", body: angles && JSON.stringify(angles) })).json());
  } catch (error) {
    byId("view-note").textContent = error.message;
  }
}
document.querySelectorAll("[data-move]").forEach(button => button.addEventListener("click", () => steer(button.dataset.move)));

// Steering by hand. While something is held, the page says 12 times a second how fast to go; the Pi speeds the
// motors up and slows them down gently, and stops them when the page falls silent.
let held = null, repeat = 0;
function hold(speeds) {
  held = speeds ?? null;
  const say = () => steering?.readyState === WebSocket.OPEN && steering.send(JSON.stringify(held ?? {}));
  say();
  clearInterval(repeat);
  if (held) repeat = setInterval(say, 80);
}
const stick = byId("stick"), knob = stick.querySelector("b");
function moveKnob(x, y) { // from -1 to 1
  const far = Math.hypot(x, y);
  if (far > 1) { x /= far; y /= far; }
  knob.style.transform = `translate(${x * 95}%, ${y * 95}%)`;
  const gentle = n => Math.abs(n) < .06 ? 0 : Math.sign(n) * Math.abs(n) ** 1.7; // slow near the middle, for exact aiming
  hold({ right: gentle(x), up: -gentle(y) });
}
function letGo() {
  stick.classList.remove("held");
  knob.style.transform = "";
  hold();
}
stick.addEventListener("pointerdown", event => {
  stick.setPointerCapture(event.pointerId);
  stick.classList.add("held");
  followFinger(event);
});
function followFinger(event) {
  if (!stick.classList.contains("held")) return;
  const area = stick.getBoundingClientRect(), reach = area.width * .34;
  moveKnob((event.clientX - area.left - area.width / 2) / reach, (event.clientY - area.top - area.height / 2) / reach);
}
stick.addEventListener("pointermove", followFinger);
for (const end of ["pointerup", "pointercancel", "lostpointercapture"]) stick.addEventListener(end, letGo);

const ARROWS = { ArrowLeft: [-.55, 0], ArrowRight: [.55, 0], ArrowUp: [0, -.55], ArrowDown: [0, .55] }, pressed = new Set();
const useArrows = () => pressed.size ? moveKnob(...[...pressed].reduce(([x, y], key) => [x + ARROWS[key][0], y + ARROWS[key][1]], [0, 0])) : letGo();
byId("camera").addEventListener("keydown", event => {
  if (!ARROWS[event.key] || event.target.tagName === "INPUT") return;
  event.preventDefault();
  if (!event.repeat) { pressed.add(event.key); useArrows(); }
});
byId("camera").addEventListener("keyup", event => { if (pressed.delete(event.key)) useArrows(); });
addEventListener("blur", () => { pressed.clear(); if (held) letGo(); });

for (const button of document.querySelectorAll("[data-zoom]")) {
  button.addEventListener("pointerdown", event => { button.setPointerCapture(event.pointerId); hold({ zoom: Number(button.dataset.zoom) }); });
  for (const end of ["pointerup", "pointercancel"]) button.addEventListener(end, () => hold());
  button.addEventListener("click", event => event.detail || steer(button.dataset.zoom === "1" ? "in" : "out")); // the keyboard
}
let wheelOver = 0;
view.addEventListener("wheel", event => {
  event.preventDefault();
  if (!held) hold({ zoom: -Math.sign(event.deltaY) * .7 });
  clearTimeout(wheelOver);
  wheelOver = setTimeout(hold, 160);
}, { passive: false });
// The whole picture is about 58 degrees wide and 33 high, so a click says how far to turn, zoomed in or not.
view.addEventListener("click", event => {
  const x = event.offsetX / view.clientWidth - 0.5, y = event.offsetY / view.clientHeight - 0.5;
  steer("aim", { right: Math.round(x * 58), up: Math.round(-y * 33) });
});
// Any question about the picture. Your newest ones stay as buttons; the first is always "What do you see?".
const askView = byId("ask-view"), ownAsks = () => JSON.parse(localStorage.getItem("asks") ?? "[]");
const READY = ["What do you see?", "Read the words", "Translate it into English", "How do I use this?", "What am I holding?"];
function showAsks() {
  const own = ownAsks();
  askView.querySelector(".quick").replaceChildren(...[READY[0], ...own, ...READY.slice(1)].map((words, i) => {
    const one = make("button", i && i <= own.length ? "own" : "", words);
    one.type = "button";
    one.addEventListener("click", () => askAbout(words));
    return one;
  }));
}
function askAbout(words) {
  if (!READY.includes(words)) localStorage.setItem("asks", JSON.stringify([words, ...ownAsks().filter(one => one.toLowerCase() !== words.toLowerCase())].slice(0, 4)));
  askView.reset();
  byId("camera").close();
  sendNext(words, false, null, null, "room");
}
askView.addEventListener("submit", event => {
  event.preventDefault();
  const words = askView.querySelector("input").value.trim();
  if (words) askAbout(words);
});
byId("open-camera").addEventListener("click", showAsks);

/* ---- Conversations. Each has its own thread with every model, so you can go back and carry on. ---- */

function showTurns(commands) {
  hush();
  byId("log").replaceChildren();
  showWelcome(!commands.length);
  let day = "";
  for (const command of commands) {
    const name = command.received_at ? dayName(command.received_at, true) : "";
    if (name && name !== day) byId("log").append(make("p", "day", day = name));
    finishTurn(addTurn(command.text, false, command.received_at), command);
  }
  if (document.body.classList.contains("wide")) listChats().catch(() => {});
  document.querySelector("main").scrollTop = 1e9;
}
let opening = 0;
async function openChat(number) { // without a number: a new one
  const mine = ++opening; // only the last click counts
  for (const row of document.querySelectorAll("#chat-list .chat")) row.setAttribute("aria-current", row.dataset.chat === String(number)); // at once, before the Pi answers
  try {
    await stopAnswer();
    if (mine !== opening) return;
    await ask(`/conversations${number ? `/${number}` : ""}?page=${PAGE}`, { method: "POST" });
    if (mine !== opening) return;
    const turns = (await (await ask("/commands")).json()).reverse();
    if (mine !== opening) return;
    showTurns(turns);
    setState("idle", listening ? hint() : "Ready");
    byId("chats").close();
    showStatus();
    showGlance().catch(() => {});
    if (matchMedia("(hover: hover)").matches) box.focus(); // on a phone the keyboard would jump up
  } catch (error) {
    byId("state").textContent = error.message;
  }
}
byId("new").addEventListener("click", () => openChat());

function dayName(date, exact = false) {
  const days = Math.round((new Date().setHours(0, 0, 0, 0) - new Date(date).setHours(0, 0, 0, 0)) / 864e5);
  if (days < 2) return days < 1 ? "Today" : "Yesterday";
  if (exact) return new Date(date).toLocaleDateString([], { weekday: "long", day: "numeric", month: "long" });
  return days < 7 ? "This week" : new Date(date).toLocaleDateString([], { month: "long", year: "numeric" });
}
// With enough room the chats stand in the side panel, otherwise in a window of their own. It can also be folded.
const beside = matchMedia("(min-width: 62.01rem)");
function placeChats() {
  const folded = localStorage.getItem("side") === "folded";
  document.body.classList.toggle("wide", beside.matches && !folded);
  (beside.matches && !folded ? byId("side-chats") : byId("chats")).append(byId("chat-place"));
  if (beside.matches && !folded) { byId("chats").close(); listChats().catch(() => {}); }
}
beside.addEventListener("change", placeChats);
byId("fold").addEventListener("click", () => { localStorage.setItem("side", localStorage.getItem("side") === "folded" ? "open" : "folded"); placeChats(); });
async function listChats() {
  const words = byId("chat-words").value.trim();
  const { open, list } = await (await ask(`/conversations?words=${encodeURIComponent(words)}`)).json();
  if (words !== byId("chat-words").value.trim()) return; // you typed on; a newer list is coming
  const rows = [];
  let day = "";
  for (const chat of list) {
    if (dayName(chat.touched_at) !== day) rows.push(make("h3", "", day = dayName(chat.touched_at)));
    const row = make("div", "chat"), go = make("button", "", chat.title), name = make("button", "icon"), away = make("button", "icon");
    go.append(make("small", "", `${chat.turns} ${chat.turns === 1 ? "message" : "messages"}, ${new Date(chat.touched_at).toLocaleTimeString([], { timeStyle: "short" })}`));
    if (chat.summary) go.append(make("small", "about", chat.summary));
    go.title = chat.summary;
    row.dataset.chat = chat.id;
    row.setAttribute("aria-current", chat.id === open);
    go.addEventListener("click", () => openChat(chat.id));
    const change = body => ask(`/conversations/${chat.id}`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    for (const [button, icon, label] of [[name, "#i-pen", "Rename"], [away, "#i-close", "Take off this list"]]) {
      const svg = CHECK.cloneNode(true);
      svg.firstChild.setAttribute("href", icon);
      button.append(svg);
      button.title = label;
      button.setAttribute("aria-label", `${label}: ${chat.title}`);
    }
    name.addEventListener("click", async () => {
      const title = prompt("Name for this conversation", chat.title);
      if (title?.trim()) { await change({ title }); listChats(); }
    });
    away.addEventListener("click", async () => {
      if (!confirm(`Take “${chat.title}” off the list? Its words stay in Memory.`)) return;
      await change({ hidden: true });
      if (chat.id === open) showTurns([]);
      listChats();
    });
    row.append(go, name, away);
    rows.push(row);
  }
  byId("chat-list").replaceChildren(...(rows.length ? rows : [make("p", "quiet", words ? "Nothing found." : "Your conversations will be listed here.")]));
}
byId("open-chats").addEventListener("click", () => { byId("chat-words").value = ""; byId("chats").showModal(); listChats(); });
byId("chat-words").addEventListener("input", listChats);
placeChats();

byId("open-settings").addEventListener("click", () => showPeople().catch(() => {}));
byId("open-settings").addEventListener("click", () => { byId("settings").showModal(); showStatus(); showScreen(); showDevices().catch(() => {}); });
document.querySelectorAll("dialog").forEach(dialog => {
  dialog.querySelector(".close").addEventListener("click", () => dialog.close());
  dialog.addEventListener("click", event => event.target === dialog && dialog.close()); // the dark area around it
});

// Browsers allow navigator.clipboard only on https pages, so this uses the older way.
document.querySelectorAll(".copy button").forEach(button => button.addEventListener("click", () => {
  getSelection().selectAllChildren(button.previousElementSibling);
  button.textContent = document.execCommand("copy") ? "Copied" : "Press ⌘C";
  setTimeout(() => (button.textContent = "Copy"), 2000);
}));

/* ---- At a glance: a few small facts on the start page. ---- */

async function showGlance() {
  if (byId("welcome").hidden) return;
  const last = JSON.parse(localStorage.getItem("glance") ?? "{}"); // at once, as it was last time
  drawGlance(last);
  drawLeft(last.left);
  const [now, devices] = await Promise.all(["/glance", "/devices"].map(async path => (await ask(path)).json()));
  now.batteries = devices.filter(one => one.percent != null);
  localStorage.setItem("glance", JSON.stringify(now));
  drawGlance(now);
  drawLeft(now.left);
}
// Your devices, with their batteries. The start page shows only what has a battery.
function howIs(one) {
  const until = one.until && new Date(one.until * 1000), hours = until && (until - Date.now()) / 3600000;
  return [one.charging ? "charging" : until && hours > 0 ? hours > 20 ? "lasts more than a day" : `until about ${until.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}` : "",
    one.at && one.percent != null && Date.now() / 1000 - one.at > 1200 ? `at ${new Date(one.at * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}` : "", one.about].filter(Boolean).join(", ");
}
async function showDevices() {
  const list = await (await ask("/devices")).json();
  byId("devices").replaceChildren(...list.map(one => {
    const row = make("div", "device");
    row.innerHTML = `<svg><use href="#i-${{ ear: "mic" }[one.kind] ?? one.kind}"/></svg><b></b><span></span><small></small>`;
    row.children[1].textContent = one.name;
    row.children[2].textContent = one.percent != null ? `${one.percent}%` : "";
    row.children[3].textContent = [howIs(one), one.help].filter(Boolean).join(". ");
    if (one.percent != null) { row.style.setProperty("--much", `${one.percent}%`); row.append(make("i", one.percent <= 20 && !one.charging ? "low" : "")); }
    else row.classList.toggle("away", one.on === false || !("on" in one));
    return row;
  }));
  byId("devices-card").hidden = !list.length;
}

// Current work, the last steps of the project and yesterday's longest pages, so you can go on where you stopped
function drawLeft({ now = "", steps = [], longest = [] } = {}) {
  const place = byId("left"), [, words, lists] = place.children;
  place.hidden = !(now || steps.length || longest.length);
  words.textContent = now;
  words.hidden = !now;
  lists.replaceChildren(...[["Last steps in your project", steps], ["Longest on", longest]].filter(([, list]) => list.length).map(([name, list]) => {
    const part = make("div"), rows = make("ul");
    rows.append(...list.map(row => make("li", "", row)));
    part.append(make("h3", "", name), rows);
    return part;
  }));
}
let glanced = "";
function drawGlance({ learn, weather, lamp: light, reminder, diary, idea, batteries = [] }) {
  const looks = JSON.stringify([learn, weather, light, reminder, diary, idea, batteries]);
  if (looks === glanced) return;
  glanced = looks;
  const facts = [];
  const add = (icon, words, detail, act) => {
    const fact = make("button", "fact");
    fact.innerHTML = `<svg><use href="#${icon}"/></svg><span></span><small></small>`;
    fact.children[1].textContent = words;
    fact.children[2].textContent = detail;
    fact.addEventListener("click", act);
    facts.push(fact);
    return fact;
  };
  if (weather) add(/rain|drizzle|shower|thunder/.test(weather.sky) ? "i-rain" : /clear/.test(weather.sky) ? "i-sun" : "i-cloudy", `${weather.now}°`, `${title(weather.sky)}, up to ${weather.high}°`, () => busy || sendNext("What will the weather be like today?"));
  if (light) {
    const fact = add("i-light", light.on ? title(light.scene || light.colour || "Lights on") : "Light off", light.on ? `${light.brightness}%` : "Tap to switch on", async () => { only = ""; await lamp({ on: !light.on }); showGlance(); });
    fact.style.setProperty("--lamp", light.on ? light.look ?? LAMPS[light.colour] ?? "#ffd9a0" : "transparent");
  }
  for (const one of batteries) add(`i-${one.kind}`, `${one.percent}%`, [one.name, howIs(one)].filter(Boolean).join(", "), () => byId("open-settings").click());
  if (learn) add("i-learn", `${learn.due} ${learn.due === 1 ? "card" : "cards"}`, "To remember today", () => byId("open-learning").click());
  if (reminder) add("i-clock", new Date(reminder.due).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }), reminder.text, () => showLive(true));
  if (diary) add("i-diary", diary.minutes < 60 ? `${diary.minutes} min` : `${Math.floor(diary.minutes / 60)} h ${diary.minutes % 60} min`, "At your Mac today", () => openMemory(`diary/${new Date().toLocaleDateString("sv")}.md`));
  if (idea) add("i-work", "For today", idea.text, () => busy || sendNext(`You suggested for today: ${idea.text} Help me with that.`));
  byId("glance").replaceChildren(...facts);
}
setInterval(() => document.hidden || showGlance().catch(() => {}), 300000);

/* ---- On a phone ---- */

// While you talk the screen stays on. An iPhone may take the microphone away when it locks or another app comes to the
// front (an app on the home screen always loses it, a Safari tab may keep it). Back here, Cauta listens again by itself.
const onPhone = matchMedia("(pointer: coarse)").matches;
let awake = null, tookAway = false;
async function stayAwake() {
  if (!onPhone) return;
  const wanted = () => listening && !waiting && !document.hidden;
  if (wanted() && !awake) {
    const lock = await navigator.wakeLock?.request("screen").catch(() => null);
    if (!lock) return;
    awake = lock;
    lock.addEventListener("release", () => { if (awake === lock) awake = null; });
  }
  if (!wanted()) awake?.release();
}
function watchPocket(track) {
  stayAwake();
  if (!onPhone || !track) return;
  track.addEventListener("mute", () => { tookAway = true; setState("idle", "Your phone paused the microphone"); });
  track.addEventListener("unmute", () => { if (listening?.stream?.getAudioTracks()[0] === track) setState("idle", hint()); });
  track.addEventListener("ended", () => { tookAway = true; if (!document.hidden) listenAgain(track); });
  if (waiting || !navigator.mediaSession) return;
  navigator.mediaSession.metadata = new MediaMetadata({ title: "Cauta", artist: "Listening", artwork: [{ src: "/web/icon.png", sizes: "512x512", type: "image/png" }] });
  // The buttons on the lock screen and on earphones: quiet while it speaks, otherwise the microphone off and on.
  const press = { pause: () => playing ? hush() : mute(true), play: () => mute(false), stop: endTalk, hangup: endTalk, togglemicrophone: () => mute(!muted) };
  for (const [name, act] of Object.entries(press)) try { navigator.mediaSession.setActionHandler(name, act); } catch { /* this browser does not know it */ }
}
async function listenAgain(track) {
  if (listening?.stream?.getAudioTracks()[0] !== track) return;
  const onlyName = waiting;
  stopListening();
  await startListening(onlyName);
  if (tookAway && listening && !onlyName) setState("idle", navigator.standalone ? "Listening again. In a Safari tab I may hear you while the phone is locked" : "Listening again");
  tookAway = false;
}
document.addEventListener("visibilitychange", () => {
  stayAwake();
  if (document.hidden || !onPhone) return;
  if (output && output.audio.state !== "running" || listening?.audio && listening.audio.state !== "running") wakeSound();
  const track = listening?.stream?.getAudioTracks()[0];
  if (track) setTimeout(() => { if (track.muted || track.readyState === "ended") listenAgain(track); }, 800); // it often comes back by itself
});

// iPhones draw the keyboard over the page. The page then ends above it, and the menu makes room.
const seen = window.visualViewport;
function fitKeyboard() {
  const covered = innerHeight - seen.height - seen.offsetTop, open = innerWidth < 640 && document.activeElement === box && seen.height < screen.height * 0.75;
  document.documentElement.style.setProperty("--keyboard", `${open ? Math.max(0, covered) : 0}px`);
  document.body.classList.toggle("typing", open);
  if (open) scrollTo(0, 0);
}
if (seen) for (const change of ["resize", "scroll"]) seen.addEventListener(change, fitKeyboard);
box.addEventListener("blur", () => setTimeout(fitKeyboard, 50));

// Windows rise from the bottom there. Pull one down by its top to close it.
document.querySelectorAll("dialog").forEach(dialog => {
  let start = null, moved = 0;
  dialog.addEventListener("pointerdown", event => {
    if (innerWidth >= 640 || event.target.closest("button, input, textarea, select, a, #stick, .view")) return;
    if (event.clientY - dialog.getBoundingClientRect().top < 70) start = event.clientY;
  });
  dialog.addEventListener("pointermove", event => {
    if (start === null) return;
    moved = Math.max(0, event.clientY - start);
    dialog.style.cssText = `transition: none; translate: 0 ${moved}px`;
  });
  for (const end of ["pointerup", "pointercancel"]) dialog.addEventListener(end, () => {
    if (start === null) return;
    dialog.style.cssText = "";
    if (moved > 110) dialog.close();
    start = null;
    moved = 0;
  });
});

/* ---- Start ---- */

(async () => {
  const [, reply] = await Promise.all([showStatus(), ask("/commands").catch(() => null)]);
  if (!reply) return;
  shareChoices().catch(() => {});
  listenForNews();
  showReminders();
  const commands = (await reply.json()).reverse();
  const hour = new Date().getHours();
  byId("hello").textContent = hour < 5 ? "Still up?" : hour < 12 ? "Good morning." : hour < 18 ? "Good afternoon." : "Good evening.";
  showTurns(commands);
  showGlance().catch(() => {});
  waitForName();
})();

/* ---- The voice test ---- */

const TEST = [
  "What's the weather like tomorrow morning?", "Turn the lights down and make them a warm orange.", "Open my last document and read me the first page.",
  "Remind me to charge my glasses before I go to bed.", "Can you find a good and cheap place to eat near here?", "Play something calm, but not too loud.",
  "I think we should start with the easy part first.", "Write this down: the meeting moved from Tuesday to Friday.",
]; // the same as in core/voicetest.py
let testing = null; // gets what the ears heard, while a test goes on
const rest = ms => new Promise(done => setTimeout(done, ms));
function heardIn(ms) { // what was heard, or null after that time
  return new Promise(done => { const over = setTimeout(() => done(null), ms); testing = news => { clearTimeout(over); done(news); }; });
}
async function runTest() {
  const line = byId("test-line"), go = byId("test-go"), steps = [];
  for (let i = 0; i < 5; i++) steps.push(["near", "Hey Cauta"]);
  for (let i = 0; i < 5; i++) steps.push(["far", "Hey Cauta"]);
  TEST.forEach((words, i) => steps.push([`sentence ${i}`, words]));
  go.hidden = true;
  hush();
  stopListening();
  await startListening();
  await rest(1500);
  const wire = listening?.line, tell = words => wire?.readyState === WebSocket.OPEN && wire.send(`test ${words}`);
  if (!wire) { line.textContent = byId("state").textContent; go.hidden = false; return; }
  for (const [at, [where, words]] of steps.entries()) {
    if (!byId("test").open) return void tell("stop");
    if (at === 5 || at === 10) {
      line.textContent = at === 5 ? "Now go to your bed, or where you were when I did not hear you. Ten seconds." : "Good. Stay there or come back, and read these aloud. Five seconds.";
      await rest(at === 5 ? 10000 : 5000);
    }
    line.textContent = "…";
    await rest(700 + Math.random() * 600); // not in a rhythm, as in real life
    tell(where);
    line.textContent = where.startsWith("sentence") ? words : `Say “${words}”`;
    const news = await heardIn(where.startsWith("sentence") ? 12000 : 5000);
    if (!news) tell("missed");
    byId("test-bar").value = at + 1;
    line.textContent = !news ? "I heard nothing." : where.startsWith("sentence") ? (news.tested.right > 0.85 ? "Got it." : `I heard: ${news.tested.heard || "no words"}`) : news.tested.woke ? "Heard you." : `Not as my name${news.tested.heard ? `: “${news.tested.heard}”` : ""}.`;
    await rest(900);
  }
  const ends = heardIn(5000);
  tell("over");
  const { report } = (await ends) ?? {};
  testing = null;
  go.hidden = false;
  go.textContent = "Again";
  if (!report) return void (line.textContent = "The test is over, but its result got lost.");
  line.textContent = `You called ${report.calls} times and I woke ${report.woke} times: ${report.near[0]} of ${report.near[1]} here, ${report.far[0]} of ${report.far[1]} from over there. Of the sentences I got ${report.words}% of the words.`;
  byId("test-note").textContent = report.learned.length ? `I learned ${report.learned.length} new way${report.learned.length > 1 ? "s" : ""} your “Hey Cauta” sounds to me. Try the test again.` : "Saved on your Pi, so my hearing can be tuned with it.";
}
byId("open-test").addEventListener("click", () => { byId("sound-menu").hidePopover(); byId("test").showModal(); });
byId("test-go").addEventListener("click", runTest);
byId("test").addEventListener("close", () => { testing?.(null); testing = null; byId("test-go").hidden = false; if (listening?.line.readyState === WebSocket.OPEN) listening.line.send("test stop"); });

/* ---- Cauta's own computer ---- */

const STATES = { waiting: "Waiting", working: "Working", asks: "Asks you", done: "Done", failed: "Did not work", stopped: "Stopped" };
let own = null, looking = 0, switching = ""; // what it is doing while it goes on, off or back
const post = (path, words = {}) => ask(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(words) }).then(reply => reply.json());

async function showOwn() {
  clearTimeout(looking);
  if (!byId("own").open) return;
  own = await ask("/own").then(reply => reply.json()).catch(() => own);
  if (own) {
    const on = own.text === "running", busy = own.jobs.some(job => ["working", "asks"].includes(job.state));
    byId("own-note").textContent = switching ? switching : !on ? (own.text === "away" ? "Your Mac is not connected, and the computer lives there." : "It is off. It switches on by itself for a job.")
      : own.ready ? "This is its screen now." : `Setting itself up: ${own.note}`;
    byId("own-on").disabled = Boolean(switching); byId("own-on").hidden = on || own.text === "away"; byId("own-off").hidden = !on; byId("own-off").disabled = byId("own-back").disabled = busy || Boolean(switching);
    byId("own-back").hidden = !own.copies?.length;
    if (on && own.ready) await seeOwn(); else byId("own-picture").hidden = true;
    const typed = byId("own-jobs").contains(document.activeElement);
    if (!typed) byId("own-jobs").replaceChildren(...own.jobs.map(ownJob), ...(own.skills.length ? [ownSkills(own.skills)] : []));
  }
  looking = setTimeout(showOwn, 2500);
}
async function seeOwn() {
  const picture = await ask("/own/picture").then(reply => reply.blob()).catch(() => null), image = byId("own-picture");
  if (!picture) return;
  const old = image.src;
  image.src = URL.createObjectURL(picture);
  image.hidden = false;
  if (old) URL.revokeObjectURL(old);
}
function ownJob(job) {
  const row = make("article", `job ${job.state}`), top = make("div", "", ""), stop = make("button", "", "Stop");
  const busy = ["working", "asks"].includes(job.state), long = job.began ? Math.round(((job.ended ? new Date(job.ended) : new Date()) - new Date(job.began)) / 1000) : 0;
  top.append(make("b", "", job.title), make("small", "", [STATES[job.state], job.steps && `${job.steps} steps`, long && (long < 90 ? `${long} s` : `${Math.round(long / 60)} min`)].filter(Boolean).join(", ")));
  row.append(top);
  if (job.state === "asks") row.append(make("p", "", job.doing));
  else if (busy) { // what it does, step by step, the newest last
    const list = make("ol", "way");
    list.append(...(job.log.length ? job.log.slice(-6) : [["", job.doing]]).map(([, what]) => make("li", "", what)));
    row.append(list);
  }
  if (job.state === "asks") {
    const form = make("form"), box = make("input");
    box.placeholder = "Your answer";
    box.setAttribute("aria-label", `Answer for ${job.title}`);
    form.append(box, make("button", "main", "Send"));
    form.addEventListener("submit", event => { event.preventDefault(); if (box.value.trim()) { box.blur(); post(`/own/jobs/${job.id}/answer`, { text: box.value }).finally(showOwn); } });
    row.append(form);
  }
  if (["waiting", "working", "asks"].includes(job.state)) {
    stop.addEventListener("click", () => post(`/own/jobs/${job.id}/stop`).finally(showOwn));
    row.append(stop);
  } else if (job.result) {
    const [short, ...rest] = job.result.split(/^---$/m), first = make("div", "prose"), more = make("details"), words = make("div", "prose");
    draw(first, short.trim());
    row.append(first);
    if (rest.length) { more.append(make("summary", "", "Details"), words); draw(words, rest.join("---").trim()); row.append(more); }
    if (job.private) row.append(make("small", "", "It read files from your Mac. Its internet was closed meanwhile, and it kept nothing."));
  }
  return row;
}
function ownSkills(skills) {
  const box = make("details", "skills");
  box.append(make("summary", "", `What it has learned (${skills.length})`), ...skills.map(([name, when]) => { const line = make("p"); line.append(make("b", "", name.replaceAll("-", " ")), ` ${when}`); return line; }));
  return box;
}
/* ---- Learn: questions from your lessons come back at the right moment. No model works here, so it costs nothing. ---- */

let school = { due: [], topics: [] };
async function showLearning(state) {
  school = state ?? await (await ask("/learn")).json();
  const [card] = school.due, stage = byId("learn-card");
  if (card) {
    const flip = make("button", "flip"), front = make("div", "", ""), back = make("div", "", "");
    front.append(make("small", "", card.topic), make("strong", "", card.question), make("small", "", "Say it to yourself, then tap"));
    back.append(make("small", "", card.question), make("strong", "", card.answer));
    flip.append(front, back);
    flip.setAttribute("aria-label", `${card.question} Tap for the answer.`);
    const how = make("div", "how"), no = make("button", "", "Not yet"), yes = make("button", "main", "I knew it");
    how.inert = true;
    how.append(no, yes);
    flip.addEventListener("click", () => { const open = flip.classList.toggle("open"); how.inert = false; how.classList.add("ready"); flip.setAttribute("aria-label", open ? card.answer : card.question); });
    for (const [button, word] of [[no, "again"], [yes, "knew"]]) button.addEventListener("click", async () => {
      how.inert = true;
      flip.classList.add(word);
      const [reply] = await Promise.all([post(`/learn/${card.id}/${word}`), new Promise(done => setTimeout(done, 320))]);
      showLearning(reply);
    });
    stage.replaceChildren(flip, how);
  } else {
    const when = school.next && new Date(school.next);
    stage.replaceChildren(make("p", "calm", !school.topics.length ? "Ask me to teach you something. The questions at its end wait here and come back after 1, 3, 7 and more days, just before you would forget them." : `Nothing to repeat now.${when ? ` The next cards come on ${when.toLocaleDateString([], { weekday: "long", day: "numeric", month: "long" })}.` : ""}`));
  }
  byId("learn-count").textContent = school.due.length ? `${school.due.length} to go` : "";
  byId("learn-topics").replaceChildren(...school.topics.map(topic => {
    const row = make("button", "topic"), bar = make("i");
    bar.style.setProperty("--done", `${Math.round(topic.known / topic.cards * 100)}%`);
    row.append(make("b", "", topic.name), make("small", "", `${topic.known} of ${topic.cards} learned`), bar);
    row.addEventListener("click", () => { byId("school").close(); busy || sendNext(`Let's go on with ${topic.name}. Take me one step further.`); });
    return row;
  }));
}
byId("open-learning").addEventListener("click", () => { byId("school").showModal(); showLearning().catch(() => {}); });
byId("learn-form").addEventListener("submit", event => {
  event.preventDefault();
  const box = byId("learn-words"), what = box.value.trim();
  if (!what || busy) return;
  box.value = "";
  byId("school").close();
  sendNext(`Teach me: ${what}`);
});

/* ---- A drop of glass glides over the menu and magnifies what is under it: inside it lies a larger copy of the menu. ---- */

if (matchMedia("(hover: hover)").matches) {
  const rail = document.querySelector(".rail"), drop = make("div", "drop"), copy = make("div", "places"), GROWS = 1.17;
  drop.append(copy);
  drop.inert = true;
  rail.append(drop);
  const buttons = [...rail.querySelectorAll(":scope > .places button")];
  const place = button => { const a = button.getBoundingClientRect(), b = rail.getBoundingClientRect(); return { x: a.left - b.left - rail.clientLeft + rail.scrollLeft, y: a.top - b.top - rail.clientTop + rail.scrollTop, wide: a.width, high: a.height }; };
  const refill = () => copy.replaceChildren(...buttons.filter(button => button.offsetParent).map(button => {
    const twin = button.cloneNode(true), { x, y, wide, high } = place(button);
    twin.removeAttribute("id");
    Object.assign(twin.style, { position: "absolute", margin: 0, left: `${x}px`, top: `${y}px`, width: `${wide}px`, height: `${high}px` });
    return twin;
  }));
  const to = button => {
    const { x, y, wide, high } = place(button), fresh = !drop.classList.contains("on");
    if (fresh) { refill(); drop.classList.add("still"); }
    Object.assign(drop.style, { width: `${wide}px`, height: `${high}px`, transform: `translate(${x}px, ${y}px)` });
    // Both move with the same curve, so the copy stays exactly over the menu while the glass glides. In a wide menu it grows from the left.
    const middle = wide > 120 ? 26 : wide / 2;
    copy.style.transform = `translate(${middle - (x + middle) * GROWS}px, ${high / 2 - (y + high / 2) * GROWS}px) scale(${GROWS})`;
    if (fresh) { drop.offsetWidth; drop.classList.remove("still"); }
    drop.classList.add("on");
  };
  const away = () => drop.classList.remove("on");
  for (const button of buttons) {
    button.addEventListener("pointerenter", event => event.pointerType === "mouse" && to(button));
    button.addEventListener("focus", () => button.matches(":focus-visible") && to(button));
    button.addEventListener("blur", away);
  }
  rail.addEventListener("pointerleave", away);
  rail.addEventListener("pointerover", event => { if (!event.target.closest(".places")) away(); });
  rail.addEventListener("scroll", away, { passive: true });
}

// Above the box, wherever you chat: its screen and its steps, this minute.
let workNow = null, workLooks = 0;
function showWork(job) {
  const card = byId("work"), busy = job && ["working", "asks"].includes(job.state);
  if (job && !busy && workNow && job.id !== workNow.id) return; // another job was stopped or is waiting
  if (!busy) workNow = null;
  else {
    const log = job.log ?? [...(workNow?.id === job.id ? workNow.log : []), ...(job.doing ? [["", job.doing]] : [])];
    workNow = { ...job, log: log.filter((step, i) => step[1] !== log[i - 1]?.[1]).slice(-60) };
    card.classList.toggle("asks", job.state === "asks");
    card.querySelector("b").textContent = job.title;
    card.querySelector("small").textContent = job.doing || "Beginning";
    card.querySelector(".way").replaceChildren(...workNow.log.slice(-4).map(([, what]) => make("li", "", what)));
  }
  const was = card.hidden;
  card.hidden = !busy;
  if (was !== card.hidden) { clearTimeout(workLooks); for (const image of card.querySelectorAll("img")) image.hidden = true; if (busy) lookAtWork(); }
}
async function lookAtWork() {
  if (!workNow) return;
  const picture = document.hidden || byId("own").open ? null : await ask("/own/picture").then(reply => reply.blob()).catch(() => null);
  if (picture && workNow) {
    const [small, large] = byId("work").querySelectorAll("img"), old = large.src, address = URL.createObjectURL(picture);
    for (const image of [small, large]) { image.src = address; image.hidden = false; }
    if (old) setTimeout(() => URL.revokeObjectURL(old), 1000);
  }
  workLooks = setTimeout(lookAtWork, 3000);
}
function foldWork(open) { byId("work").classList.toggle("open", open); byId("work-fold").setAttribute("aria-expanded", open); }
foldWork((localStorage.getItem("work-open") ?? (innerWidth > 900 ? "yes" : "no")) === "yes");
byId("work-fold").addEventListener("click", () => { const open = !byId("work").classList.contains("open"); localStorage.setItem("work-open", open ? "yes" : "no"); foldWork(open); });
byId("work-open").addEventListener("click", () => byId("open-own").click());
byId("work-stop").addEventListener("click", () => workNow && post(`/own/jobs/${workNow.id}/stop`).catch(() => {}));
new ResizeObserver(() => { // the chat ends above it
  const page = document.querySelector("main"), low = page.scrollHeight - page.scrollTop - page.clientHeight < 60;
  document.body.style.setProperty("--work", `${byId("work").offsetHeight}px`);
  if (low) page.scrollTop = 1e9;
}).observe(byId("work"));
ask("/own/jobs").then(reply => reply.json()).then(jobs => showWork(jobs.find(job => ["working", "asks"].includes(job.state)))).catch(() => {});
byId("open-own").addEventListener("click", () => { byId("own").showModal(); showOwn(); });
async function switchOwn(what, words, more) {
  if (switching) return;
  byId("own-note").textContent = switching = words;
  const problem = await post(`/own/${what}`, more).then(() => "", error => error.message);
  switching = problem && `That did not work: ${problem}`;
  await showOwn();
  if (problem) setTimeout(() => { switching = ""; }, 8000); // long enough to read it
}
byId("own-form").addEventListener("submit", event => {
  event.preventDefault();
  const box = byId("own-words"), text = box.value.trim();
  if (text) { box.value = ""; post("/own/jobs", { text }).catch(() => { box.value = text; }).finally(showOwn); }
  else if (own?.text === "off") switchOwn("start", "Switching on… this takes a few seconds."); // “Do it” without a job: then you want the computer itself
  else box.focus();
});
byId("own-on").addEventListener("click", () => switchOwn("start", "Switching on… this takes a few seconds."));
byId("own-off").addEventListener("click", () => switchOwn("stop", "Switching off…"));
byId("own-back").addEventListener("click", () => {
  const name = own.copies.at(-1);
  if (confirm(`Put Cauta's computer back to its copy “${name}”? What it made there since then is gone. Your chats, its skills and the files it gave you stay.`)) {
    switchOwn("back", "Going back…", { name });
  }
});
