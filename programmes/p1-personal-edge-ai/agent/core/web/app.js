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
  const [words, list = ""] = text.split(/\n+\**Sources:?\**:?\s*\n/);
  const sources = [...list.matchAll(/\[([^\]\n]+)\]\((https?:\/\/[^\s)]+)\)/g)].map(m => [m[1], m[2]]);
  return sources.length ? { words, sources } : { words: text, sources };
}

// Shows **bold**, `code`, links and code blocks. Everything else stays as it was typed.
function write(element, text) {
  element.replaceChildren();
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
  turn.append(make("div", "asked", asked), make("div", "answer"), make("div", "trip"));
  byId("log").append(turn);
  byId("welcome").hidden = true;
  return turn;
}

function finishTurn(turn, command, trip) {
  const [, answer, times] = turn.children;
  turn.classList.toggle("cloud", command.result?.node === "claude");
  const picture = answer.querySelector("img");
  const { words: answerWords, sources } = split(command.result?.text ?? "Saved before Cauta could act on commands.");
  write(answer, answerWords);
  if (picture) answer.prepend(picture);
  if (sources.length) {
    const cards = make("div", "sources");
    for (const [title, address] of sources) {
      const card = link(title, address, "source");
      card.append(make("small", "", new URL(address).hostname.replace(/^www\./, "")));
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
    pieces.push(["wait", wait, `Claude thinking ${time(wait)}`]);
    pieces.push(["write", took["whole answer"] - wait, `writing ${time(took["whole answer"] - wait)}`]);
  }
  const bar = make("div", "bar");
  for (const [kind, ms] of pieces) {
    const piece = make("i", kind);
    piece.style.flexGrow = ms;
    bar.append(piece);
  }
  const words = [new Date(command.received_at).toLocaleTimeString([], { timeStyle: "short" })];
  words.push(...pieces.map(piece => piece[2]));
  if (trip) words.push(`${time(trip)} in all`);
  if (command.usage) words.push(command.usage.model);
  times.replaceChildren(bar, words.join(" · "));
}

const toBottom = () => document.querySelector("main").scrollTo(0, 1e9);

/* ---- Sending ---- */

async function send(text) {
  const start = performance.now();
  const turn = addTurn(text);
  const answer = turn.children[1];
  toBottom();
  byId("send").disabled = true;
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
    let waiting = "";
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      const lines = (waiting + value).split("\n");
      waiting = lines.pop(); // the last piece may be half a line
      for (const line of lines.map(line => JSON.parse(line))) {
        if (line.type === "started" && line.node === "claude") {
          turn.classList.add("cloud");
          setState("cloud", "Claude is thinking, in the cloud");
        } else if (line.type === "choice") {
          setState("cloud", `Asking Claude ${line.model[0].toUpperCase() + line.model.slice(1)}: ${line.reason}`);
        } else if (line.type === "working") {
          setState("cloud", line.text);
        } else if (line.type === "photo") {
          picture = make("img");
          Object.assign(picture, { src: `data:image/jpeg;base64,${line.data}`, alt: "Photo from Cauta's camera" });
          answer.replaceChildren(picture);
        } else if (line.type === "words") {
          soFar += line.text;
          write(answer, split(soFar).words);
          if (picture) answer.prepend(picture);
          sayNewSentences(split(soFar).words);
        } else if (line.type === "done") {
          finished = true;
          finishTurn(turn, line.command, performance.now() - start);
          const { words, sources } = split(line.command.result.text);
          sayNewSentences(words, true);
          if (sources.length) sayAlso("I've put the results on your screen.");
        }
      }
      toBottom();
    }
    if (!finished) throw new Error("The connection closed early. Reload to see the saved answer.");
  } catch (error) {
    answer.append(make("p", "", `Something went wrong: ${error.message}`));
  }
  setState("idle", "Ready");
  byId("send").disabled = false;
  toBottom();
  showStatus();
}

const box = byId("text");
const fit = () => { box.style.height = "auto"; box.style.height = `${box.scrollHeight + 2}px`; };
box.addEventListener("input", fit);
box.addEventListener("keydown", event => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    byId("form").requestSubmit();
  }
});
byId("form").addEventListener("submit", event => {
  event.preventDefault();
  const text = box.value.trim();
  if (!text || byId("send").disabled) return;
  box.value = "";
  fit();
  closePanel();
  send(text);
});
document.querySelectorAll(".ideas button").forEach(idea =>
  idea.addEventListener("click", () => byId("send").disabled || send(idea.textContent)));

/* ---- Reading aloud. Only voices stored on this device are offered, so no text leaves it. ---- */

const canSpeak = "speechSynthesis" in window;
let said = 0;

function hush() {
  said = 0;
  if (canSpeak) speechSynthesis.cancel();
}

