// Cauta on the Even Realities G2, worn all day and used with the R1 ring. One place to stay in.
//   press         talk; it goes on listening after every answer until you press again. In a list: choose.
//                 While you talk: "I am done, answer me".
//   turn          pages, lists, No / Yes. On the start page: open the menu
//   press twice   one step back; on the start page: leave
//   hold          the menu, from anywhere
// The Pi knows everything and this page only asks "what is new?", so nothing is lost when the phone puts it to sleep.
// Long talks and ways are different: they run on the phone itself, so they also work without a network.
import { Keeper } from "./keep.js";
import { Way, metresIn, far } from "./way.js";
import * as draws from "./draw.js";
import { thought } from "./day.js";
const pretend = new URLSearchParams(location.search).has("pretend");
const stand = pretend && await import("./pretend.js"); // first, because Even's kit looks for the Even app when it starts
const sdk = await import("./sdk.js").catch(error => { if (stand) return stand; throw error; });
const byId = id => document.getElementById(id), rest = ms => new Promise(done => setTimeout(done, ms));
const PAGE = `glasses-${Math.random().toString(36).slice(2, 10)}`;
const VERSION = "0.4.7"; // the same as in glasses/app.json
const QUIET_MS = 20000, NO_WORDS_MS = 9000, NOBODY_MS = 180000, LOW = 30;
const HEAD = 1, BODY = 2, FOOT = 3, RING = 4, SIGN = 5, MARK = 6, HANDS = 7;

const bridge = await sdk.waitForEvenAppBridge();
const kept = async (name, usual) => { try { return JSON.parse(await bridge.getLocalStorage(name)) ?? usual; } catch { return usual; } };
const keep = (name, value) => bridge.setLocalStorage(name, JSON.stringify(value));
let base = await bridge.getLocalStorage("pi") || (location.pathname.startsWith("/glasses/app") ? location.origin : "");
let key = await bridge.getLocalStorage("key") || "";
const settings = await kept("settings", { clock: true, guided: false, places: [] });
const nothingSpent = () => ({ awake: 0, lit: 0, mic: 0, pictures: 0, texts: 0 });
let spent = nothingSpent(), charge = await kept("charge", null), countedAt = Date.now(); // for the battery; charge: when it last came off the charger
let now = { number: 0, mood: "rest", heard: "", doing: "", answer: "", note: "", ask: null, go: null }, facts = {}, worn = {};
let lost = false, page = 0, turned = false, yes = false, awayAt = 0, noteSeen = "", talk = null, lastChange = Date.now(), problem = "";
let menus = [], reader = null, mine = null, way = null, wayHidden = false, writingHidden = false, goSeen = null, said = "";
let flow = false, asking = false, spokeAt = 0, notForMe = 0; // flow: it listens again after every answer, until you press

// ---- The Pi ----

const ask = (path, options = {}) => fetch(`${base}/glasses${path}`, { ...options, headers: { Authorization: `Bearer ${key}`, "Content-Type": "application/json", ...options.headers } });
const send = (path, method, body) => ask(path, { method, body: body && JSON.stringify(body) });
async function got(path, method = "GET", body) { // what the Pi says, or an error in plain words
  let reply;
  try { reply = await send(path, method, body); } catch { throw new Error("No line to your Pi just now."); }
  if (!reply.ok) throw new Error(await reply.text());
  return reply.json();
}
const trouble = error => { problem = String(error.message ?? error).slice(0, 260); lastChange = Date.now(); draw(); };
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
      const news = await reply.json(), changed = news.number !== now.number, first = !now.number;
      const other = news.heard !== now.heard || news.mood !== now.mood || news.note !== now.note || news.ask?.id !== now.ask?.id;
      if (changed && !first && other) { lastChange = Date.now(); problem = ""; }
      if (news.heard !== now.heard || news.mood === "listening") { page = 0; turned = false; if (other && news.mood !== "rest") { menus = []; reader = music = null; } }
      if (news.ask?.id !== now.ask?.id) yes = false; // a new question begins with "No"
      if (first) { awayAt = news.mood === "done" ? news.number : 0; goSeen = news.go?.number; } // an old answer or way stays away
      else if (awayAt === now.number && !other) awayAt = news.number;
      now = news; wait = 1000;
      if (now.go && now.go.number !== goSeen) { goSeen = now.go.number; now.go.place ? guide(now.go.place, now.go.how) : endWay(); }
      if (lost || changed) { lost = false; draw(); }
    } catch {
      if (!lost && !document.hidden) { lost = true; draw(); }
      await rest(wait);
      wait = Math.min(wait * 2, 15000);
    }
  }
}

// ---- Words that fit ----

const measure = document.createElement("canvas").getContext("2d");
measure.font = "28px sans-serif"; // about as wide as the letters of the glasses, a little wider to be safe
const width = text => measure.measureText(text).width;
function lines(text, wide = 466) {
  const all = [];
  for (const part of text.split("\n")) {
    let line = "";
    for (let word of part.split(" ")) {
      while (width(word) > wide) { all.push(word.slice(0, 20)); word = word.slice(20); }
      if (line && width(`${line} ${word}`) > wide) { all.push(line); line = word; } else line = line ? `${line} ${word}` : word;
    }
    all.push(line);
  }
  return all;
}
const fit = (text, wide) => { if (width(text) <= wide) return text; while (text && width(`${text}...`) > wide) text = text.slice(0, -1); return `${text.trimEnd()}...`; };
const pages = (text, high = 8) => { const all = lines(text), found = []; for (let i = 0; i < all.length; i += high) found.push(all.slice(i, i + high).join("\n")); return found; };
// The glasses have only one kind of letter. What it cannot draw is left out.
const drawable = text => String(text ?? "").replace(/[‘’]/g, "'").replace(/[“”]/g, '"').replace(/[–—]/g, "-").replace(/…/g, "...").replace(/\p{Extended_Pictographic}|\uFE0F|\u200D/gu, "");
const dots = (at, all) => all < 2 ? "" : all < 14 ? Array.from({ length: all }, (_, i) => i === at ? "●" : "○").join(" ") : `${at + 1} of ${all}`;
const ROWS = 8;
const two = n => String(n).padStart(2, "0");
const timeNow = () => `${two(new Date().getHours())}:${two(new Date().getMinutes())}`;
const length = seconds => `${seconds >= 3600 ? `${Math.floor(seconds / 3600)}:` : ""}${two(Math.floor(seconds / 60) % 60)}:${two(Math.floor(seconds) % 60)}`;

// ---- What to show now ----

