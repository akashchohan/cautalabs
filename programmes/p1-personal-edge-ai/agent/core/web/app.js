// Everything shown is built with textContent, so text from you or Claude can never run as code.
"use strict";

const byId = id => document.getElementById(id);
const make = (tag, className = "", text = "") => {
  const element = document.createElement(tag);
  element.className = className;
  element.textContent = text;
  return element;
};
const time = ms => (ms < 1000 ? `${ms.toFixed(ms < 10 ? 1 : 0)} ms` : `${(ms / 1000).toFixed(1)} s`);

async function ask(path, options) {
  const reply = await fetch(path, { cache: "no-store", ...options });
  if (reply.status === 401) location = "/login";
  if (!reply.ok) throw new Error(await reply.text());
  return reply;
}

let playing = 0; // pieces of speech still to be heard
let listening = null; // { line, audio, stream } while the microphone is on

function setState(state, words) {
  document.body.dataset.state = state;
  byId("state").textContent = words;
  mood();
}

// The ring shows what Cauta is doing. It sits in the middle at the start, and beside the text later.
function mood() {
  const state = document.body.dataset.state;
  ring.state = playing ? "speaking" : state === "idle" && listening ? "listening" : state;
}
function showWelcome(on) {
  byId("welcome").hidden = !on;
  if (on) byId("stage").append(byId("mic")); else document.querySelector(".box").prepend(byId("mic"));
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

const LINK = /^\[([^\]\n]+)\]\((https?:\/\/[^\s)]+)\)$/; // only web addresses become links
function link(words, address, className = "") {
  const element = make("a", className, words);
  Object.assign(element, { href: address, target: "_blank", rel: "noreferrer" });
  return element;
}

// Splits an answer into its words and the web pages listed under "Sources:".
function split(text) {
  const [words, list = ""] = text.split(/\n+\**Sources:?\**:?\s*(?=\n|\[)/);
  const sources = [...list.matchAll(/\[([^\]\n]+)\]\((https?:\/\/[^\s)]+)\)/g)].map(m => [m[1], m[2]]);
  return sources.length ? { words, sources } : { words: text, sources };
}

// Shows **bold**, `code`, links and code blocks. Everything else stays as it was typed.
function write(element, text) {
  element.replaceChildren();
  text = text.replace(SOUNDS, ""); // sounds are for the voice, not for reading
  text.split(/```[^\n]*\n([\s\S]*?)(?:```|$)/).forEach((part, i) => {
    if (i % 2) return element.append(make("pre", "", part.trimEnd()));
    for (const piece of part.split(/(`[^`\n]+`|\*\*[^*\n]+\*\*|\[[^\]\n]+\]\(https?:\/\/[^\s)]+\))/)) {
      if (/^`[^`]+`$/.test(piece)) element.append(make("code", "", piece.slice(1, -1)));
      else if (/^\*\*[^*]+\*\*$/.test(piece)) element.append(make("strong", "", piece.slice(2, -2)));
      else if (LINK.test(piece)) element.append(link(...piece.match(LINK).slice(1)));
      else element.append(piece);
    }
  });
}

function addTurn(asked) {
  const turn = make("div", "turn");
  turn.append(make("div", "asked", asked), make("div", "answer"), make("details", "trip"));
  byId("log").append(turn);
  if (!byId("welcome").hidden) showWelcome(false);
  return turn;
}