function sayNewSentences(text, isLast = false) {
  if (!canSpeak || !byId("speak").checked) return;
  const fresh = text.slice(said);
  const end = isLast ? fresh.length : Math.max(...[...fresh.matchAll(/[.!?](?=\s)/g)].map(m => m.index + 1), 0);
  if (!end) return;
  said += end;
  const speech = new SpeechSynthesisUtterance(fresh.slice(0, end).replace(/[`*#]/g, ""));
  const voice = speechSynthesis.getVoices().find(voice => voice.voiceURI === byId("voice").value);
  if (!voice) return;
  speech.voice = voice;
  speech.lang = voice.lang;
  speechSynthesis.speak(speech);
}

function sayAlso(words) {
  said = 0;
  sayNewSentences(words, true);
}

function listVoices() {
  const voices = canSpeak ? speechSynthesis.getVoices().filter(voice => voice.localService) : [];
  const mine = navigator.language.slice(0, 2);
  voices.sort((a, b) => b.lang.startsWith(mine) - a.lang.startsWith(mine) || a.name.localeCompare(b.name));
  const favourite = localStorage.getItem("voice") ?? voices.find(voice => voice.default)?.voiceURI;
  byId("voice").replaceChildren(...voices.map(voice =>
    new Option(`${voice.name} (${voice.lang})`, voice.voiceURI, false, voice.voiceURI === favourite)));
  byId("voice").disabled = byId("speak").disabled = !voices.length;
  byId("voice-note").textContent = voices.length
    ? "Speech is made on this device, not in the cloud."
    : "This browser has no voices of its own.";
}
byId("speak").checked = localStorage.getItem("speak") === "yes";
byId("speak").addEventListener("change", event => {
  localStorage.setItem("speak", event.target.checked ? "yes" : "no");
  hush();
  if (event.target.checked) sayNewSentences("I'll read answers aloud.", true);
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

const about = { auto: "Cauta decides", haiku: "quickest", sonnet: "everyday", opus: "hardest questions" };

function fill(id, values, chosen) {
  if (document.activeElement === byId(id)) return; // do not change it while it is being used
  byId(id).replaceChildren(...values.map(value =>
    new Option(value[0].toUpperCase() + value.slice(1) + (id === "model" ? `, ${about[value]}` : ""), value, false, value === chosen)));
  if (id === "model") byId(id).append(Object.assign(new Option("Fable, needs extra paid credits"), { disabled: true }));
}

function tag(id, words, kind = "") {
  byId(id).textContent = words;
  byId(id).className = `tag ${kind}`;
}

async function showStatus() {
  try {
    const status = await (await ask("/status")).json();
    const claude = status.claude;
    tag("claude-state", claude.state, claude.state === "ready" ? "" : "bad");
    byId("claude-detail").textContent = claude.state !== "ready" ? "Cauta can only run fixed commands."
      : `${claude.plan ?? "Unknown"} plan` + (claude.ends ? `, sign in again by ${new Date(claude.ends).toLocaleDateString([], { dateStyle: "medium" })}` : "");
    fill("model", status.models, status.model);
    fill("effort", status.efforts, status.effort);
    const gemini = status.gemini.state;
    tag("gemini-state", gemini, gemini === "signed in" ? "" : "off");
    byId("gemini-detail").textContent = gemini === "signed in" ? "Signed in. Cauta can't use it for answers yet."
      : gemini === "signed out" ? "Installed. Sign in to go on." : "Google's Antigravity program isn't answering.";
    tag("pi-state", "online");
    byId("pi-detail").textContent = status.pi_heat ? `Running Cauta at ${status.pi_heat} °C.` : "Running Cauta.";
    byId("usage").replaceChildren(...(status.used_today.length
      ? status.used_today.map(use => make("p", "", `${use.backend[0].toUpperCase() + use.backend.slice(1)}: ${use.questions} ${use.questions === 1 ? "question" : "questions"}, ${use.tokens_in.toLocaleString()} tokens read, ${use.tokens_out.toLocaleString()} written`))
      : [make("p", "", "No questions to a model yet.")]));
    return status;
  } catch (error) {
    tag("pi-state", "no answer", "bad");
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

/* ---- Camera ---- */

let viewUrl = "";
document.querySelectorAll("[data-move]").forEach(button => button.addEventListener("click", async () => {
  const buttons = document.querySelectorAll("[data-move]");
  buttons.forEach(one => (one.disabled = true));
  byId("view-note").textContent = "Looking…";
  try {
    const move = button.dataset.move;
    const reply = await ask(`/camera${move && `?move=${move}`}`, { method: "POST" });
    URL.revokeObjectURL(viewUrl);
    byId("view").src = viewUrl = URL.createObjectURL(await reply.blob());
    byId("view").hidden = false;
    byId("view-note").textContent = `Taken at ${new Date().toLocaleTimeString()}. Not saved.`;
  } catch (error) {
    byId("view-note").textContent = error.message;
  }
  buttons.forEach(one => (one.disabled = false));
}));

const divider = () => make("div", "divider", "New conversation");
byId("new").addEventListener("click", async () => {
  if (byId("send").disabled) return;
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

function closePanel() {
  document.body.classList.remove("panel-open");
  byId("panel-button").textContent = "Settings";
  byId("panel-button").setAttribute("aria-expanded", "false");
}
byId("panel-button").addEventListener("click", () => {
  if (document.body.classList.contains("panel-open")) return closePanel();
  document.body.classList.add("panel-open");
  byId("panel-button").textContent = "Close";
  byId("panel-button").setAttribute("aria-expanded", "true");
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
  byId("welcome").hidden = commands.length > 0;
  let isOld = false;
  for (const command of commands) {
    const wasOld = isOld;
    isOld = command.id <= (status?.conversation_after ?? 0);
    if (wasOld && !isOld) byId("log").append(divider());
    finishTurn(addTurn(command.text), command);
  }
  if (isOld) byId("log").append(divider());
  toBottom();
})();