function look() { // {plan, head, body, foot, mood, sign}
  const words = (head, body, foot, mood = "still") => ({ plan: "words", head: writing ? `${head}   ● ${length(keeper.seconds)}` : head, body, foot, mood }), writing = keeper.now;
  if (!key) return words("Cauta", "Open Cauta in the Even app\nand sign in once.", "");
  if (problem) return words("Cauta", lines(drawable(problem)).slice(0, 8).join("\n"), "Press to go on");
  const question = mine ?? now.ask;
  if (question) return words(mine ? "Cauta" : "May I?", [question.text, question.detail].filter(Boolean).map(drawable).flatMap(text => lines(text)).slice(0, 8).join("\n"), yes ? "     No          ▶ Yes" : "▶ No             Yes");
  if (talk && !answerStays()) {
    if (flow && !talk.words && Date.now() - lastChange > QUIET_MS) return { plan: "words", head: " ", body: " ", foot: `○ Listening   ${timeNow()}`, mood: "gone", light: 2 };
    return words(!talk.pieces ? "One moment" : talk.done ? "One moment" : talk.place ? "Where to?" : "Listening", lines(drawable(talk.words || (talk.place ? "Say a place, a street,\nor something like \"a pharmacy\"." : ""))).slice(-8).join("\n") || " ", talk.done ? " " : talk.said ? "Press: done   Twice: cancel" : "Press to stop", talk.pieces ? "listening" : "still");
  }
  if (now.note && now.note !== noteSeen) return words("Reminder", lines(drawable(now.note)).slice(0, 8).join("\n"), "Press when seen");
  if (reader) {
    const all = pages(drawable(reader.text) || " ");
    page = Math.max(0, Math.min(page, all.length - 1));
    return words(fit(reader.title, 380), all[page], dots(page, all.length) || "Press twice to go back");
  }
  if (music) return musicLook();
  if (menus.length) {
    // The words of a page stand still; only the arrow beside them moves.
    const { title, items, at } = menus.at(-1), first = at - at % ROWS, all = Math.ceil(items.length / ROWS);
    return { plan: "words", mood: "still", head: all > 1 ? `${title}   ${dots(first / ROWS, all)}` : title, mark: `${" \n".repeat(at - first)}▶`,
      body: items.slice(first, first + ROWS).map(({ name, note }) => fit(`${drawable(name)}${note ? `   ${drawable(note)}` : ""}`, 456)).join("\n") || "Nothing here yet.", foot: "Press: open   Twice: back" };
  }
  if (now.mood !== "rest" && awayAt !== now.number) {
    if (now.mood === "listening") return words("Listening", lines(drawable(now.heard)).slice(-8).join("\n"), "", "listening");
    if (now.mood === "thinking") return words("Thinking", lines(drawable(now.doing || now.heard)).slice(0, 8).join("\n"), "Press to stop", "thinking");
    const all = pages(drawable(now.answer) || " "), done = now.mood === "done";
    page = Math.max(0, Math.min(page, all.length - 1));
    return words({ answering: "Answering", speaking: "Speaking" }[now.mood] ?? "Cauta", all[page], [dots(page, all.length), talk ? "○ Listening, press to stop" : done ? "Press to talk" : "Press to stop"].filter(Boolean).join("   "), talk ? "listening" : done ? "still" : "speaking");
  }
  if (way && !wayHidden) return wayLook();
  if (writing && !writingHidden) return writingLook();
  if (Date.now() - lastChange > QUIET_MS) return { plan: "words", head: " ", body: " ", foot: [writing ? `● ${length(keeper.seconds)}` : "", showsClock() ? timeNow() : "", way ? metresIn(way.left) : ""].filter(Boolean).join("   ") || " ", mood: "gone", light: writing || way ? 2 : 1 }; // all day: a dim clock, or nothing at all
  return home();
}

// Even a dim clock keeps the display on. With little battery left the quiet screen is empty; the first touch shows all again.
const showsClock = () => settings.clock && !(worn.battery <= LOW && !worn.charging);

// The last answer stays in view while it already listens for what you say next.
const answerStays = () => flow && talk && !talk.words && now.mood === "done" && awayAt !== now.number;

function home() {
  const today = new Date(), next = facts.reminder, due = next && new Date(next.due), soon = due && due.toDateString() === today.toDateString();
  const unsent = keeper.waiting.length;
  const news = [ // the one thing worth a line, the most pressing first
    keeper.now && `● Writing down   ${length(keeper.seconds)}`,
    way && `To ${way.route.name}: ${metresIn(way.left)}, ${Math.ceil(way.seconds / 60)} min`,
    lost && "No line to your Pi. I keep trying.",
    unsent && `${unsent === 1 ? "One talk is" : `${unsent} talks are`} safe on your phone, not sent yet`,
    next && `${soon ? "" : `${due.toLocaleDateString("en-GB", { weekday: "short" })} `}${two(due.getHours())}:${two(due.getMinutes())}   ${next.text}`,
    facts.job && (facts.job.state === "asks" ? `My computer asks: ${facts.job.doing}` : `Working: ${facts.job.title}`),
    !settings.guided && "Press: talk   Turn: menu", facts.idea?.text,
  ].find(Boolean);
  return {
    plan: "home", mood: "calm", sign: { kind: "clock", words: timeNow() }, cards: cards(today),
    head: fit(`${today.toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long" })}${facts.weather ? `   ${facts.weather.now}°` : ""}`, 424),
    body: lines(thought(), 540).slice(0, 2).join("\n"), foot: news ? fit(drawable(news), 556) : "",
  };
}

const elsewhere = (when, timeZone, wish) => when.toLocaleString("en-GB", { timeZone, ...wish });
function cards(when) {
  const { phone } = facts;
  return [
    { name: "Delhi", words: elsewhere(when, "Asia/Kolkata", { hour: "2-digit", minute: "2-digit" }) },
    { name: "iPhone", words: phone ? `${phone.old ? "~" : ""}${phone.percent}%` : "- -", full: phone ? phone.percent / 100 : 0 },
    { name: "Glasses", words: worn.battery ? `${worn.battery}%` : "- -", full: (worn.battery ?? 0) / 100 },
  ];
}

function wayLook() {
  const { next, arrived } = way, soon = next.metres < 40;
  const arrive = new Date(Date.now() + way.seconds * 1000);
  const turns = { "slight-right": "Slightly right", right: "Right", "sharp-right": "Sharp right", back: "Turn round", "sharp-left": "Sharp left", left: "Left", "slight-left": "Slightly left", round: "Roundabout", there: "You are nearly there", ahead: "Straight on" };
  return {
    plan: "way", mood: arrived ? "there" : "arrow", turn: Math.round((soon ? { right: 90, left: -90, "slight-right": 45, "slight-left": -45, "sharp-right": 135, "sharp-left": -135, back: 180 }[next.sign] ?? way.arrow : way.arrow) / 10) * 10,
    sign: { kind: "map" },
    head: fit(arrived ? "You are there" : way.lost > 1 ? "Looking for a new way" : `${turns[next.sign]} in ${metresIn(next.metres)}`, 420),
    body: (arrived ? [drawable(way.route.name), drawable(way.route.where)] : lines(drawable(next.street || next.text), 420)).slice(0, 2).map(line => fit(line, 420)).join("\n") || " ",
    foot: arrived ? "Press twice" : `${metresIn(way.left)}   ${Math.ceil(way.seconds / 60)} min\n${two(arrive.getHours())}:${two(arrive.getMinutes())}\n${fit(drawable(way.route.name), 262)}`,
  };
}

function writingLook() {
  const { now: running } = keeper, away = Date.now() - running.heardAt > 4000;
  let who = "";
  const told = running.lines.map(line => { const name = line.who === who ? "" : `${line.who}: `; who = line.who; return `${name}${line.english || line.said}`; });
  if (running.partial) told.push(`${running.partial} ...`);
  const body = lines(drawable(told.join("\n") || "I write down what is said, in English.\nTell the others that you record.")).slice(-8).join("\n");
  return { plan: "words", head: away ? `Paused   ${length(keeper.seconds)}` : `● ${length(keeper.seconds)}   ${running.marks.length ? `★ ${running.marks.length}` : ""}`, body,
    foot: away ? "Open the Even app on your phone" : !running.online ? "No network: safe on your phone" : running.warning ? "The words come later" : "Press: mark   Twice: stop", mood: "listening" };
}

// ---- Drawing: one change at a time, because the glasses take about ten a second ----