function finishTurn(turn, command, trip) {
  const [, answer, times] = turn.children;
  turn.classList.toggle("cloud", ["claude", "gemini"].includes(command.result?.node));
  const picture = answer.querySelector("img");
  const { words: answerWords, sources } = split(command.result?.text ?? "Saved before Cauta could act on commands.");
  write(answer, answerWords);
  if (picture) answer.prepend(picture);
  if (sources.length) {
    const cards = make("div", "sources");
    for (const [title, address] of sources) {
      const card = link(title, address, "source");
      card.append(make("small", "", new URL(address).hostname.replace(/^www\./, "").replace(/^vertexaisearch.*/, "found by Gemini")));
      cards.append(card);
    }
    answer.append(cards);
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
  times.replaceChildren(make("summary", "", `${who} · ${time(total)} · ${when}`), bar, more.join(" · "));
}

const toBottom = () => document.querySelector("main").scrollTo({ top: 1e9, behavior: "smooth" });

/* ---- Sending ---- */

async function send(text, spoken = false) {
  const start = performance.now();
  const turn = addTurn(text);
  turn.classList.add("fresh");
  const answer = turn.children[1];
  const waiting = make("div", "waiting");
  waiting.append(make("i"), make("i"));
  answer.append(waiting);
  toBottom();
  busy = true;
  showSend();
  setState("home", "Working");
  addStep("Heard you", true);
  hush();
  talking = spoken || isSpeaking();
  let soFar = "", finished = false, picture = null;
  try {
    const reply = await ask("/commands", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
    });
    const reader = reply.body.pipeThrough(new TextDecoderStream()).getReader();
    let half = "";
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      const lines = (half + value).split("\n");
      half = lines.pop(); // the last piece may be half a line
      for (const line of lines.map(line => JSON.parse(line))) {
        if (line.type === "started" && line.node === "model") {
          turn.classList.add("cloud");
          setState("cloud", "Thinking");
        } else if (line.type === "choice") {
          setState("cloud", `${title(line.model)} is thinking`);
          addStep(line.model === "haiku" ? "Haiku starts at once" : `${title(line.model)} takes over: ${line.reason}`);
        } else if (line.type === "working") {
          setState("cloud", line.text);
          addStep(line.text);
          if (!soFar) sayAtOnce();
        } else if (line.type === "approve") {
          askOwner(turn, line);
        } else if (line.type === "approved") {
          turn.querySelector(`[data-card="${line.id}"]`)?.remove();
        } else if (line.type === "file") {
          const open = make("button", "chip", `Open ${line.name.replace("files/", "")}`);
          open.addEventListener("click", () => openMemory(line.name));
          turn.append(open);
        } else if (line.type === "photo") {
          picture = make("img");
          Object.assign(picture, { src: `data:image/jpeg;base64,${line.data}`, alt: "Photo from Cauta's camera" });
          answer.replaceChildren(picture, waiting);
        } else if (line.type === "words") {
          soFar += line.text;
          write(answer, split(soFar).words);
          if (picture) answer.prepend(picture);
          sayNewSentences(split(soFar).words);
        } else if (line.type === "done") {
          showCamera(line.camera);
          finished = true;
          addStep("Done");
          finishTurn(turn, line.command, performance.now() - start);
          const { words, sources } = split(soFar || line.command.result.text);
          sayNewSentences(words, true);
          if (sources.length && talking) say("I've put the results on your screen.");
        }
      }
      toBottom();
    }
    if (!finished) throw new Error("The connection closed early. Reload to see the saved answer.");
  } catch (error) {
    answer.append(make("p", "", `Something went wrong: ${error.message}`));
  }
  waiting.remove();
  busy = false;
  setState("idle", listening ? "Listening" : "Ready");
  showSend();
  toBottom();
  showStatus();
}

// A Yes/No card. Nothing happens on the Mac until Yes is pressed.
function askOwner(turn, { id, text, detail }) {
  const card = make("div", "approve"), buttons = make("div", "actions");
  card.dataset.card = id;
  for (const [words, answer] of [["Yes", "yes"], ["No", "no"]]) {
    const button = make("button", answer === "yes" ? "main" : "", words);
    button.addEventListener("click", () => { card.remove(); ask(`/approve/${id}/${answer}`, { method: "POST" }).catch(() => {}); });
    buttons.append(button);
  }
  card.append(make("p", "", text), make("pre", "", detail), buttons);
  turn.append(card);
  toBottom();
  setState("cloud", "Waiting for your Yes or No");
  addStep("Waiting for your Yes or No");
  if (talking) say(text);
}

