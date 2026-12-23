// Cauta on the Even Realities G2, worn all day and used with the R1 ring.
//   press         talk; press again to stop. While it answers: stop it. On a question: choose.
//   turn          pages of the answer, or No / Yes
//   press twice   put it away; when nothing is shown, leave
// The Pi knows everything. This page only asks "what is new?", so nothing is lost when the phone puts it to sleep.
const pretend = new URLSearchParams(location.search).has("pretend");
const sdk = await import(pretend ? "./pretend.js" : "./sdk.js");
const byId = id => document.getElementById(id), rest = ms => new Promise(done => setTimeout(done, ms));
const PAGE = `glasses-${Math.random().toString(36).slice(2, 10)}`;
const WIDE = 492, LINES = 8, QUIET_MS = 12000, NO_WORDS_MS = 9000;
const HEAD = 1, BODY = 2, FOOT = 3, RING = 4;

const bridge = await sdk.waitForEvenAppBridge();
let base = await bridge.getLocalStorage("pi") || (location.pathname.startsWith("/glasses/app") ? location.origin : "");
let key = await bridge.getLocalStorage("key") || "";
let now = { number: 0, mood: "rest", heard: "", doing: "", answer: "", note: "", ask: null }, facts = {};
let lost = false, page = 0, turned = false, yes = false, awayAt = 0, noteSeen = "", talk = null, lastChange = Date.now(), problem = "";

// ---- The Pi ----

const ask = (path, options = {}) => fetch(`${base}/glasses${path}`, { ...options, headers: { Authorization: `Bearer ${key}`, "Content-Type": "application/json", ...options.headers } });
let waiting = new AbortController();

async function follow() {
  for (let wait = 1000; ;) {
    if (!key || !base) { await rest(500); continue; }
    try {
      waiting = new AbortController();
      const late = setTimeout(() => waiting.abort(), 35000);
      const reply = await ask(lost || !now.number ? "" : `?after=${now.number}`, { signal: waiting.signal }).finally(() => clearTimeout(late));
      if (reply.status === 401) { await signOut(); continue; }
      if (!reply.ok) throw new Error(reply.status);
      const news = await reply.json(), changed = news.number !== now.number;
      if (changed && now.number) { lastChange = Date.now(); problem = ""; }
      if (news.heard !== now.heard || news.mood === "listening") { page = 0; turned = false; }
      if (news.ask?.id !== now.ask?.id) yes = false; // a new question begins with "No"
      now = news; wait = 1000;
      if (lost || changed) { lost = false; draw(); }
    } catch {
      if (!lost && !document.hidden) { lost = true; draw(); }
      await rest(wait);
      wait = Math.min(wait * 2, 15000);
    }
  }
}

// ---- The words on the glasses ----

const measure = document.createElement("canvas").getContext("2d");
measure.font = "28px sans-serif"; // about as wide as the letters of the glasses, a little wider to be safe
function lines(text) {
  const all = [];
  for (const part of text.split("\n")) {
    let line = "";
    for (let word of part.split(" ")) {
      while (measure.measureText(word).width > WIDE) { all.push(word.slice(0, 24)); word = word.slice(24); }
      if (line && measure.measureText(`${line} ${word}`).width > WIDE) { all.push(line); line = word; } else line = line ? `${line} ${word}` : word;
    }
    all.push(line);
  }
  return all;
}
const pages = text => { const all = lines(text), found = []; for (let i = 0; i < all.length; i += LINES) found.push(all.slice(i, i + LINES).join("\n")); return found; };
// The glasses have only one kind of letter. What it cannot draw is left out.
const drawable = text => text.replace(/[‘’]/g, "'").replace(/[“”]/g, '"').replace(/[–—]/g, "-").replace(/…/g, "...").replace(/\p{Extended_Pictographic}|\uFE0F|\u200D/gu, "");

