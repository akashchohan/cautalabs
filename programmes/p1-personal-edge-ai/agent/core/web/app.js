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
let onCall = ""; // the app you are in a call with; then nothing is listened to
let lastTalk = -1e9; // when you and Cauta last said something to each other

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

// Shows headings, lists, tables, **bold**, `code`, links and code blocks. Everything else stays as typed.
function write(element, text) {
  element.replaceChildren();
  text = text.replace(SOUNDS, ""); // sounds are for the voice, not for reading
  text.split(/```[^\n]*\n([\s\S]*?)(?:```|$)/).forEach((part, i) => {
    if (i % 2) element.append(make("pre", "", part.trimEnd())); else writeLines(element, part);
  });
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
    if (name === "ul" || name === "ol") writeWords(open.appendChild(make("li")), words);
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
  for (const piece of words.split(/(`[^`\n]+`|\*\*[^*\n]+\*\*|\[[^\]\n]+\]\(https?:\/\/[^\s)]+\))/)) {
    if (/^`[^`]+`$/.test(piece)) element.append(make("code", "", piece.slice(1, -1)));
    else if (/^\*\*[^*]+\*\*$/.test(piece)) element.append(make("strong", "", piece.slice(2, -2)));
    else if (LINK.test(piece)) element.append(link(...piece.match(LINK).slice(1)));
    else element.append(piece);
  }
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

// A new message while Cauta is still busy takes its place.
async function sendNext(text, spoken = false) {
  await stopAnswer();
  if (busy) return;
  finished = send(text, spoken);
  await finished;
}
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
  sentAt = performance.now();
  sentText = spoken ? text : "";
  showSend();
  setState("home", "Working");
  addStep("Heard you", true);
  hush();
  talking = spoken || isSpeaking();
  let soFar = "", over = false, picture = null;
  try {
    const reply = await ask("/commands", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, cut: cutAt }),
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
          over = true;
          addStep("Done");
          finishTurn(turn, line.command, performance.now() - start);
          const { words, sources } = split(soFar || line.command.result.text);
          sayNewSentences(words, true);
          if (sources.length && talking) say("I've put the results on your screen.");
        }
      }
      toBottom();
    }
    if (!over) throw new Error("The connection closed early. Reload to see the saved answer.");
  } catch (error) {
    answer.append(make("p", "", `Something went wrong: ${error.message}`));
  }
  waiting.remove();
  busy = false;
  cutAt = "";
  lastTalk = performance.now();
  setState("idle", listening ? "Listening" : "Ready");
  showSend();
  toBottom();
  showStatus();
  showReminders().catch(() => {});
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
// While Cauta works, the send button becomes a stop button.
const showSend = () => {
  byId("send").disabled = !busy && !box.value.trim();
  byId("send").title = busy ? "Stop" : "Send";
  byId("send").setAttribute("aria-label", busy ? "Stop" : "Send");
  byId("send").querySelector("use").setAttribute("href", busy ? "#i-stop" : "#i-send");
};
let sentAt = 0, sentText = ""; // the newest spoken message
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
  idea.addEventListener("click", () => busy || sendNext(idea.textContent)));

/* ---- Reading aloud. The natural voice is made on the Mac; the others are stored on this device. ---- */

const canSpeak = "speechSynthesis" in window;
const isSpeaking = () => byId("speak").checked;
const NATURAL = "natural";
const HUMAN = [["Natural, bright", NATURAL], ["Natural, warm", "natural-drama-2"], ["Natural, deep", "natural-drama-3"], ["Simple, uses less memory", "natural-turbo"]];
const SOUNDS = /\s*\[(clear throat|sigh|shush|cough|groan|sniff|gasp|chuckle|laugh)\]/gi;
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
  output?.volume.gain.setTargetAtTime(1, output.audio.currentTime + 0.05, 0.01);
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

const spokenLately = []; // Cauta's own words, so it does not answer itself
function say(words) {
  spokenLately.push(...plain(words));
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
    mood();
    await playSpeech(speech, signal);
  }).catch(error => {
    if (!signal.aborted) byId("voice-note").textContent = `The natural voice stopped: ${error.message ?? error}`;
  }).finally(() => { if (!signal.aborted) { playing -= 1; mood(); if (!playing) lastTalk = performance.now(); } });
}