let busy = false;
const box = byId("text");
const showSend = () => { byId("send").disabled = busy || !box.value.trim(); };
const fit = () => { box.style.height = "auto"; box.style.height = `${box.scrollHeight + 2}px`; };
box.addEventListener("input", () => { fit(); showSend(); });
box.addEventListener("keydown", event => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    if (!byId("send").disabled) byId("form").requestSubmit();
  }
});
byId("form").addEventListener("submit", event => {
  event.preventDefault();
  const text = box.value.trim();
  if (!text || busy) return;
  box.value = "";
  fit();
  send(text);
});
document.querySelectorAll(".ideas button").forEach(idea =>
  idea.addEventListener("click", () => busy || send(idea.textContent)));

/* ---- Reading aloud. The natural voice is made on the Mac; the others are stored on this device. ---- */

const canSpeak = "speechSynthesis" in window;
const isSpeaking = () => byId("speak").checked;
const NATURAL = "natural";
const SOUNDS = /\s*\[(clear throat|sigh|shush|cough|groan|sniff|gasp|chuckle|laugh)\]/gi;
let talking = false; // is this answer being read aloud?
let said = 0, naturalReady = false, stopTalking = new AbortController(), talk = Promise.resolve();

function hush() {
  said = 0;
  stopTalking.abort();
  stopTalking = new AbortController();
  talk = Promise.resolve();
  playing = 0;
  mood();
  if (canSpeak) speechSynthesis.cancel();
}

// Speak the first sentence as soon as it is written, then longer pieces, which sound more natural.
function sayNewSentences(text, isLast = false) {
  if (!talking) return;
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
    say(fresh.slice(0, end).trim());
  }
}

function say(words) {
  if (naturalReady && byId("voice").value === NATURAL) return sayNaturally(words);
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
  const sound = phrases.get(words) ?? makeSpeech(words, signal);
  playing += 1;
  sound.catch(() => {}); // it is handled below, when its turn comes
  talk = talk.then(async () => {
    if (signal.aborted) return;
    mood();
    await playSound(await sound, signal);
  }).catch(error => {
    if (!signal.aborted) byId("voice-note").textContent = `The natural voice stopped: ${error.message ?? error}`;
  }).finally(() => { if (!signal.aborted) { playing -= 1; mood(); } });
}

async function makeSpeech(words, signal) {
  const reply = await fetch("/voice", { method: "POST", body: words, signal });
  if (!reply.ok) throw new Error(await reply.text());
  return speakers().audio.decodeAudioData(await reply.arrayBuffer());
}

// Everything Cauta says goes through here, to the speaker you chose, and moves the ring.
let output = null;
function speakers() {
  if (!output) {
    const audio = new AudioContext(), meter = audio.createAnalyser();
    meter.fftSize = 512;
    meter.connect(audio.destination);
    output = { audio, meter };
    useSpeaker();
  }
  return output;
}
async function useSpeaker() {
  if (!output?.audio.setSinkId) return;
  try {
    await output.audio.setSinkId(localStorage.getItem("speaker") ?? "");
  } catch {
    byId("sound-note").textContent = "That speaker isn't connected, so the usual one is used.";
    await output.audio.setSinkId("");
  }
}
async function playSound(sound, signal) {
  const { audio, meter } = speakers(), source = audio.createBufferSource(), waves = new Float32Array(meter.fftSize);
  await audio.resume();
  if (signal?.aborted) return;
  source.buffer = sound;
  source.connect(meter);
  const beat = setInterval(() => {
    meter.getFloatTimeDomainData(waves);
    ring.loud = Math.min(1, Math.sqrt(waves.reduce((sum, wave) => sum + wave * wave, 0) / waves.length) * 5);
  }, 40);
  await new Promise(done => {
    source.addEventListener("ended", done);
    signal?.addEventListener("abort", () => source.stop());
    source.start();
  });
  clearInterval(beat);
  ring.loud = 0;
}

