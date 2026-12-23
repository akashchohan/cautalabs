// A long talk is safe on this phone first. Every half second of sound is written into the browser's own database, and goes
// to the Pi from there: at once, or when there is a network again. Only when the Pi has all of it, the phone lets go of it.
const RATE = 32000, PART = RATE / 2; // bytes of sound in a second, and in one part

function openStore() {
  return new Promise((done, failed) => {
    const wish = indexedDB.open("cauta-talks", 1);
    wish.onupgradeneeded = () => { wish.result.createObjectStore("talks", { keyPath: "name" }); wish.result.createObjectStore("parts"); };
    wish.onsuccess = () => done(wish.result);
    wish.onerror = () => failed(wish.error);
  });
}
const stamp = (when = new Date()) => { const two = n => String(n).padStart(2, "0"); return `${when.getFullYear()}-${two(when.getMonth() + 1)}-${two(when.getDate())} ${two(when.getHours())}.${two(when.getMinutes())}.${two(when.getSeconds())}`; };

export class Keeper {
  // line(): a new connection to the Pi. changed(): something to show is new.
  constructor(line, changed) { Object.assign(this, { line, changed, talks: new Map(), now: null, safe: true, held: new Map(), sending: false }); }

  async start() {
    try {
      this.store = await openStore();
      navigator.storage?.persist?.().catch(() => { });
      for (const talk of await this.#do("talks", "readonly", store => store.getAll())) {
        if (!talk.finished) { talk.finished = true; await this.#write(talk); } // the phone stopped the app in the middle
        this.talks.set(talk.name, talk);
      }
    } catch { this.safe = false; } // then it is kept in memory, until the app is closed
    addEventListener("online", () => this.wake?.());
    this.#send();
  }

  begin() {
    this.now = { name: stamp(), size: 0, finished: false, marks: [], sent: 0, lines: [], partial: "", heardAt: Date.now() };
    this.talks.set(this.now.name, this.now);
    this.part = new Uint8Array(PART); this.filled = 0;
    this.#write(this.now);
    this.#send();
    return this.now;
  }

  hear(sound) {
    const { now } = this;
    if (!now) return;
    now.heardAt = Date.now();
    for (let at = 0; at < sound.length;) {
      const some = sound.subarray(at, at + PART - this.filled);
      this.part.set(some, this.filled);
      this.filled += some.length; at += some.length;
      if (this.filled === PART) this.#putPart();
    }
  }

  #putPart() {
    const { now, part, filled } = this, number = Math.floor(now.size / PART);
    now.size += filled;
    const kept = part.slice(0, filled);
    this.filled = 0;
    this.held.set(`${now.name} ${number}`, kept); // until it is written
    this.#do("parts", "readwrite", store => store.put(kept, `${now.name} ${number}`)).then(() => this.held.delete(`${now.name} ${number}`), () => { this.safe = false; });
    this.#write(now);
    this.ring?.();
  }

  mark() {
    const at = this.seconds;
    this.now.marks.push(at);
    this.#write(this.now);
    this.ring?.();
    return at;
  }

  end() {
    if (!this.now) return;
    if (this.filled) this.#putPart();
    this.now.finished = true;
    this.#write(this.now);
    this.now = null;
    this.ring?.();
  }

  get seconds() { return this.now ? (this.now.size + this.filled) / RATE : 0; }
  get waiting() { return [...this.talks.values()].filter(talk => talk.finished); }

  async #part(name, number) { return this.held.get(`${name} ${number}`) ?? await this.#do("parts", "readonly", store => store.get(`${name} ${number}`)); }

  #do(table, how, act) {
    if (!this.store) return Promise.reject(new Error("no store"));
    return new Promise((done, failed) => {
      const change = this.store.transaction(table, how), wish = act(change.objectStore(table));
      change.oncomplete = () => done(wish.result);
      change.onerror = change.onabort = () => failed(change.error);
    });
  }
  #write({ name, size, finished, marks }) { return this.#do("talks", "readwrite", store => store.put({ name, size, finished, marks, sent: 0, lines: [], partial: "" })).catch(() => { }); }

  async #forget(talk) {
    this.talks.delete(talk.name);
    for (let i = 0; i <= talk.size / PART; i++) this.held.delete(`${talk.name} ${i}`);
    await this.#do("parts", "readwrite", store => store.delete(IDBKeyRange.bound(`${talk.name} `, `${talk.name} ~`))).catch(() => { });
    await this.#do("talks", "readwrite", store => store.delete(talk.name)).catch(() => { });
    this.changed();
  }

  // One after the other, the running talk first. A lost line only means: again from where the Pi is.
  async #send() {
    if (this.sending) { this.wake?.(); return this.ring?.(); }
    this.sending = true;
    for (let wait = 500; this.talks.size;) {
      const talk = this.now ?? this.talks.values().next().value;
      const went = await this.#sendOne(talk).catch(() => false);
      this.changed();
      wait = went ? 500 : Math.min(wait * 2, this.now ? 4000 : 20000);
      if (!went) await new Promise(done => { this.wake = done; setTimeout(done, wait); });
    }
    this.sending = false;
  }

  #sendOne(talk) {
    return new Promise((done, failed) => {
      const line = this.line();
      let marks = 0, asked = false, alive = false, stopped = false, whole = false;
      line.binaryType = "arraybuffer";
      const late = setTimeout(() => alive || line.close(), 10000);
      const next = () => { let go; const promise = new Promise(ready => { go = ready; }); this.ring = go; return promise; };
      const pump = async () => {
        while (!stopped) {
          const more = next();
          if (this.now && this.now !== talk) return line.close(); // the talk of now goes first
          while (marks < talk.marks.length) line.send(JSON.stringify({ mark: talk.marks[marks++] }));
          if (talk.sent < talk.size) {
            const part = await this.#part(talk.name, Math.floor(talk.sent / PART)), rest = part?.subarray(talk.sent % PART);
            if (!rest?.length) return line.close();
            line.send(rest); talk.sent += rest.length;
            while (line.bufferedAmount > RATE * 8 && !stopped) await new Promise(ready => setTimeout(ready, 50)); // a slow network
          } else if (talk.finished) {
            if (!asked) { asked = true; line.send(JSON.stringify({ stop: talk.size })); }
            await more;
          } else {
            if (this.now !== talk) return line.close();
            await more;
          }
        }
      };
      line.onopen = () => line.send(JSON.stringify({ name: talk.name }));
      line.onmessage = ({ data }) => {
        const news = JSON.parse(data), first = !alive;
        alive = true;
        if (news.whole) { whole = stopped = true; this.ring?.(); this.#forget(talk).then(() => done(true)); line.close(); return; }
        if (news.have !== undefined) { talk.sent = news.have; asked = false; talk.online = true; if (first) { talk.lines = news.lines ?? []; marks = 0; pump(); } else this.ring?.(); }
        if (news.line?.said) { talk.lines = [...talk.lines, news.line].slice(-12); talk.partial = ""; }
        if (news.partial) talk.partial = news.partial;
        talk.warning = news.warning ?? (news.line ? "" : talk.warning);
        this.changed();
      };
      line.onclose = () => { stopped = true; clearTimeout(late); talk.online = false; this.ring?.(); if (!whole) failed(new Error("the line closed")); };
    });
  }
}