// Speech arrives in pieces, and plays while the rest is still being made on the Mac.
function makeSpeech(words, signal) {
  const speech = { pieces: [], over: false, error: null, wake() {} };
  const [voice, speaker = ""] = byId("voice").value.split("-").slice(1);
  (async () => {
    const reply = await fetch(`/voice?voice=${voice ?? ""}&speaker=${speaker}`, { method: "POST", body: words, signal });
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
      speech.pieces.push(sound);
      speech.wake();
    }
  })().catch(error => (speech.error = error)).finally(() => { speech.over = true; speech.wake(); });
  return speech;
}
async function playSpeech(speech, signal) {
  const { audio, volume } = speakers(), sources = [], stop = watchLoudness();
  signal.addEventListener("abort", () => { sources.forEach(source => source.stop()); speech.wake(); });
  await audio.resume();
  await output.player?.play().catch(() => {});
  let at = 0, last = Promise.resolve();
  for (let i = 0; !signal.aborted; i++) {
    while (!speech.pieces[i] && !speech.over && !signal.aborted) await new Promise(next => (speech.wake = next));
    if (signal.aborted || !speech.pieces[i]) break;
    const source = audio.createBufferSource();
    source.buffer = speech.pieces[i];
    source.connect(volume);
    at = Math.max(at, audio.currentTime + (i ? 0.05 : 0.12)); // a little in reserve, so it does not stutter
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
    volume.connect(meter);
    if (audio.setSinkId) meter.connect(audio.destination);
    else { // Safari and Firefox choose the speaker on a player instead
      const way = audio.createMediaStreamDestination();
      meter.connect(way);
      output.player = Object.assign(new Audio(), { srcObject: way.stream, autoplay: true });
    }
    useSpeaker();
  }
  return output;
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

// Short phrases made ready beforehand, so there is no silence while Cauta starts on something longer.
const phrases = new Map();
function preparePhrases() {
  if (!naturalReady || phrases.size) return;
  for (const words of ["Hmm, let me have a look.", "Okay, um, one second.", "Right, let me check that."]) {
    phrases.set(words, makeSpeech(words, new AbortController().signal));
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
    ...HUMAN.map(([name, value]) => Object.assign(new Option(naturalReady ? name : `${name} (Mac not connected)`, value, value === NATURAL, value === favourite), { disabled: !naturalReady })),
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
  phrases.clear();
  hush();
  sayAlso("This is how I sound.");
  said = 0;
});
if (canSpeak) speechSynthesis.addEventListener("voiceschanged", listVoices);
listVoices();

/* ---- Talking to Cauta. Sound goes to your own machines, and only while the microphone is on. ---- */


const PRETEND = /\((virtual|aggregate)\)|virtual|blackhole|loopback|soundflower|zoomaudio|teams audio|webexmedia/i;
const isReal = device => device.deviceId && !["default", "communications"].includes(device.deviceId) && device.label && !PRETEND.test(device.label);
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
    const chosen = localStorage.getItem(id) ?? "", all = devices.filter(device => device.kind === kind);
    const short = label => label.replace(/^Default - /, "").replace(/ \((built-in|displayport|bluetooth|usb|hdmi|airplay|virtual|aggregate|[0-9a-f]{4}:[0-9a-f]{4})\)$/i, "");
    const found = all.filter(device => device.deviceId && !["default", "communications"].includes(device.deviceId));
    const real = found.filter(device => !PRETEND.test(device.label)), pretend = found.filter(device => PRETEND.test(device.label));
    let usual = all.find(device => device.deviceId === "default")?.label ?? "";
    if (id === "microphone" && PRETEND.test(usual) && real.length) usual = real[0].label;
    const option = (device, i) => new Option(short(device.label) || `${title(id)} ${i + 1}`, device.deviceId, false, device.deviceId === chosen);
    byId(id).replaceChildren(new Option(usual ? `Automatic (${short(usual)})` : "Automatic", ""), ...real.map(option));
    if (pretend.length) {
      const group = Object.assign(make("optgroup"), { label: "Made by apps, usually silent" });
      group.append(...pretend.map(option));
      byId(id).append(group);
    }
    if (chosen && !found.some(device => device.deviceId === chosen)) byId(id).append(new Option("Your last choice (not connected)", chosen, false, true));
  }
}
function offerFix(words, action) {
  Object.assign(byId("sound-fix"), { hidden: false, textContent: words, onclick: action });
}
navigator.mediaDevices?.addEventListener("devicechange", () => { listDevices(); useSpeaker(); });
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
  lastTalk = performance.now(); // you pressed the button, so the first minute needs no name
  setState("idle", "Listening");
  preparePhrases();
  mic.port.onmessage = ({ data }) => {
    if (!playing) ring.loud = busy ? 0 : Math.min(1, data.loud * 8);
    if (line.readyState === WebSocket.OPEN && !onCall) line.send(data.sound); // also while it speaks, so you can interrupt
  };
  line.addEventListener("message", ({ data }) => {
    const news = JSON.parse(data), { partial, final, error } = news;
    if (error) { stopListening(); return setState("idle", error); }
    if (news.other) {
      if (!busy) { box.value = ""; fit(); showSend(); setState("idle", "Someone else spoke, so I ignored it"); }
      return;
    }
    if ("call" in news) {
      onCall = news.call;
      box.value = "";
      return setState("idle", onCall ? `You're in a call (${onCall}), so I'm not listening` : "Listening");
    }
    if (news.learned) return learned(news);
    if (byId("learn").open) return;
    heard(partial ?? "", final);
  });
  if (byId("learn").open) line.addEventListener("open", () => line.send("learn"));
  line.addEventListener("close", () => listening?.line === line && stopListening());
}