// Short phrases made ready beforehand, so there is no silence while Cauta starts on something longer.
const phrases = new Map();
function preparePhrases() {
  if (!naturalReady || phrases.size) return;
  for (const words of ["Hmm, let me have a look.", "Okay, um, one second.", "Right, let me check that."]) {
    const sound = makeSpeech(words);
    phrases.set(words, sound);
    sound.catch(() => phrases.clear());
  }
}
let saidAtOnce = 0;
function sayAtOnce() {
  if (!talking || playing || !phrases.size) return;
  say([...phrases.keys()][saidAtOnce++ % phrases.size]);
}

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
    Object.assign(new Option(naturalReady ? "Natural voice" : "Natural voice (Mac not connected)", NATURAL, true, favourite === NATURAL), { disabled: !naturalReady }),
    ...voices.map(voice => new Option(`${voice.name} (${voice.lang})`, voice.voiceURI, false, voice.voiceURI === favourite)));
  byId("speak").disabled = !naturalReady && !voices.length;
  byId("voice-note").textContent = naturalReady
    ? "The natural voice is made on your Mac. Nothing you hear is sent to the cloud."
    : "The natural voice starts by itself when your Mac is on.";
}
byId("speak").checked = localStorage.getItem("speak") === "yes";
byId("speak").addEventListener("change", () => {
  localStorage.setItem("speak", isSpeaking() ? "yes" : "no");
  hush();
  if (isSpeaking()) sayAlso("Okay, I'll read my answers aloud.");
  said = 0;
});
byId("voice").addEventListener("change", event => {
  localStorage.setItem("voice", event.target.value);
  hush();
  sayAlso("This is how I sound.");
  said = 0;
});
if (canSpeak) speechSynthesis.addEventListener("voiceschanged", listVoices);
listVoices();

/* ---- Talking to Cauta. Sound goes to your own machines, and only while the microphone is on. ---- */


async function openMicrophone() {
  const audio = { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 };
  const chosen = localStorage.getItem("microphone");
  try {
    return await navigator.mediaDevices.getUserMedia({ audio: chosen ? { ...audio, deviceId: { exact: chosen } } : audio });
  } catch (error) {
    if (!chosen || error.name === "NotAllowedError") throw error;
    byId("sound-note").textContent = "That microphone isn't connected, so the usual one is used.";
    return navigator.mediaDevices.getUserMedia({ audio });
  }
}

// The lists of microphones and speakers. The browser gives their names only once the microphone is allowed.
async function listDevices(askFirst = false) {
  if (!navigator.mediaDevices) {
    byId("sound-note").textContent = "To choose a microphone here, open Cauta at http://localhost:8420 on your Mac.";
    return;
  }
  let devices = await navigator.mediaDevices.enumerateDevices();
  if (askFirst && !devices.some(device => device.label)) {
    try {
      (await navigator.mediaDevices.getUserMedia({ audio: true })).getTracks().forEach(track => track.stop());
      devices = await navigator.mediaDevices.enumerateDevices();
    } catch {
      byId("sound-note").textContent = "Allow the microphone in your browser to see the names.";
    }
  }
  for (const [id, kind] of [["microphone", "audioinput"], ["speaker", "audiooutput"]]) {
    const chosen = localStorage.getItem(id) ?? "";
    const found = devices.filter(device => device.kind === kind && device.label && !["default", "communications"].includes(device.deviceId));
    byId(id).replaceChildren(new Option("Same as this computer", ""), ...found.map(device => new Option(device.label, device.deviceId, false, device.deviceId === chosen)));
  }
  byId("speaker").disabled = !("setSinkId" in AudioContext.prototype);
}
navigator.mediaDevices?.addEventListener("devicechange", () => listDevices());
byId("sound-menu").addEventListener("toggle", event => { if (event.newState === "open") listDevices(true); });
byId("microphone").addEventListener("change", async event => {
  localStorage.setItem("microphone", event.target.value);
  if (listening) { stopListening(); await startListening(); }
});
byId("speaker").addEventListener("change", event => {
  localStorage.setItem("speaker", event.target.value);
  byId("sound-note").textContent = "";
  useSpeaker().then(chime);
});
byId("try-sound").addEventListener("click", () => chime());
async function chime() { // two soft notes
  const { audio } = speakers(), sound = audio.createBuffer(1, audio.sampleRate * 0.9, audio.sampleRate), wave = sound.getChannelData(0);
  for (let i = 0; i < wave.length; i++) {
    const at = i / audio.sampleRate;
    wave[i] = 0.18 * Math.sin(at * 2 * Math.PI * 523) * Math.exp(-at * 6) + (at > 0.18 ? 0.18 * Math.sin(at * 2 * Math.PI * 784) * Math.exp(-(at - 0.18) * 6) : 0);
  }
  await playSound(sound);
}