let turnToDraw = Promise.resolve();
const once = act => (turnToDraw = turnToDraw.then(act, act));
const make = (name, fields) => sdk[name] ? new sdk[name](fields) : fields;
const box = (containerID, containerName, xPosition, yPosition, wide, height, content) => make("TextContainerProperty", { xPosition, yPosition, width: wide, height, ...CARDS.includes(containerID) ? { borderWidth: 1, borderColor: 7, borderRadius: 10, paddingLength: 7 } : { borderWidth: 0, borderColor: 0, borderRadius: 0, paddingLength: 0 }, containerID, containerName, isEventCapture: containerID === HANDS ? 1 : 0, textColor: containerID === FOOT ? 3 : 4, content });
const frame = (containerID, containerName, xPosition, yPosition, wide, height) => make("ImageContainerProperty", { xPosition, yPosition, width: wide, height, containerID, containerName });
// A box that takes the turns of the ring also scrolls its own words on the real glasses. So an empty one behind everything
// takes them, and what you read stands still.
const EMPTY = [0, 0, 576, 288];
const CARDS = [8, 9, 10];
const PLANS = { // talking, menus and answers share one page: building another page flickers and takes the glasses a moment
  words: { ring: draws.canvas(64, 64), text: { [HEAD]: [104, 0, 472, 32], [MARK]: [74, 34, 30, 220], [BODY]: [104, 34, 472, 220], [FOOT]: [104, 256, 472, 32] }, pictures: { [RING]: [4, 4] } },
  home: { ring: draws.canvas(104, 104), sign: draws.canvas(280, 88), text: { [HEAD]: [126, 98, 450, 32], ...Object.fromEntries(CARDS.map((id, i) => [id, [4 + i * 192, 138, 184, 42]])), [BODY]: [10, 192, 566, 58], [FOOT]: [10, 256, 566, 32] }, pictures: { [RING]: [6, 6], [SIGN]: [126, 4] } },
  way: { ring: draws.canvas(136, 136), sign: draws.canvas(288, 144), text: { [HEAD]: [146, 6, 430, 32], [BODY]: [146, 44, 430, 60], [FOOT]: [10, 176, 270, 86] }, pictures: { [RING]: [4, 4], [SIGN]: [288, 140] } },
};
const NAMES = { [HEAD]: "head", [BODY]: "body", [FOOT]: "foot", [RING]: "ring", [SIGN]: "sign", [MARK]: "mark", [HANDS]: "hands", 8: "delhi", 9: "iphone", 10: "glasses" };
for (const { text } of Object.values(PLANS)) text[HANDS] = EMPTY;
const worked = answer => { if (answer === false) throw new Error("The glasses did not take it."); }; // Even's kit says "false" and never throws
let wake = () => { }; // the ring sleeps while nothing moves
let plan = "", made = false, shown = {}, lit = 3, painted = {}, view = {}, drawing = false, again = false;

async function layOut(next, texts) {
  const { text, pictures, ring, sign } = PLANS[next];
  const wish = {
    containerTotalNum: Object.keys(text).length + Object.keys(pictures).length,
    textObject: Object.keys(text).sort((a, b) => (b == HANDS) - (a == HANDS)).map(id => box(+id, NAMES[id], ...text[id], texts[id].slice(0, 900))),
    imageObject: Object.entries(pictures).map(([id, place]) => { const { wide, high } = +id === RING ? ring : sign; return frame(+id, NAMES[id], ...place, wide, high); }),
    menuObject: make("MenuContainerProperty", { menuItems: OWN_MENU.map(([itemName], i) => make("MenuItemProperty", { itemName, itemID: i + 1 })) }),
  };
  if (made || await bridge.createStartUpPageContainer(make("CreateStartUpPageContainer", wish)) !== 0) worked(await bridge.rebuildPageContainer(make("RebuildPageContainer", wish))); // or the page was loaded again
  made = true; plan = next; shown = { ...texts }; painted = {}; lit = 3; // how bright the last line is, from 0 to 4
}
async function draw() {
  if (drawing) { again = true; return; }
  drawing = true;
  do {
    again = false;
    const before = view.mood;
    view = look();
    if (view.mood !== before) wake();
    const texts = { [HEAD]: view.head || " ", [BODY]: view.body || " ", [FOOT]: view.foot || " ", [MARK]: view.mark || " ", [HANDS]: " " };
    CARDS.forEach((id, i) => { const card = view.cards?.[i]; texts[id] = card ? `${card.name}   ${card.words}` : " "; });
    if (view.plan !== plan && !await once(() => layOut(view.plan, texts)).then(() => true, () => false)) break; // tried again within a second
    for (const id of [MARK, BODY, HEAD, FOOT, ...CARDS].filter(id => PLANS[plan].text[id])) {
      const content = texts[id], light = id === FOOT ? view.light ?? 3 : undefined;
      if (shown[id] === content && (light ?? lit) === lit) continue;
      if (plan === "words") wordsAt = performance.now();
      shown[id] = content; spent.texts++;
      if (light !== undefined) lit = light;
      await once(async () => worked(await bridge.textContainerUpgrade(make("TextContainerUpgrade", { containerID: id, containerName: NAMES[id], contentOffset: 0, contentLength: content.length, content, ...light === undefined ? {} : { textColor: light } })))).catch(() => delete shown[id]);
    }
  } while (again);
  drawing = false;
  if (!document.hidden) onPhone();
}
let cost = 100; // how long the glasses take for one picture just now, in milliseconds
const paint = (id, art, page) => once(async () => {
  if (plan !== page) return; // the page changed while this picture waited for its turn
  const began = performance.now();
  spent.pictures++;
  const answer = await bridge.updateImageRawData(make("ImageRawDataUpdate", { containerID: id, containerName: NAMES[id], imageData: await draws.png(art) }));
  worked(sdk.ImageRawDataUpdateResult?.isSuccess(answer) ?? true);
  cost = cost * .7 + Math.min(2000, performance.now() - began) * .3;
});
// The ring is one whole picture after another over Bluetooth, and words use the same line. So it moves by the clock while
// pictures are quick, but never by more than a small step, because big steps look like stumbling; it leaves the line free
// at least as long as it uses it; and just after a press or new words it waits.
let time = 0, drawnAt = 0, failed = 0, touchedAt = 0, wordsAt = 0;
const PACE = { calm: .9, listening: 1.8, thinking: 2.2, speaking: 1.8 }, STEP = { calm: .13, listening: .24, thinking: .28, speaking: .24 };
async function paintAlong() {
  for (; ;) {
    const mine = plan, { mood, sign, turn } = view, { ring, sign: art } = PLANS[mine] ?? {};
    const moves = mood in PACE && !(keeper.now && !talk), signIs = sign && (sign.kind === "clock" ? sign.words : way && `${Math.round(way.metres / 4)} ${Math.round(way.facing / 10)}`);
    const ringIs = mood === "arrow" ? `arrow ${turn}` : mood, at = performance.now(), busy = at - touchedAt < 300 || at - wordsAt < 150;
    try {
      if (art && sign && view.plan === mine && painted.sign !== signIs) { // the clock first, then the ring
        if (sign.kind === "clock") draws.clock(art, sign.words); else draws.map(art, way.ahead(art.wide, art.high));
        await paint(SIGN, art, mine);
        if (plan === mine) painted.sign = signIs;
      }
      if (ring && view.plan === mine && plan === mine && (painted.ring !== ringIs || moves && !busy)) {
        if (moves) time += Math.min(STEP[mood], (at - drawnAt) / 1000 * PACE[mood]);
        drawnAt = at;
        if (["arrow", "there"].includes(mood)) draws.arrow(ring, turn, mood === "there"); else draws.ring(ring, time, mood);
        await paint(RING, ring, mine);
        if (plan === mine) painted.ring = ringIs;
      }
      failed = 0;
    } catch { await rest(Math.min(1000 * 2 ** failed++, 15000)); } // the glasses are away or in their case
    await (moves ? rest(Math.max(60, Math.min(600, cost))) : Promise.race([rest(mood === "gone" && view.mood === "gone" ? 5000 : 200), new Promise(done => wake = done)]));
  }
}

// ---- Talking ----