const plain = words => words.toLowerCase().replace(/[^a-z' ]/g, " ").split(/\s+/).filter(Boolean);
// Its own voice can come back through the microphone. Then most of the words are ones it just said.
function isEcho(words) {
  const mine = new Set(spokenLately);
  return words.filter(word => mine.has(word)).length > words.length * 0.7;
}
const NAMED = /\bcauta\b/i, HALT = /^(hey |ok(ay)? )?(cauta[, ]*)?(please )?(stop|wait|pause|shut up|be quiet|quiet|enough|hold on|never ?mind|cancel)( it| that| talking| please| now)*$/i;
const awake = () => !byId("by-name").checked || busy || playing || performance.now() - lastTalk < 60e3;

// Words arrive while you speak. final is the whole sentence, once you have finished.
function heard(partial, final) {
  const words = plain(final ?? partial), text = words.join(" ");
  if (!words.length) return;
  const talkingNow = playing > 0, halt = HALT.test(text);
  if (talkingNow && !halt && isEcho(words)) return;
  if (!awake() && !NAMED.test(text)) {
    if (final) setState("idle", "Say “Cauta” first");
    box.value = "";
    return;
  }
  // You talk while it speaks: it gets quieter at once, and stops after a second word.
  if (talkingNow) {
    output?.volume.gain.setTargetAtTime(0.25, output.audio.currentTime, 0.03);
    if (words.length > 1 || halt || final) {
      cutAt = nowSaying;
      hush();
    }
  }
  if (halt && (busy || talkingNow)) { if (final) { stopAnswer(); setState("idle", "Stopped"); } return; }
  // You went on after a short pause: it stops, and answers both parts together.
  const goesOn = busy && sentText && performance.now() - sentAt < 2500;
  if (final) {
    box.value = "";
    fit();
    if (/^(stop listening|goodbye|bye|that's all)$/.test(text)) return stopListening();
    lastTalk = performance.now();
    if (/^(hey |hi |ok |okay |hello )?cauta$/.test(text)) { setState("idle", "Yes? I'm listening"); return chime(); }
    return sendNext(goesOn ? `${sentText} ${final}` : final, true);
  }
  box.value = partial;
  fit();
  showSend();
}

function stopListening() {
  const open = listening;
  listening = null;
  onCall = "";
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
  const line = new EventSource("/news");
  line.addEventListener("message", ({ data }) => {
    const { text, due, missed } = JSON.parse(data), card = make("div", "reminder"), words = make("span", "", text), svg = CHECK.cloneNode(true);
    words.append(make("small", "", `${missed ? "While you were away, " : ""}${new Date(due).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}`));
    card.append(svg, words);
    if (!byId("welcome").hidden) byId("welcome").append(card); else byId("log").append(card);
    toBottom();
    showReminders();
    if (missed) return;
    chime();
    lastTalk = performance.now(); // you may answer without saying its name
    if (isSpeaking() || listening) { talking = true; say(`${text}.`.replace(/\.\.$/, ".")); }
  });
}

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
  byId("sound-menu").hidePopover();
  hush();
  stopListening();
  learned({ learned: 0 });
  byId("learn").showModal();
  await startListening();
  if (!listening) byId("learn-line").textContent = byId("state").textContent;
});
function learned({ learned, enough }) {
  document.querySelectorAll("#learn-dots li").forEach((dot, i) => dot.classList.toggle("done", i < learned));
  byId("learn-line").textContent = enough ? "Thank you. I know your voice now." : TO_READ[learned];
  if (enough) { setTimeout(() => byId("learn").close(), 1800); showStatus(); }
}
byId("learn").addEventListener("close", () => listening?.line.readyState === WebSocket.OPEN && listening.line.send("done"));
byId("by-name").checked = localStorage.getItem("by-name") !== "no";
byId("by-name").addEventListener("change", event => localStorage.setItem("by-name", event.target.checked ? "yes" : "no"));
byId("keep-voice").addEventListener("change", event => ask(`/choice/keep_voice/${event.target.checked ? "yes" : "no"}`, { method: "PUT" }).then(showStatus));
function showVoice({ knows_voice: known, keep_voice: keep, recordings }) {
  byId("learn-voice").textContent = known ? "Forget my voice" : "Teach it my voice";
  byId("learn-voice").dataset.known = known ? "yes" : "";
  byId("learn-note").textContent = known ? "Only your voice is answered." : "Five sentences, about a minute. Until then it listens to everyone.";
  byId("keep-voice").checked = keep === "yes";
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
  editFile(false);
  byId("file-view").scrollTop = 0;
  byId("file-edit").hidden = name.startsWith("days/");
  byId("file-remove").hidden = !name.startsWith("files/");
  byId("file-download").href = address;
  byId("file-download").download = name.split("/").pop();
  byId("file-note").textContent = name === "me.md" ? "Every model reads this. Cauta adds to it after conversations, and you can change it at any time."
    : name.startsWith("days/") ? "Everything you and Cauta said that day." : "You and Cauta can both change this file.";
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
  auto: "Judges each question by its meaning", haiku: "Quickest", sonnet: "Careful, still quick", opus: "Deepest thinking",
  helium: "Google, quick", hydrogen: "Google, deeper",
};
const CONTROL = {
  ask: "Cauta asks before it runs any script or command.",
  full: "Cauta acts at once. It asks only before it deletes something or spends money, and if a website, not you, gave it the idea to send something.",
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

// How full the conversation is. Claude Code summarises the older part long before it is full.
function showFull({ used, room } = {}) {
  byId("full").style.width = `${used ? Math.max(1.5, Math.min(100, used / 1200)) : 0}%`;
  byId("full-note").textContent = !used ? "Measured in quiet moments." : `${Math.round(used / 1000)} thousand of 120 thousand tokens. Then the older part is summarised by itself.`;
}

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
    fill("effort", status.efforts[status.model], status.effort, value => ({ xhigh: "Higher" })[value] ?? title(value));
    byId("effort-note").textContent = status.model === "auto"
      ? "Haiku always starts quickly. Your choice counts when Sonnet or Opus takes over."
      : `These are the levels ${title(status.model)} really has. More effort means better thinking and a longer wait.`;
    showFull(status.context);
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
    tag("ears-state", status.ears ? `on your ${status.ears}` : "not connected", status.ears ? "" : "off");
    showVoice(status);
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
  if (!busy) sendNext("What do you see?");
});

/* ---- Conversations. Each has its own thread with every model, so you can go back and carry on. ---- */

function showTurns(commands) {
  hush();
  byId("log").replaceChildren();
  showWelcome(!commands.length);
  for (const command of commands) finishTurn(addTurn(command.text), command);
  document.querySelector("main").scrollTop = 1e9;
}
async function openChat(number) { // without a number: a new one
  try {
    await stopAnswer();
    await ask(number ? `/conversations/${number}` : "/conversations", { method: "POST" });
    showTurns((await (await ask("/commands")).json()).reverse());
    setState("idle", listening ? "Listening" : "Ready");
    byId("chats").close();
    showStatus();
    box.focus();
  } catch (error) {
    byId("state").textContent = error.message;
  }
}
byId("new").addEventListener("click", () => openChat());

function dayName(date) {
  const days = Math.round((new Date().setHours(0, 0, 0, 0) - new Date(date).setHours(0, 0, 0, 0)) / 864e5);
  return days < 1 ? "Today" : days < 2 ? "Yesterday" : days < 7 ? "This week" : new Date(date).toLocaleDateString([], { month: "long", year: "numeric" });
}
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
  const [, reply] = await Promise.all([showStatus(), ask("/commands").catch(() => null)]);
  if (!reply) return;
  listenForNews();
  showReminders();
  const commands = (await reply.json()).reverse();
  const hour = new Date().getHours();
  byId("hello").textContent = hour < 5 ? "Still up?" : hour < 12 ? "Good morning." : hour < 18 ? "Good afternoon." : "Good evening.";
  showTurns(commands);
})();