function look() { // what to show now: [top, middle, bottom, ring]
  if (!key) return ["Cauta", "Open Cauta in the Even app\nand sign in once.", "", "still"];
  if (problem) return ["Cauta", problem, "Press to try again", "still"];
  if (now.ask) return ["May I?", [now.ask.text, now.ask.detail].filter(Boolean).map(drawable).flatMap(lines).slice(0, LINES).join("\n"), yes ? "     No          ▶ Yes" : "▶ No             Yes", "still"];
  if (talk) return ["Listening", lines(drawable(talk.words)).slice(-LINES).join("\n") || " ", "Press to stop", "listening"];
  if (now.note && now.note !== noteSeen) return ["Reminder", lines(drawable(now.note)).slice(0, LINES).join("\n"), "Press when seen", "still"];
  if (now.mood !== "rest" && awayAt !== now.number) {
    if (now.mood === "listening") return ["Listening", lines(drawable(now.heard)).slice(-LINES).join("\n"), "", "listening"];
    if (now.mood === "thinking") return ["Thinking", lines(drawable(now.doing || now.heard)).slice(0, LINES).join("\n"), "Press to stop", "thinking"];
    const all = pages(drawable(now.answer) || " ");
    page = Math.min(page, all.length - 1);
    const done = now.mood === "done", dots = all.length > 1 ? all.map((_, i) => i === page ? "●" : "○").slice(0, 20).join(" ") : "";
    return [{ answering: "Answering", speaking: "Speaking" }[now.mood] ?? "Cauta", all[page], dots || (done ? "Press to talk" : "Press to stop"), done ? "still" : "speaking"];
  }
  if (lost) return ["No line to your Pi", "Is Tailscale on?\nI keep trying.", "", "still"];
  if (Date.now() - lastChange > QUIET_MS) return [" ", " ", "○", "gone"]; // all day: almost nothing in your view
  const told = [facts.weather && `${facts.weather.now} °C, ${facts.weather.sky}`, facts.reminder?.text && `Next: ${facts.reminder.text}`, facts.idea?.text].filter(Boolean);
  return ["Cauta", lines(drawable(told.join("\n") || "Ready when you are.")).slice(0, LINES).join("\n"), "Press to talk", "still"];
}

const shown = {};
let drawing = false, again = false, ringMood = "still";
async function draw() { // one after the other: the glasses take about ten changes a second
  if (drawing) { again = true; return; }
  drawing = true;
  do {
    again = false;
    const [head, body, foot, mood] = look();
    ringMood = mood;
    for (const [id, name, text] of [[BODY, "body", body], [HEAD, "head", head], [FOOT, "foot", foot]]) {
      const content = text || " ";
      if (shown[id] === content) continue;
      shown[id] = content;
      await bridge.textContainerUpgrade(make("TextContainerUpgrade", { containerID: id, containerName: name, contentOffset: 0, contentLength: content.length, content })).catch(() => delete shown[id]);
    }
  } while (again);
  drawing = false;
  byId("say").textContent = key ? lost ? "I can't reach your Pi. Is Tailscale on?" : "Connected. Press your ring to talk." : "Sign in once. The glasses keep a key of their own, not your password.";
}

// ---- The ring, in the three greens of the glasses ----