// The microphone of the glasses stays on while you talk with Cauta, also between two sentences, because switching it is what
// goes wrong. Sound leaves the phone only while it listens. iOS can stop it at any time without a word (a locked phone,
// another app), so what counts is whether sound arrives; if not, it is switched off and on again.
let microphone = false, soundAt = 0, retries = 0, switching = Promise.resolve(true);
const turnMicrophone = on => Promise.race([Promise.resolve().then(() => on ? bridge.audioControl(true, sdk.AudioInputSource?.Glasses ?? "glasses") : bridge.audioControl(false)).catch(() => false), rest(3000).then(() => false)]);
function needMicrophone(again = false) { // one change after the other, so that a late "off" never beats an "on"
  return switching = switching.then(async () => {
    const wanted = !!(talk || flow || keeper.now);
    if (again && wanted) { await turnMicrophone(false); microphone = false; }
    if (wanted === microphone) return true;
    const fine = await turnMicrophone(wanted) !== false;
    microphone = wanted && fine;
    if (wanted) soundAt = Date.now();
    return fine || !wanted;
  });
}
function watchMicrophone() {
  needMicrophone();
  if (!talk && !keeper.now || Date.now() - soundAt < 2500) return;
  if (talk && ++retries > 3) { const { place } = talk; flow = false; endTalk("no sound"); retries = 0; return trouble(`No sound comes from your glasses.\nOpen the Even app on your iPhone's screen, then press ${place ? "" : "your ring "}again.`); }
  soundAt = Date.now();
  needMicrophone(true);
}
async function listen(place = "", pressed = false) {
  if (lost && !place) return trouble("No line to your Pi just now. Writing a talk down and the way go on without it.");
  const line = new WebSocket(`${base.replace(/^http/, "ws")}/glasses/listen?page=${PAGE}&phone=1`, ["cauta", key]);
  line.binaryType = "arraybuffer";
  const own = talk = { line, words: "", place, pressed, began: Date.now(), pieces: 0, peak: 0 };
  menus = []; reader = null; now.mood === "done" || (page = 0);
  const since = Date.now() - spokeAt;
  let silence = setTimeout(() => { if (talk === own) { flow = false; endTalk("nobody spoke"); } }, flow && !place ? NOBODY_MS : NO_WORDS_MS);
  const late = setTimeout(() => { if (talk === own && !own.opened) line.close(); }, 6000);
  line.onopen = () => { own.opened = Date.now() - own.began; line.send("mine"); if (pressed) line.send("pressed"); };
  line.onmessage = ({ data }) => {
    const { partial, final, error, other, nothing } = JSON.parse(data);
    if (talk !== own) return;
    if (error) { endTalk("ears away"); return trouble(error); }
    if (own.done && (other || nothing)) return unheard(own, other);
    if (other) { own.others = (own.others ?? 0) + 1; talk.words = flow ? "" : "(Someone else spoke)"; return draw(); }
    if (partial ?? final) { clearTimeout(silence); talk.words = own.said = partial ?? final; lastChange = Date.now(); draw(); }
    if (final) own.take(final);
  };
  own.take = final => {
    const words = final.trim();
    own.heard = true;
    endTalk(own.done ? "done" : "", true);
    if (BYE.test(words.toLowerCase().replace(/[.,!?]+/g, ""))) { flow = false; return goHome(); }
    if (flow && !place && !own.pressed && !own.done && !/cauta/i.test(words)) return say(words, { overheard: Math.round(since / 1000) }); // you did not press for it, so perhaps you talk to somebody else
    if (words) place ? guide(words.replace(/^(take me |guide me |go )?to /i, "").replace(/[.?!]+$/, ""), place) : say(words);
  };
  line.onclose = () => {
    clearTimeout(silence); clearTimeout(late);
    if (talk !== own) return;
    if (own.done) return unheard(own);
    endTalk(own.opened === undefined ? "no line" : "line closed");
    if (own.opened === undefined) { flow = false; trouble("I can't reach your Pi to hear you. Is Tailscale on?"); }
  };
  draw();
  if (!await needMicrophone()) await needMicrophone(true); // if that fails too, watchMicrophone goes on trying
}
// A press while you talk says "I am done". The ears wait for a silence, and in a noisy place there is none, so until 0.4.3
// people pressed and their words were thrown away. Nothing said yet: the press means "stop". Pressing twice throws it away.
function doneTalking() {
  const own = talk, spoke = own.said || own.pressed && own.pieces && Date.now() - own.began > 1500;
  if (own.done) return;
  if (!spoke || own.line.readyState !== WebSocket.OPEN) { flow = false; return endTalk("stopped"); }
  own.done = true; own.line.send("done"); draw();
  setTimeout(() => { if (talk === own) unheard(own); }, 4000);
}
function unheard(own, other = false) { // the ears made no sentence of it: the words you saw are good enough, if there are any
  if (own.said && !other) return own.take(own.said);
  flow = false; endTalk(other ? "somebody else" : "no words");
  if (own.peak > 8000) tell(other ? "That sounded like somebody else.\nPress and say it again." : "I heard you, but no words.\nPress and say it again.");
}
// How a listening went, in numbers and never in words, so that "it does not hear me" can be looked into on the Pi.
const note = async facts => !!key && !lost && send("/note", "POST", { version: VERSION, ...facts }).then(reply => reply.ok, () => false);
const BYE = /^((ok|okay|alright|thanks|thank you|cauta|and|so|well) )*(stop listening|stop|good ?bye|bye( bye)*|good ?night|see you( later| soon| tomorrow)?|that's (all|it)|that is all|go to sleep)( (cauta|thanks|thank you|now|for now))*$/;
const talkOn = () => { flow = true; spokeAt = Date.now(); listen("", true); };
function carryOn() { // listen again as soon as the answer is there and nothing else is open
  const free = !talk && !asking && !keeper.now && !music && !menus.length && !reader && !mine && !now.ask && !problem && !lost && key;
  if (flow && free && (now.mood === "done" || now.mood === "rest" || awayAt === now.number)) listen();
}
function endTalk(why = "", keepIt = false) {
  const { line } = talk ?? {};
  if (talk) note({ why, ms: Date.now() - talk.began, opened: talk.opened, first: talk.first, pieces: talk.pieces, peak: talk.peak, pressed: talk.pressed, heard: !!talk.heard, others: talk.others ?? 0, role: talk.role, hidden: document.hidden, retries, words: !!talk.said });
  talk = null;
  needMicrophone();
  line?.close();
  if (!keepIt) { lastChange = Date.now(); awayAt = now.number; }
  draw();
}

const NAVIGATE = /^(?:please |can you |cauta,? )*(?:navigate|take me|guide me|walk me|bring me|show me the way|(?:give me )?directions|(?:the )?way|route) to (?:the nearest )?(.+?)(?: (?:by|on|with) (?:a |my |the )?(bike|bicycle|car|foot))?[.?!]*$/i;
const LOCAL = [
  [/^(open )?(the )?menu$/, () => openMenu()],
  [/^(go )?home$|^close( it| this)?$|^clear$/, () => { goHome(); }],
  [/^(write|note) (this|it|the talk|the meeting|everything) down$|^(start|begin) (a |the )?(recording|writing|transcribing|translating|translation|meeting)$|^(record|translate|transcribe) (this|the|a)( talk| meeting| conversation| lecture)?$/, () => write()],
  [/^(stop|end|finish) (the )?(recording|writing|transcribing|translating|translation|meeting)$/, () => endWriting()],
  [/^(stop|end|cancel) (the )?(navigation|guiding|route|way|directions)( me)?$/, () => { endWay(); }],
  [/^(use|see|look) (with |through )?(the |my )?(phone|iphone)('s)?( camera| eyes)?$/, () => eyes("phone")],
  [/^(use|see|look) (with |through )?(the |my )?(room|webcam|pi)('s)?( camera| eyes)?$/, () => eyes("room")],
  [/^what(?:'s| is) (?:this song|playing)$/, () => onPhoneMusic("now")],
  [/^help$|^(show )?(me )?the guide$/, () => { reader = GUIDE; page = 0; }],
];
const THING = "(?:this|that|it|these|those|here|there)(?: (?:sign|menu|page|text|letter|label|screen|board|note|plant|thing|one|building|word|words|over there|in front of me|in my hand|here|for me|to me))*";
const SEES = new RegExp(`^(?:look|(?:(?:have|take) a )?look at .+|(?:can|could) you (?:see|read) ${THING}|what(?:'s| is| are) ${THING}|what(?:'s| is) in front of me|(?:so |but |and )?what (?:do |can )?(?:you|i|we) (?:can |could |am |are )?(?:see|seeing|looking at)\\b.*|what am i (?:looking at|seeing|holding)|what (?:does|do) ${THING} (?:say|mean)|what kind of .+ is (?:this|that)|read ${THING}|who(?:'s| is) (?:this|that)|translate ${THING}|translate the (?:sign|menu|page|text|letter|label)|how much (?:is|does) (?:this|that)(?: cost)?|what colou?r is (?:this|that|it))$`, "i");

async function say(text, more = {}) {
  const tidy = text.toLowerCase().replace(/^(hey |ok |okay )?cauta[, ]+/, "").replace(/[.?!]+$/, "").trim(), way = NAVIGATE.exec(text.replace(/^(hey |ok |okay )?cauta[, ]+/i, ""));
  const local = !more.see && LOCAL.find(([words]) => words.test(tidy));
  if (local) { lastChange = Date.now(); awayAt = now.number; local[1](); return draw(); }
  if (way && !more.see) return guide(way[1], { bike: "bike", bicycle: "bike", car: "car" }[way[2]?.toLowerCase()] ?? "walk");
  if (SEES.test(tidy) && !more.picture) more = { ...more, see: true };
  asking = true;
  if (more.overheard === undefined) { now = { ...now, mood: "thinking", heard: text, doing: more.see ? "Looking" : "", answer: "" }; page = 0; awayAt = -1; menus = []; reader = null; lastChange = Date.now(); draw(); }
  try {
    // With the Even app on the screen, no other app can use the camera, so it takes the picture itself at once.
    const NO_PICTURE = "There is no picture. In your iPhone's Settings, open the Even app and allow the camera.";
    if (more.see && !more.picture && facts.eyes !== "room" && document.visibilityState === "visible") {
      const picture = await photo();
      if (!picture) { asking = false; now.mood = "rest"; return trouble(NO_PICTURE); }
      more = { ...more, see: undefined, picture };
    }
    let reply = await send("/ask", "POST", { text, page: PAGE, spoken: true, ...more });
    if (reply.status === 428) { // Cauta is not open on the iPhone, so the Even app takes the picture
      const picture = await photo();
      if (!picture) { asking = false; now.mood = "rest"; return trouble("The iPhone sees only with an app open. Open the Even app or Cauta on it, then ask again."); }
      reply = await send("/ask", "POST", { text, page: PAGE, spoken: true, picture });
    }
    if (!reply.ok) throw new Error(await reply.text());
    const ignored = /"type": "ignored"/.test(await reply.text()); // the words themselves arrive with the news
    notForMe = ignored ? notForMe + 1 : 0;
    if (!ignored) spokeAt = Date.now();
    else if (notForMe >= 3) { flow = false; notForMe = 0; awayAt = now.number; } // you talk to others: rest until you press, that spares the battery too
  } catch (error) { flow = false; now.mood = "rest"; trouble(`That did not reach your Pi. ${String(error.message).slice(0, 80)}`); }
  asking = false;
}

async function photo() {
  const taken = await Promise.resolve(bridge.captureImageFromCamera?.()).catch(() => null), data = taken?.base64 ?? taken?.data;
  if (!data) return "";
  const picture = await createImageBitmap(await (await fetch(data.startsWith("data:") ? data : `data:image/jpeg;base64,${data}`)).blob());
  const share = Math.min(1, 1280 / Math.max(picture.width, picture.height)), small = document.createElement("canvas");
  small.width = picture.width * share; small.height = picture.height * share;
  small.getContext("2d").drawImage(picture, 0, 0, small.width, small.height);
  return small.toDataURL("image/jpeg", .8).split(",")[1];
}
async function eyes(which) {
  try { await got(`/eyes/${which}`, "PUT"); facts.eyes = which; tell(which === "phone" ? "I see through your phone now." : "I see through the room camera now."); } catch (error) { trouble(error); }
}
const tell = text => { problem = text; lastChange = Date.now(); draw(); };

// ---- Writing a long talk down ----

const keeper = new Keeper(() => new WebSocket(`${base.replace(/^http/, "ws")}/glasses/talk`, ["cauta", key]), () => { if (keeper.now) { if (!writingHidden) lastChange = Date.now(); draw(); } });
async function write() {
  if (keeper.now) { writingHidden = false; return draw(); }
  menus = []; reader = null; writingHidden = false; awayAt = now.number;
  keeper.begin();
  draw();
  if (!await needMicrophone()) { keeper.end(); trouble("The microphone did not start."); }
}
function endWriting() {
  if (!keeper.now) return;
  const seconds = keeper.seconds;
  keeper.end(); needMicrophone();
  tell(`Saved: ${length(seconds)}.\n${lost ? "It is safe on your phone and goes to your Mac when there is a network." : "Text and sound go to your Mac now, in the folder Cauta, Talks."}`);
}

// ---- The way ----

const HIGH = () => sdk.AppLocationAccuracy?.High ?? "high";
// The Even app says nothing both without a permission and without a fix in time, and indoors an exact fix takes long. So a
// rough place is good enough to begin with, and two ways of asking run side by side: once, and "tell me as it changes".
let lastFix = null;
const found = fix => fix && Number.isFinite(fix.latitude) ? (lastFix = { ...fix, at: Date.now() }) : null;
async function whereAmI() {
  if (lastFix && Date.now() - lastFix.at < 60000) return lastFix;
  const { Medium = "medium", Low = "low" } = sdk.AppLocationAccuracy ?? {};
  let off, over = false;
  const moving = new Promise(done => { off = bridge.onAppLocationChanged?.(fix => found(fix) && done(lastFix)); });
  const once = (async () => {
    for (const [accuracy, timeoutMs] of [[Medium, 6000], [HIGH(), 10000], [Low, 6000]]) {
      if (over) return null;
      const fix = await Promise.race([Promise.resolve(bridge.getAppLocation?.(make("AppLocationOptions", { accuracy, timeoutMs }))).catch(() => null), rest(timeoutMs + 1000)]);
      if (found(fix)) return lastFix;
    }
    return null;
  })();
  Promise.resolve(bridge.startAppLocationUpdates?.(make("AppLocationUpdateOptions", { accuracy: Medium, intervalMs: 1000, distanceFilter: 0 }))).catch(() => { });
  const here = await Promise.race([moving, once.then(fix => fix ?? moving), rest(20000)]); // "nothing" can come at once, and the first fix a little later
  over = true; off?.(); Promise.resolve(bridge.stopAppLocationUpdates?.()).catch(() => { });
  return here ?? (lastFix && Date.now() - lastFix.at < 15 * 60000 ? lastFix : null); // a little old is better than nothing
}
const NOWHERE = `Your iPhone has not told me where you are.
Open the Even app on its screen and try again, best outside.
Still nothing? iPhone Settings, Apps, Even, Location: "While Using" and "Precise".`;
let looking = false, stopMoving = () => { };
async function guide(place, how = "walk", to = null) {
  if (looking) return;
  looking = true;
  if (!to) { now = { ...now, mood: "thinking", heard: place, doing: `Looking for the way to ${place}`, answer: "" }; awayAt = -1; menus = []; draw(); }
  try {
    const here = way?.me && to ? { latitude: way.me[0], longitude: way.me[1] } : await whereAmI();
    if (!here) throw new Error(NOWHERE);
    const route = await got("/way", "POST", { place, how, near: [here.latitude, here.longitude], to });
    const fresh = new Way({ ...route, name: to ? way?.route.name ?? place : route.name, where: to ? way?.route.where ?? "" : route.where });
    fresh.move(here); fresh.heading = way?.heading ?? null;
    way = fresh; wayHidden = false; awayAt = now.number;
    if (!to) { settings.places = [{ name: route.name, how }, ...settings.places.filter(({ name }) => name !== route.name)].slice(0, 6); keep("settings", settings); await startMoving(); }
  } catch (error) { if (!to) trouble(error); else if (way) way.lost = 0; } // without a network the old way stays
  if (!to && now.mood === "thinking") now.mood = "rest";
  looking = false; lastChange = Date.now(); draw();
}
async function startMoving() {
  stopMoving();
  const off = bridge.onAppLocationChanged?.(fix => {
    found(fix);
    if (!way || !fix) return;
    const lostNow = way.move(fix);
    if (lostNow && !lost) { way.lost = 2; const { name, how, line } = way.route; guide(name, how, line.at(-1)); }
    draw();
  });
  stopMoving = () => { off?.(); bridge.stopAppLocationUpdates?.(); stopMoving = () => { }; };
  await bridge.startAppLocationUpdates?.(make("AppLocationUpdateOptions", { accuracy: HIGH(), intervalMs: 1000, distanceFilter: 2 }));
}
function endWay() { stopMoving(); way = null; lastChange = Date.now(); draw(); }

// ---- The menu ----

const open = (title, items) => { menus.push({ title, items, at: 0 }); lastChange = Date.now(); draw(); };
const goHome = () => { menus = []; reader = music = null; problem = ""; awayAt = now.number; lastChange = Date.now(); wayHidden = writingHidden = true; draw(); };
const read = (title, text) => { reader = { title, text }; page = 0; draw(); };
const day = when => new Date(when).toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short" });
async function openMenu() {
  menus = []; reader = music = null; glance();
  open("Menu", [
    { name: "Talk", note: "until you press", act: talkOn },
    { name: "Look", note: facts.eyes === "room" ? "room camera" : "phone camera", act: () => say("What do you see?", { see: true }) },
    keeper.now ? { name: "The talk I write down", note: length(keeper.seconds), act: () => write() } : { name: "Write a talk down", note: "and translate", act: write },
    way ? { name: `The way to ${way.route.name}`, act: () => { menus = []; wayHidden = false; draw(); } } : { name: "Take me somewhere", act: places },
    ...way ? [{ name: "End the way", act: () => { menus = []; endWay(); } }] : [],
    { name: "Light", note: facts.lamp ? facts.lamp.on ? `${facts.lamp.brightness} %` : "off" : "", act: lightMenu },
    { name: "Music", note: "on your iPhone", act: openMusic },
    { name: "Music on the Mac", act: musicMenu },
    { name: "Reminders", act: async () => { const all = await got("/reminders"); open("Reminders", all.map(({ due, text }) => ({ name: `${day(due)} ${due.slice(11, 16)}   ${text}`, act: () => read(`${day(due)} ${due.slice(11, 16)}`, text) }))); } },
    { name: "My computer", note: facts.job ? "working" : "", act: jobMenu },
    { name: "Chats", act: chatMenu },
    { name: "My talks", act: talkMenu },
    { name: "My day", act: () => say("In three short sentences: what is on for me today, from my calendar, reminders and what we talked about?") },
    { name: "Settings", act: settingsMenu },
    { name: "Guide", act: () => read(GUIDE.title, GUIDE.text) },
  ]);
}
const places = () => open("Take me somewhere", [
  ...[["Walk", "walk"], ["Bike", "bike"], ["Car", "car"]].map(([name, how]) => ({ name, note: "say where", act: () => listen(how, true) })),
  ...settings.places.map(({ name, how }) => ({ name, note: how, act: () => guide(name, how) })),
]);
async function lamp(change) {
  try { facts.lamp = await got("/light", "PUT", change); const menu = menus.find(menu => menu.title === "Light"); if (menu) menu.items = lights(); draw(); } catch (error) { trouble(error); }
}
const lightMenu = () => open("Light", lights());
function lights() {
  const { on, brightness, scene, lamps = [] } = facts.lamp ?? {}, name = word => word[0].toUpperCase() + word.slice(1), to = by => ({ brightness: Math.max(1, Math.min(100, (brightness ?? 50) + by)) });
  return [
    { name: on ? "Off" : "On", note: on ? [scene && name(scene), `${brightness} %`].filter(Boolean).join(", ") : "", act: () => lamp({ on: !on }) },
    ...lamps.length ? [{ name: "Scenes", note: "fire, sunset, party", act: sceneMenu }] : [], { name: "Brighter", act: () => lamp(to(25)) }, { name: "Darker", act: () => lamp(to(-25)) },
    ...["warm white", "white", "green", "blue", "orange", "pink"].map(colour => ({ name: name(colour), act: () => lamp({ colour }) })),
    ...lamps.length > 1 ? lamps.map(one => ({ name: name(one.name), note: !one.there ? "no answer" : one.on ? "on, press for off" : "off, press for on", act: () => lamp({ on: !one.on, lamp: one.name }) })) : [],
  ];
}
async function sceneMenu() {
  const all = await got("/light/scenes");
  open("Scenes", all.map(({ name, group }) => ({ name: name[0].toUpperCase() + name.slice(1), note: group, act: () => lamp({ scene: name }) })));
}
const musicMenu = () => open("Music on the Mac", [["Pause", "pause"], ["Play", "play"], ["Next", "next"], ["Previous", "previous"], ["Mute", "mute"], ["Sound on", "unmute"]].map(([name, action]) => ({ name, act: () => got(`/music/${action}`, "POST").catch(trouble) })));
// Whatever plays on the iPhone, in Safari or any other app: one screen that shows it. Press: pause. Turn: next or back.
// The Pi presses the iPhone's media keys over Bluetooth, so the iPhone must be near the Pi.
let music = null, skippedAt = 0, musicOpened = 0;
async function openMusic() {
  const mine = ++musicOpened;
  music = { asking: true }; draw();
  while (music && mine === musicOpened) {
    if (!document.hidden && !music.busy) {
      const news = await got("/phone-music").catch(error => ({ problem: String(error.message) }));
      if (music && !music.busy) { music = news; draw(); }
    }
    await rest(music?.open ? 1000 : 2500);
  }
}
async function musicKey(order) {
  if (music.busy) return;
  if (order === "toggle") music.playing = !music.playing; // shown at once; the iPhone's own word follows
  music.busy = true; draw();
  const news = await got(`/phone-music/${order}`, "POST").catch(error => ({ problem: String(error.message) }));
  if (music) { music = news; draw(); }
}
function musicLook() {
  const page = (head, body, foot, mood = "still") => ({ plan: "words", mood, head, body: lines(drawable(body)).slice(0, 8).join("\n"), foot });
  if (music.asking) return page("Music", " ", "One moment");
  if (music.problem) return page("Music", music.problem, "Twice: back");
  if (music.connected) {
    const { title, artist, app, playing } = music;
    return page(title ? playing ? "Playing" : "Paused" : "Music", title ? [title, artist, app && `in ${app}`].filter(Boolean).join("\n\n") : "Nothing plays on your iPhone now.\nStart something there, in any app.", title ? `Press: ${playing ? "pause" : "play"}   Turn: next, back` : "Press: play", playing ? "calm" : "still");
  }
  if (music.open) return page("Connect your iPhone", "On your iPhone, near your Pi:\n1. Open Settings, Bluetooth.\n2. Tap Cauta under Other devices.\n3. Tap Pair.\nYou can say no to notifications.", "Waiting for your iPhone ...", "calm");
  if (music.paired) return page("Music", "Your iPhone is too far from your Pi, or its Bluetooth is off.\nI show what plays as soon as it is back.", "Twice: back");
  return page("Music", "Connect your iPhone once, near your Pi. Then I show here what plays, and your ring controls it.", "Press: connect");
}
async function jobMenu() { // what Cauta's own computer does, and what came out
  const told = { done: "done", working: "working", waiting: "waits", asks: "asks you", failed: "did not work", stopped: "stopped" }, jobs = await got("/jobs");
  open("My computer", jobs.slice(0, 20).map(job => ({ name: job.title, note: told[job.state] ?? job.state, act: () => read(job.title, job.result ? brief(job.result) : job.doing || "Nothing to read yet.") })));
}
const brief = text => text.replace(/```[\s\S]*?(?:```|$)/g, "").replace(/\*\*|^#+ /gm, "").replace(/^\|?[ :|-]+\|?$/gm, "").replace(/^\s*-{3,}\s*$/gm, "").replace(/\n{3,}/g, "\n\n").trim();
async function chatMenu() {
  const { open: current, list } = await got("/chats");
  const go = path => async () => { await got(path, "POST"); menus = []; now = { ...now, mood: "rest" }; talkOn(); };
  open("Chats", [{ name: "New chat", act: go("/chats") }, ...list.slice(0, 20).map(({ id, title }) => ({ name: title || "Without a name", note: id === current ? "open" : "", act: go(`/chats/${id}`) }))]);
}
async function talkMenu() {
  const names = await got("/talks").catch(() => []);
  const called = name => `${day(name.slice(0, 10))}, ${name.slice(11, 16).replace(".", ":")}`;
  open("My talks", [
    ...keeper.waiting.map(({ name, size }) => ({ name: called(name), note: "on your phone, waits", act: () => tell(`${length(size / 32000)} long. It goes to your Mac when there is a network.`) })),
    ...names.map(name => ({ name: called(name), act: () => open(called(name), [
      { name: "Read it", act: async () => read(called(name), (await got(`/talks/${encodeURIComponent(name)}`)).text) },
      { name: "Sum it up", act: () => say(`Sum up my "Talk ${name}": what was decided, and what do I have to do?`) },
    ]) })),
  ]);
}
const settingsMenu = () => open("Settings", [
  { name: "Cauta sees through", note: facts.eyes === "room" ? "room camera" : "phone", act: () => eyes(facts.eyes === "room" ? "phone" : "room") },
  { name: "While quiet", note: settings.clock ? `a clock, above ${LOW}%` : "an empty screen", act: () => { settings.clock = !settings.clock; keep("settings", settings); menus.pop(); settingsMenu(); menus.at(-1).at = 1; draw(); } },
  { name: "Battery", note: worn.battery ? [`${worn.battery}%`, lasts()?.until].filter(Boolean).join(", ") : "not known yet", act: () => tell(batteryTold()) },
  { name: "Leave Cauta", act: () => bridge.shutDownPageContainer(1) },
]);
const GUIDE = { title: "Guide", text: `Press: talk to me. I go on listening after every
answer, until you press again or say "that's all".
Press while you talk: I am done, answer me.
Turn: pages and lists. On the start page it opens the menu.
Press twice: one step back.
Hold: the menu, from anywhere. The glasses' own menu has my main things too.

Things you can say:
"What is this?" I look through your phone.
"Take me to the station."
"Write this down." A whole talk, in English.
"Light off." "Next song." "Pause the music."
"Remind me at six to call home."

Long talks and the way go on without a network. Everything is saved with its date and time on your Mac.` };

// ---- The ring on your finger, and the touch on the glasses ----

async function press() {
  touchedAt = performance.now();
  if (problem) { problem = ""; lastChange = Date.now(); return draw(); }
  if (mine) { const { act } = mine; mine = null; if (yes) act(); return draw(); }
  if (now.ask) { const { id } = now.ask; now.ask = null; draw(); await send(`/approve/${id}/${yes ? "yes" : "no"}`, "POST").catch(() => { }); return; }
  if (talk) return doneTalking();
  if (now.note && now.note !== noteSeen) { noteSeen = now.note; lastChange = Date.now(); return draw(); }
  if (reader) return key && talkOn();
  if (music) { lastChange = Date.now(); return music.connected ? musicKey("toggle") : music.paired || music.open || music.problem || music.asking ? undefined : musicKey("connect"); }
  if (menus.length) { const menu = menus.at(-1), item = menu.items[menu.at]; lastChange = Date.now(); if (item && !menu.busy) { menu.busy = true; try { await item.act(); } catch (error) { trouble(error); } menu.busy = false; } return; }
  if (!settings.guided) { settings.guided = true; keep("settings", settings); }
  if (awayAt !== now.number && ["thinking", "answering", "speaking"].includes(now.mood)) { flow = false; return send("/stop", "POST").catch(() => { }); }
  if (awayAt === now.number || now.mood === "rest") {
    if (way?.arrived && !wayHidden) return endWay();
    if (keeper.now && !writingHidden && !way) { keeper.mark(); return draw(); }
  }
  if (key && base) talkOn();
}
let turnedAt = 0;
function turn(by) {
  if (Date.now() - turnedAt < (menus.length ? 120 : 250)) return; // one turn of the ring can arrive twice
  turnedAt = lastChange = Date.now(); touchedAt = performance.now();
  if (problem) return;
  if (mine || now.ask) { yes = by > 0; return draw(); }
  if (talk && !answerStays()) return;
  if (music && !reader) { if (music.connected && Date.now() - skippedAt > 900) { skippedAt = Date.now(); musicKey(by > 0 ? "next" : "previous"); } return; }
  if (menus.length && !reader) { const menu = menus.at(-1), all = menu.items.length || 1; menu.at = (menu.at + by + all) % all; return draw(); }
  const answers = now.mood !== "rest" && awayAt !== now.number;
  if (!reader && !answers) { if (key) openMenu(); return; }
  turned = true;
  page = Math.max(0, page + by);
  draw();
}
function twice() {
  lastChange = Date.now(); touchedAt = performance.now();
  if (problem) { problem = ""; return draw(); }
  if (mine) { mine = null; return draw(); }
  if (talk) { flow = false; return endTalk("thrown away"); }
  if (now.ask) { yes = false; return press(); }
  if (reader) { reader = null; page = 0; return draw(); }
  if (music) { music = null; return draw(); }
  if (menus.length) { menus.pop(); return draw(); }
  if (now.mood !== "rest" && awayAt !== now.number) { awayAt = now.number; return draw(); }
  if (way && !wayHidden) { if (way.arrived) return endWay(); mine = { text: `End the way to ${drawable(way.route.name)}?`, act: endWay }; yes = false; return draw(); }
  if (keeper.now && !writingHidden) { mine = { text: "Stop and save this talk?", act: endWriting }; yes = true; return draw(); }
  if (keeper.now) { writingHidden = false; return draw(); }
  bridge.shutDownPageContainer(1); // asks whether to leave
}

const OWN_MENU = [ // in the glasses' own menu, which the system opens
  ["Talk to Cauta", () => { if (!talk && key && base) talkOn(); }], ["Cauta's menu", () => { if (key) openMenu(); }], ["What do I see?", () => say("What is this?")],
  ["Write a talk down", () => write()], ["Start page", () => goHome()],
];
let last = { kind: -1, at: 0 };
bridge.onEvenHubEvent(event => {
  const sound = event.audioEvent?.audioPcm;
  if (sound) {
    const bytes = sound instanceof Uint8Array ? sound : new Uint8Array(sound);
    keeper.hear(bytes);
    soundAt = Date.now(); retries = 0;
    if (talk) {
      if (!talk.pieces++) { talk.first = soundAt - talk.began; draw(); }
      const wave = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
      for (let at = 0; at + 1 < bytes.byteLength; at += 64) talk.peak = Math.max(talk.peak, Math.abs(wave.getInt16(at, true)));
    }
    const role = event.audioEvent.speakerRole ?? "unknown"; // who speaks: the wearer, or somebody else
    if (talk?.line.readyState === WebSocket.OPEN && talk.role !== role) talk.line.send(`role ${talk.role = role}`);
    if (talk?.line.readyState === WebSocket.OPEN) { talk.early?.forEach(piece => talk.line.send(piece)); talk.early = null; talk.line.send(bytes); } else if (talk) (talk.early ??= []).push(bytes); // the first words, while the line opens
    return;
  }
  if (event.menuItemClickEvent) { problem = ""; OWN_MENU[event.menuItemClickEvent.itemID - 1]?.[1](); return; }
  const from = event.sysEvent ?? event.textEvent ?? event.listEvent;
  if (!from) return;
  const kind = sdk.OsEventTypeList?.fromJson?.(from.eventType) ?? from.eventType ?? 0; // a press can arrive without its number
  if (kind === last.kind && Date.now() - last.at < 120) return; // the glasses can report one press twice
  last = { kind, at: Date.now() };
  if (kind === 0) press();
  else if (kind === 1) turn(-1);
  else if (kind === 2) turn(1);
  else if (kind === 3) twice();
  else if (kind === 9) { if (!talk && key) { problem = ""; openMenu(); } }
  else if (kind === 4) { lastChange = Date.now(); waiting.abort(); lost = false; shown = {}; painted = {}; failed = 0; glance(); draw(); needMicrophone(true); } // back in front: ask at once
  else if ([5, 6, 7].includes(kind)) { note({ why: { 5: "behind", 6: "glasses lost", 7: "closed" }[kind], battery: worn.battery }); flow = false; if (talk) endTalk(); if (kind !== 5) { keeper.end(); needMicrophone(); } } // it never listens unseen; a talk that you started goes on
});

// ---- The battery of the glasses ----

// Every new percent goes to the Pi as one line of numbers, with what Cauta did since the last one: seconds awake, seconds
// with something in view, seconds of microphone, pictures and texts sent. So it can be seen what costs battery.
const power = async state => {
  const { batteryLevel: battery, isCharging: charging = false, isInCase: inCase = false } = state ?? {};
  if (!(battery > 0) || battery === worn.battery && charging === worn.charging) return;
  worn = { battery, charging };
  if (!charge || charging || inCase || battery > charge.last + 2) charge = { at: Date.now(), from: battery };
  charge.last = battery; keep("charge", charge);
  draw();
  const told = spent;
  if (await note({ why: "battery", battery, charging, inCase, ...Object.fromEntries(Object.entries(told).map(([name, much]) => [name, Math.round(much)])), clock: showsClock() })) spent = nothingSpent();
};
function count() {
  const seconds = Math.min(5, (Date.now() - countedAt) / 1000); // more than that: the phone had put the page to sleep
  countedAt = Date.now(); spent.awake += seconds;
  if (view.mood !== "gone") spent.lit += seconds;
  if (microphone) spent.mic += seconds;
}
function lasts() { // how fast it went since the charger, and until when that would last; nothing before it can be told
  const hours = (Date.now() - charge?.at) / 3600000, used = charge?.from - worn.battery;
  if (!(hours > .5 && used >= 4)) return null;
  const left = worn.battery / used * hours, end = new Date(Date.now() + left * 3600000);
  return { rate: used / hours, until: left > 20 ? "more than a day" : `until about ${two(end.getHours())}:${two(Math.floor(end.getMinutes() / 15) * 15)}` };
}
function batteryTold() {
  if (!worn.battery) return "Your glasses have not told me their battery yet.";
  const pace = lasts(), since = charge && new Date(charge.at);
  return `Your glasses: ${worn.battery}%${worn.charging ? ", charging" : ""}.\n${pace ? `${charge.from}% at ${two(since.getHours())}:${two(since.getMinutes())}, so ${pace.rate.toFixed(1)}% an hour.\nAt this pace: ${pace.until}.` : "How long that lasts I can say after half an hour of wearing them."}`;
}
bridge.onDeviceStatusChanged?.(power);
const askPower = () => Promise.resolve(bridge.getDeviceInfo?.()).then(info => power(info?.status), () => { });

// ---- By itself ----

async function readAlong() { // the pages turn at the pace of the voice, until you turn one yourself
  for (; ;) {
    await rest(1000);
    if (turned || reader || menus.length || !["answering", "speaking"].includes(now.mood)) continue;
    const all = pages(drawable(now.answer)), at = page, number = now.heard;
    if (at >= all.length - 1) continue;
    await rest(all[at].length / 15 * 1000);
    if (!turned && page === at && now.heard === number) { page++; draw(); }
  }
}
setInterval(() => {
  if (!talk && !menus.length && now.mood === "done" && awayAt !== now.number && Date.now() - lastChange > 60000) { awayAt = now.number; } // read long ago
  if (problem && key && Date.now() - lastChange > 60000 || reader && Date.now() - lastChange > 300000) { problem = ""; reader = null; } // nothing forgotten stays lit
  if ((menus.length || music) && !reader && Date.now() - lastChange > 60000) { menus = []; music = null; }
  if (view.plan === "home" && Date.now() - glancedAt > 60000) glance();
  count();
  carryOn();
  watchMicrophone();
  draw();
}, 1000);
let glancedAt = 0;
const glance = () => key && (glancedAt = Date.now()) && got("/glance").then(found => { facts = found; draw(); }, () => { });
setInterval(() => { keep("alive", Date.now()); askPower(); if (view.mood !== "gone") glance(); }, 5 * 60 * 1000); // while quiet nobody sees the news; the start page asks as it opens
document.addEventListener("visibilitychange", () => { if (!document.hidden) { glance(); onPhone(); } }); // perhaps you come from the Cauta app, which has just told its battery

// ---- On the phone's screen: signing in, and what this is ----

async function signOut() { key = ""; now.number = 0; await bridge.setLocalStorage("key", ""); onPhone(); draw(); }
function onPhone() {
  byId("sign-in").hidden = !!key; byId("in").hidden = !key; byId("address").hidden = location.pathname.startsWith("/glasses/app");
  byId("write").textContent = keeper.now ? `Stop and save   ${length(keeper.seconds)}` : "Write a talk down";
  byId("eyes").textContent = facts.eyes === "room" ? "Room camera" : "This phone";
  if (key) {
    const all = cards(new Date()), told = JSON.stringify(all);
    if (byId("cards").dataset.told !== told) {
      byId("cards").dataset.told = told;
      byId("cards").replaceChildren(...all.map(({ name, words, full }) => {
        const card = document.createElement("div"), parts = [["span", name], ["b", words], ...full === undefined ? [] : [["i", ""]]];
        card.append(...parts.map(([kind, text]) => Object.assign(document.createElement(kind), { textContent: text })));
        card.style.setProperty("--full", `${(full ?? 0) * 100}%`);
        return card;
      }));
    }
    byId("thought").textContent = thought();
  }
  const waits = keeper.waiting.length, words = !key ? "Sign in once. The glasses keep a key of their own, not your password." : lost ? "I can't reach your Pi. Is Tailscale on? A talk is still written down safely." : "Connected. Press your ring to talk.";
  const all = waits ? `${words} ${waits === 1 ? "One talk waits" : `${waits} talks wait`} to be sent.` : words;
  if (said !== all) byId("say").textContent = said = all;
}
byId("address").value = base;
// The same ring on the phone, in Cauta's green. It rests with the page, so it costs nothing in your pocket.
const onPage = draws.canvas(304, 304), still = matchMedia("(prefers-reduced-motion: reduce)");
let turned3d = 0, drawn = 0;
(function move(at = 0) {
  requestAnimationFrame(move);
  if (at - drawn < 40) return;
  const mood = talk ? "listening" : view.mood in PACE ? view.mood : "calm";
  if (!still.matches) turned3d += Math.min(.1, (at - drawn) / 1000) * PACE[mood];
  drawn = at;
  draws.ring(onPage, turned3d, mood);
  const { pen } = onPage, green = pen.createLinearGradient(0, 0, 304, 304);
  green.addColorStop(0, "#2fd6b0"); green.addColorStop(1, "#4cf08a");
  pen.globalCompositeOperation = "multiply"; pen.fillStyle = green; pen.fillRect(0, 0, 304, 304); pen.globalCompositeOperation = "source-over";
  byId("ring").getContext("2d").drawImage(onPage.art, 0, 0);
})();
byId("out").onclick = signOut;
byId("write").onclick = () => keeper.now ? endWriting() : write();
byId("look").onclick = () => eyes(facts.eyes === "room" ? "phone" : "room");
byId("guide").textContent = GUIDE.text;
byId("sign-in").onsubmit = async event => {
  event.preventDefault();
  base = (byId("address").value.trim() || base).replace(/\/+$/, "");
  try {
    const reply = await fetch(`${base}/glasses/key`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ password: byId("password").value }) });
    if (!reply.ok) { byId("say").textContent = said = await reply.text(); return; }
    key = (await reply.json()).key;
  } catch { byId("say").textContent = said = "I can't reach your Pi there. Is Tailscale on?"; return; }
  byId("password").value = "";
  await bridge.setLocalStorage("pi", base); await bridge.setLocalStorage("key", key);
  lastChange = Date.now(); glance(); draw();
};

// How long it was away, so that "it closed by itself" can be looked into on the Pi.
const alive = await kept("alive", 0);
note({ why: "started", away: alive ? Math.round((Date.now() - alive) / 60000) : null });
keep("alive", Date.now());
draw(); askPower(); keeper.start().then(draw); follow(); paintAlong(); readAlong(); glance();
if (pretend) globalThis.cauta = { keeper, look, guide, say, write, get way() { return way; }, far };
