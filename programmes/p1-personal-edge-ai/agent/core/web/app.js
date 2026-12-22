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

function setState(state, words) {
  document.body.dataset.state = state;
  byId("state").textContent = words;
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
  byId("welcome").hidden = true;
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

async function send(text) {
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
  hush();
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
          setState("cloud", `Asking ${title(line.model)}: ${line.reason}`);
        } else if (line.type === "working") {
          setState("cloud", line.text);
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
          finishTurn(turn, line.command, performance.now() - start);
          const { words, sources } = split(line.command.result.text);
          sayNewSentences(words, true);
          if (sources.length && isSpeaking()) say("I've put the results on your screen.");
        }
      }
      toBottom();
    }
    if (!finished) throw new Error("The connection closed early. Reload to see the saved answer.");
  } catch (error) {
    answer.append(make("p", "", `Something went wrong: ${error.message}`));
  }
  waiting.remove();
  setState("idle", "Ready");
  busy = false;
  showSend();
  toBottom();
  showStatus();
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
const isSpeaking = () => byId("speak").getAttribute("aria-pressed") === "true";
const NATURAL = "natural";
const SOUNDS = /\s*\[(clear throat|sigh|shush|cough|groan|sniff|gasp|chuckle|laugh)\]/gi;
let said = 0, naturalReady = false, stopTalking = new AbortController(), talk = Promise.resolve();

function hush() {
  said = 0;
  stopTalking.abort();
  stopTalking = new AbortController();
  talk = Promise.resolve();
  if (canSpeak) speechSynthesis.cancel();
}

// Speak the first sentence as soon as it is written, then longer pieces, which sound more natural.
function sayNewSentences(text, isLast = false) {
  if (!isSpeaking()) return;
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
  const sound = fetch("/voice", { method: "POST", body: words, signal })
    .then(async reply => reply.ok ? URL.createObjectURL(await reply.blob()) : Promise.reject(await reply.text()));
  sound.catch(() => {}); // it is handled below, when its turn comes
  talk = talk.then(async () => {
    if (signal.aborted) return;
    const address = await sound;
    const player = new Audio(address);
    signal.addEventListener("abort", () => player.pause());
    await player.play();
    await new Promise(done => ["ended", "pause", "error"].forEach(name => player.addEventListener(name, done)));
    URL.revokeObjectURL(address);
  }).catch(error => {
    if (!signal.aborted) byId("voice-note").textContent = `The natural voice stopped: ${error.message ?? error}`;
  });
}

function sayAlso(words) {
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
    : "To use the natural voice, run mac/voice.sh on your Mac.";
}
function setSpeaking(on) {
  byId("speak").setAttribute("aria-pressed", on);
  localStorage.setItem("speak", on ? "yes" : "no");
}
setSpeaking(localStorage.getItem("speak") === "yes");
byId("speak").addEventListener("click", () => {
  setSpeaking(!isSpeaking());
  hush();
  byId("state").textContent = isSpeaking() ? "Reading answers aloud" : "Quiet";
  if (isSpeaking()) sayAlso("I'll read answers aloud.");
  said = 0;
});
byId("voice").addEventListener("change", event => {
  localStorage.setItem("voice", event.target.value);
  hush();
  sayNewSentences("This is how I sound.", true);
  said = 0;
});
if (canSpeak) speechSynthesis.addEventListener("voiceschanged", listVoices);
listVoices();

/* ---- Settings panel ---- */

const about = { haiku: "quick", sonnet: "everyday", opus: "hardest questions", helium: "Google", hydrogen: "Google" };
const title = word => word[0].toUpperCase() + word.slice(1);

function fill(id, values, chosen, words) {
  if (document.activeElement === byId(id)) return; // do not change it while it is being used
  byId(id).replaceChildren(...values.map(value => new Option(words(value), value, false, value === chosen)));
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
    fill("model", status.models, status.model, value => value === "auto" ? "Auto" : `${title(value)}, ${about[value] ?? ""}`);
    byId("model").append(Object.assign(new Option("Fable, needs extra paid credits"), { disabled: true }));
    fill("effort", status.efforts, status.effort, value => `${title(value)} effort`);
    const gemini = status.gemini.state;
    tag("gemini-state", gemini, gemini === "signed in" ? "" : "off");
    byId("gemini-detail").textContent = gemini === "signed in" ? "Signed in. Choose Helium or Hydrogen, or say \"ask Gemini\"."
      : gemini === "signed out" ? "Sign in to use it." : "Google's Antigravity program isn't answering.";
    tag("pi-state", "online");
    showCamera(status.camera);
    naturalReady = status.voice;
    listVoices();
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

for (const name of ["model", "effort"]) {
  byId(name).addEventListener("change", async event => {
    try {
      await ask(`/choice/${name}/${event.target.value}`, { method: "PUT" });
      byId("state").textContent = "Saved. It counts from your next question.";
    } catch (error) {
      byId("state").textContent = error.message;
      showStatus();
    }
  });
}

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

const divider = () => make("div", "divider", "New conversation");
byId("new").addEventListener("click", async () => {
  if (busy) return;
  try {
    await ask("/new-conversation", { method: "POST" });
    if (byId("log").lastChild && !byId("log").lastChild.matches(".divider")) byId("log").append(divider());
    byId("state").textContent = "Claude has started fresh";
    toBottom();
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

// A soft circle spreads from where a button is pressed.
document.addEventListener("pointerdown", event => {
  const button = event.target.closest("button");
  if (!button || button.disabled) return;
  const area = button.getBoundingClientRect(), ripple = make("span", "ripple");
  ripple.style.left = `${event.clientX - area.left}px`;
  ripple.style.top = `${event.clientY - area.top}px`;
  button.append(ripple);
  setTimeout(() => ripple.remove(), 600);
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
  byId("hello").textContent = hour < 5 ? "Hello" : hour < 12 ? "Good morning" : hour < 18 ? "Good afternoon" : "Good evening";
  byId("welcome").hidden = commands.length > 0;
  let isOld = false;
  for (const command of commands) {
    const wasOld = isOld;
    isOld = command.id <= (status?.conversation_after ?? 0);
    if (wasOld && !isOld) byId("log").append(divider());
    finishTurn(addTurn(command.text), command);
  }
  if (isOld) byId("log").append(divider());
  document.querySelector("main").scrollTop = 1e9;
})();