async function startListening() {
  if (!navigator.mediaDevices) {
    return setState("idle", "This browser allows the microphone only at http://localhost:8420 or on the Pi");
  }
  let stream;
  try {
    stream = await openMicrophone();
  } catch {
    return setState("idle", "The microphone is not allowed or not plugged in");
  }
  const audio = new AudioContext({ sampleRate: 16000 });
  await audio.audioWorklet.addModule("/web/mic.js");
  const line = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/listen`);
  const mic = new AudioWorkletNode(audio, "mic");
  audio.createMediaStreamSource(stream).connect(mic);
  listening = { line, audio, stream };
  byId("mic").setAttribute("aria-pressed", true);
  setState("idle", "Listening");
  preparePhrases();
  mic.port.onmessage = ({ data }) => {
    if (!playing) ring.loud = busy ? 0 : Math.min(1, data.loud * 8);
    // While Cauta speaks or works it does not listen, or it would hear itself.
    if (line.readyState === WebSocket.OPEN && !busy && !playing) line.send(data.sound);
  };
  line.addEventListener("message", ({ data }) => {
    const { partial, final, error } = JSON.parse(data);
    if (error) { stopListening(); return setState("idle", error); }
    if (busy) return;
    box.value = final ?? partial ?? "";
    fit();
    showSend();
    if (final) {
      box.value = "";
      fit();
      if (/^(stop|stop listening|goodbye|bye|that's all)[.!]?$/i.test(final)) return stopListening();
      send(final, true);
    }
  });
  line.addEventListener("close", () => listening?.line === line && stopListening());
}

function stopListening() {
  const open = listening;
  listening = null;
  byId("mic").setAttribute("aria-pressed", false);
  ring.loud = 0;
  open?.stream.getTracks().forEach(track => track.stop());
  open?.audio.close();
  open?.line.close();
  setState("idle", "Ready");
}
// While Cauta is speaking, the button interrupts it. Otherwise it turns the microphone on or off.
byId("mic").addEventListener("click", () => {
  if (playing) return hush();
  if (listening) stopListening(); else startListening();
});

/* ---- Memory and files ---- */

let openFile = "me.md";
async function openMemory(name = "me.md") {
  if (!byId("memory").open) byId("memory").showModal();
  const files = await (await ask("/memory")).json();
  const groups = [
    ["You", files.filter(file => !file.name.includes("/"))],
    ["Files", files.filter(file => file.name.startsWith("files/"))],
    ["Conversations", files.filter(file => file.name.startsWith("days/")).reverse()],
  ];
  byId("files").replaceChildren(...groups.flatMap(([heading, list]) => !list.length ? [] : [make("h3", "", heading), ...list.map(file => {
    const names = { "me.md": "About me", "now.md": "What we're working on" };
    const button = make("button", "", names[file.name] ?? file.name.replace(/^\w+\//, "").replace(/\.md$/, ""));
    button.setAttribute("aria-current", file.name === name);
    button.addEventListener("click", () => openMemory(file.name));
    return button;
  })]));
  const address = `/memory/file?name=${encodeURIComponent(name)}`;
  openFile = name;
  byId("file-text").value = await (await ask(address)).text();
  byId("file-text").readOnly = name.startsWith("days/");
  byId("file-save").hidden = name.startsWith("days/");
  byId("file-remove").hidden = !name.startsWith("files/");
  byId("file-download").href = address;
  byId("file-download").download = name.split("/").pop();
  byId("file-note").textContent = name === "me.md" ? "Every model reads this. Cauta adds to it after conversations, and you can change it at any time."
    : name.startsWith("days/") ? "Everything you and Cauta said that day." : "You and Cauta can both change this file.";
}
byId("open-memory").addEventListener("click", () => openMemory());
byId("file-save").addEventListener("click", async () => {
  await ask(`/memory/file?name=${encodeURIComponent(openFile)}`, { method: "PUT", body: byId("file-text").value });
  byId("file-note").textContent = "Saved.";
});
byId("file-remove").addEventListener("click", async () => {
  await ask(`/memory/file?name=${encodeURIComponent(openFile)}`, { method: "DELETE" });
  openMemory();
});

/* ---- Settings panel ---- */

const about = {
  auto: "Judges each question by its meaning", haiku: "Quickest", sonnet: "Careful, still quick", opus: "Deepest thinking",
  helium: "Google, quick", hydrogen: "Google, deeper",
};
const CONTROL = {
  ask: "Cauta asks before it runs any script or command.",
  full: "Cauta acts by itself. It still asks before it sends, deletes, buys or posts, and before running a script just after reading a website.",
};
const title = word => word[0].toUpperCase() + word.slice(1);

// One row of buttons where one is chosen. Choosing saves it on the Pi at once.
function fill(id, values, chosen, words, notes = {}) {
  byId(id).replaceChildren(...values.map(value => {
    const button = make("button", "", words(value));
    button.setAttribute("role", "radio");
    button.setAttribute("aria-checked", value === chosen);
    if (notes[value]) button.append(make("small", "", notes[value]));
    if (byId(id).matches(".choices")) button.append(CHECK.cloneNode(true));
    button.addEventListener("click", async () => {
      try {
        await ask(`/choice/${id}/${value}`, { method: "PUT" });
      } catch (error) {
        byId("state").textContent = error.message;
      }
      showStatus();
    });
    return button;
  }));
}
const CHECK = document.createElementNS("http://www.w3.org/2000/svg", "svg");
CHECK.append(document.createElementNS("http://www.w3.org/2000/svg", "use"));
CHECK.firstChild.setAttribute("href", "#i-check");

function tag(id, words, kind = "") {
  byId(id).textContent = words;
  byId(id).className = `tag ${kind}`;
}

async function showStatus() {
  try {
    const status = await (await ask("/status")).json();
    const claude = status.claude;
    tag("claude-state", claude.state, claude.state === "ready" ? "" : "off");
    byId("claude-detail").textContent = claude.state !== "ready" ? "Questions can't go to Claude now."
      : `${claude.plan ?? "Unknown"} plan` + (claude.ends ? `, sign in again by ${new Date(claude.ends).toLocaleDateString([], { dateStyle: "medium" })}` : "");
    fill("model", status.models, status.model, title, about);
    fill("effort", status.efforts, status.effort, value => ({ medium: "Medium", xhigh: "Higher" })[value] ?? title(value));
    fill("control", ["ask", "full"], status.control, value => value === "ask" ? "Ask me first" : "Full control");
    byId("control-note").textContent = CONTROL[status.control];
    byId("model-name").textContent = title(status.model);
    const gemini = status.gemini.state;
    tag("gemini-state", gemini, gemini === "signed in" ? "" : "off");
    byId("gemini-detail").textContent = gemini === "signed in" ? "Signed in. Choose Helium or Hydrogen, or say \"ask Gemini\"."
      : gemini === "signed out" ? "Sign in to use it." : "Google's Antigravity program isn't answering.";
    tag("pi-state", "online");
    showCamera(status.camera);
    naturalReady = status.voice;
    listVoices();
    if (isSpeaking() || listening) preparePhrases();
    tag("mac-state", status.mac ? status.control === "full" ? "full control" : "asks first" : "not connected", status.mac ? "" : "off");
    tag("voice-state", status.voice ? "on your Mac" : "not connected", status.voice ? "" : "off");
    tag("ears-state", status.ears ? "on your Jetson" : "not connected", status.ears ? "" : "off");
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

byId("open-live").addEventListener("click", () => showLive(!document.body.classList.contains("live")));
function showLive(on) {
  document.body.classList.toggle("live", on);
  byId("open-live").setAttribute("aria-pressed", on);
  localStorage.setItem("live", on ? "yes" : "no");
}
// On a small computer such as the Pi the background stands still, so the rest stays smooth.
if (navigator.hardwareConcurrency <= 4) document.body.classList.add("calm");
showLive((localStorage.getItem("live") ?? (innerWidth > 1200 ? "yes" : "no")) === "yes" && innerWidth > 992);

/* ---- Camera. It is on only while this window is open. ---- */

const view = byId("view");
view.addEventListener("load", () => (byId("view-note").textContent = "Live"));
view.addEventListener("error", async () => {
  if (!byId("camera").open) return;
  const stop = new AbortController(); // ask again, only to read the reason
  const reply = await fetch("/camera/live", { signal: stop.signal }).catch(() => null);
  byId("view-note").textContent = reply && !reply.ok ? await reply.text() : "The live view stopped. Close and open it again.";
  if (reply?.ok) stop.abort();
});
byId("open-camera").addEventListener("click", () => {
  byId("view-note").textContent = "Waking the camera…";
  view.src = `/camera/live?${Date.now()}`;
  byId("camera").showModal();
});
byId("camera").addEventListener("close", () => (view.src = "data:,")); // this switches it off

function showCamera(state) {
  byId("track").setAttribute("aria-pressed", state.tracking);
  byId("track").textContent = state.tracking ? "Stop following" : "Follow me";
  byId("track").dataset.move = state.tracking ? "untrack" : "track";
  byId("following").hidden = !state.tracking;
}
byId("following").addEventListener("click", () => steer("untrack"));

let moving = false;
async function steer(direction, angles) {
  if (moving) return;
  moving = true;
  try {
    showCamera(await (await ask(`/camera/${direction}`, { method: "POST", body: angles && JSON.stringify(angles) })).json());
  } catch (error) {
    byId("view-note").textContent = error.message;
  }
  moving = false;
}
document.querySelectorAll("[data-move]").forEach(button => button.addEventListener("click", () => steer(button.dataset.move)));
// The picture is about 57 degrees wide and 34 high, so a click says how far to turn.
view.addEventListener("click", event => {
  const x = event.offsetX / view.clientWidth - 0.5, y = event.offsetY / view.clientHeight - 0.5;
  steer("aim", { right: Math.round(x * 57), up: Math.round(-y * 34) });
});
byId("camera").addEventListener("keydown", event => {
  const direction = { ArrowLeft: "left", ArrowRight: "right", ArrowUp: "up", ArrowDown: "down" }[event.key];
  if (direction) { event.preventDefault(); steer(direction); }
});
byId("ask-view").addEventListener("click", () => {
  byId("camera").close();
  if (!busy) send("What do you see?");
});

byId("new").addEventListener("click", async () => {
  if (busy) return;
  try {
    await ask("/new-conversation", { method: "POST" });
    hush();
    byId("log").replaceChildren(); // it stays in Memory, under Conversations
    showWelcome(true);
    byId("state").textContent = "New conversation";
    box.focus();
  } catch (error) {
    byId("state").textContent = error.message;
  }
});

byId("open-settings").addEventListener("click", () => { byId("settings").showModal(); showStatus(); });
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

/* ---- Start ---- */

(async () => {
  const [status, reply] = await Promise.all([showStatus(), ask("/commands").catch(() => null)]);
  if (!reply) return;
  const commands = (await reply.json()).reverse();
  const hour = new Date().getHours();
  byId("hello").textContent = hour < 5 ? "Still up?" : hour < 12 ? "Good morning." : hour < 18 ? "Good afternoon." : "Good evening.";
  const now = commands.filter(command => command.id > (status?.conversation_after ?? 0));
  showWelcome(!now.length);
  for (const command of now) finishTurn(addTurn(command.text), command);
  document.querySelector("main").scrollTop = 1e9;
})();