const SIZE = 64, art = document.createElement("canvas"), pen = art.getContext("2d");
art.width = art.height = SIZE;
let time = 0, painted = "";
async function paintRing() {
  pen.fillStyle = "#000"; pen.fillRect(0, 0, SIZE, SIZE);
  if (ringMood !== "gone") [["#5a5a5a", 0, 4], ["#9a9a9a", 1.9, 3.2], ["#fff", 3.9, 2.4]].forEach(([colour, phase, width], number) => {
    const radius = SIZE * .36, deep = radius * (ringMood === "still" ? .14 : .2);
    pen.beginPath();
    for (let i = 0; i <= 90; i++) {
      const at = i / 90 * Math.PI * 2, far = radius + deep * Math.sin(3 * at + phase + time * (number % 2 ? -1 : 1)) * (.6 + .4 * Math.cos(at - phase + time * .6));
      pen.lineTo(SIZE / 2 + far * Math.cos(at + time * .2), SIZE / 2 + far * Math.sin(at + time * .2));
    }
    pen.closePath(); pen.strokeStyle = colour; pen.lineWidth = width; pen.stroke();
  });
  const picture = await new Promise(done => art.toBlob(done, "image/png"));
  await bridge.updateImageRawData(make("ImageRawDataUpdate", { containerID: RING, containerName: "ring", imageData: new Uint8Array(await picture.arrayBuffer()) }));
}
async function turnRing() {
  for (; ;) {
    const moves = !["still", "gone"].includes(ringMood);
    if (moves || painted !== ringMood) {
      const mood = ringMood;
      if (moves) time += .35;
      await paintRing().then(() => { painted = mood; }, () => rest(1000));
    }
    await rest(moves ? 280 : 200); // the words come first, so the ring moves calmly
  }
}

// ---- Talking ----

async function listen() {
  const line = new WebSocket(`${base.replace(/^http/, "ws")}/glasses/listen?page=${PAGE}&phone=1`, ["cauta", key]);
  line.binaryType = "arraybuffer";
  talk = { line, words: "" };
  const mine = talk;
  let silence = setTimeout(() => talk === mine && endTalk(), NO_WORDS_MS);
  line.onopen = async () => { line.send("mine"); if (await bridge.audioControl(true) === false && talk === mine) { endTalk(); problem = "The microphone did not start."; draw(); } };
  line.onmessage = ({ data }) => {
    const { partial, final, error, other } = JSON.parse(data);
    if (talk !== mine) return;
    if (error) { endTalk(); problem = error; return draw(); }
    if (other) { talk.words = "(Someone else spoke)"; return draw(); }
    if (partial ?? final) { clearTimeout(silence); talk.words = partial ?? final; draw(); }
    if (final) { const words = final.trim(); endTalk(true); if (words) say(words); }
  };
  line.onclose = () => { clearTimeout(silence); if (talk === mine) endTalk(); };
  draw();
}
function endTalk(keep = false) {
  const { line } = talk ?? {};
  talk = null;
  bridge.audioControl(false).catch?.(() => { });
  line?.close();
  if (!keep) { lastChange = Date.now(); awayAt = now.number; }
  draw();
}
async function say(text) {
  now = { ...now, mood: "thinking", heard: text, doing: "", answer: "" }; page = 0; draw();
  try {
    const reply = await ask("/ask", { method: "POST", body: JSON.stringify({ text, page: PAGE, spoken: true }) });
    if (!reply.ok) throw new Error(await reply.text());
    await reply.text(); // the words themselves arrive with the news
  } catch (error) { problem = `That did not reach your Pi.\n${String(error.message).slice(0, 80)}`; draw(); }
}

// ---- The ring on your finger, and the touch on the glasses ----

async function press() {
  if (problem) problem = "";
  if (now.ask) { const { id } = now.ask; now.ask = null; draw(); await ask(`/approve/${id}/${yes ? "yes" : "no"}`, { method: "POST" }).catch(() => { }); return; }
  if (talk) return endTalk();
  if (now.note && now.note !== noteSeen) { noteSeen = now.note; lastChange = Date.now(); return draw(); }
  if (awayAt !== now.number && ["thinking", "answering", "speaking"].includes(now.mood)) return ask("/stop", { method: "POST" }).catch(() => { });
  if (key && base) listen();
}
let turnedAt = 0;
function turn(by) {
  if (Date.now() - turnedAt < 300) return; // one turn of the ring can arrive twice
  turnedAt = Date.now();
  if (now.ask) { yes = by > 0; return draw(); }
  turned = true;
  page = Math.max(0, page + by);
  lastChange = Date.now();
  draw();
}
function twice() {
  if (talk) return endTalk();
  if (now.ask) { yes = false; return press(); }
  const nothing = now.mood === "rest" || awayAt === now.number;
  if (nothing && !problem) return bridge.shutDownPageContainer(1); // asks whether to leave
  problem = ""; awayAt = now.number; lastChange = Date.now();
  draw();
}

bridge.onEvenHubEvent(event => {
  const sound = event.audioEvent?.audioPcm;
  if (sound) { if (talk?.line.readyState === WebSocket.OPEN) talk.line.send(sound instanceof Uint8Array ? sound : new Uint8Array(sound)); return; }
  const kind = (event.sysEvent ?? event.textEvent ?? event.listEvent)?.eventType ?? 0; // a press can arrive without its number
  if (kind === 0) press();
  else if (kind === 1) turn(-1);
  else if (kind === 2) turn(1);
  else if (kind === 3) twice();
  else if (kind === 4) { lastChange = Date.now(); waiting.abort(); lost = false; glance(); draw(); } // back in front: ask at once
  else if ([5, 6, 7].includes(kind) && talk) endTalk(); // never listens unseen
});

// ---- Reading along: the pages turn by themselves at the pace of the voice, until you turn one yourself ----

async function readAlong() {
  for (; ;) {
    await rest(1000);
    if (turned || !["answering", "speaking"].includes(now.mood)) continue;
    const all = pages(drawable(now.answer)), at = page, number = now.heard;
    if (at >= all.length - 1) continue;
    await rest(all[at].length / 15 * 1000);
    if (!turned && page === at && now.heard === number) { page++; draw(); }
  }
}

// ---- Signing in ----

async function signOut() { key = ""; now.number = 0; await bridge.setLocalStorage("key", ""); showSignIn(); draw(); }
function showSignIn() { byId("sign-in").hidden = !!key; byId("out").hidden = !key; byId("address").hidden = location.pathname.startsWith("/glasses/app"); byId("address").value = base; }
byId("out").onclick = signOut;
byId("sign-in").onsubmit = async event => {
  event.preventDefault();
  base = (byId("address").value.trim() || base).replace(/\/+$/, "");
  try {
    const reply = await fetch(`${base}/glasses/key`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ password: byId("password").value }) });
    if (!reply.ok) { byId("say").textContent = await reply.text(); return; }
    key = (await reply.json()).key;
  } catch { byId("say").textContent = "I can't reach your Pi there. Is Tailscale on?"; return; }
  byId("password").value = "";
  await bridge.setLocalStorage("pi", base); await bridge.setLocalStorage("key", key);
  lastChange = Date.now(); showSignIn(); glance(); draw();
};
const glance = () => key && ask("/glance").then(reply => reply.ok ? reply.json() : {}).then(found => { facts = found; draw(); }, () => { });

// ---- Start ----

const make = (name, fields) => sdk[name] ? new sdk[name](fields) : fields;
const text = (containerID, containerName, yPosition, height, more = {}) => make("TextContainerProperty", { xPosition: 80, yPosition, width: 496, height, borderWidth: 0, borderColor: 0, borderRadius: 0, paddingLength: 0, containerID, containerName, isEventCapture: 0, content: " ", ...more });
const layout = {
  containerTotalNum: 4,
  textObject: [text(HEAD, "head", 0, 32), text(BODY, "body", 34, 220, { isEventCapture: 1 }), text(FOOT, "foot", 256, 32)],
  imageObject: [make("ImageContainerProperty", { xPosition: 4, yPosition: 4, width: SIZE, height: SIZE, containerID: RING, containerName: "ring" })],
};
if (await bridge.createStartUpPageContainer(make("CreateStartUpPageContainer", layout)) !== 0) await bridge.rebuildPageContainer(make("RebuildPageContainer", layout)); // the page was loaded again
showSignIn(); glance(); draw(); follow(); turnRing(); readAlong();
setInterval(draw, 4000); // to go quiet after a while
setInterval(glance, 15 * 60 * 1000);
