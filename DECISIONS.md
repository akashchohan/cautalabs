# Decisions

One entry per decision. Newest at the bottom. Never delete an entry; if it changes, add a new one that replaces it.

Format: **what** we decided, **why**, what else we considered, and **when to revisit**.

---

### D-001 · 2026-12-19 · CautaLabs is a research programme, not a company
- **Why:** the outputs that matter are measurements, datasets, models and papers. A company or product framing adds nothing to those and can conflict with employment contracts.
- **Means:** no pricing, waitlists or "launch" language; open licences; the site says "independent research by Akash Chohan".
- **Revisit:** never by default.

### D-002 · 2026-12-19 · One repository (monorepo) for all CautaLabs work
- **Why:** one person, code shared between projects (audio I/O, timing, evaluation), one history, one website.
- **Considered:** a GitHub organisation with one repository per project. More overhead and scattered history for a single author.
- **Revisit:** when a project needs its own issues and releases (for example a dataset release). Split it out with `git subtree split` so history is kept.

### D-003 · 2026-12-19 · Host at `akashchohan/cautalabs`; reserve the `cautalabs` organisation name
- **Why:** keeps every commit on the author's own profile and matches D-001. GitHub redirects if the repository is moved to an organisation later.
- **Considered:** `cautalabs/cautalabs` inside an organisation (earlier plan).
- **Revisit:** if outside contributors join.

### D-004 · 2026-12-19 · Website is static HTML in `site/`, deployed by GitHub Actions to Pages at cautalabs.com
- **Why:** no build step to break, free hosting, and the site lives next to the work it describes.
- **Revisit:** when there are enough lab notes to need a generator (Astro or similar).

### D-005 · 2026-12-19 · Flagship for 2027 is P1.2 murmur (broadened and renamed in D-008)
- **Why:** it produces data nobody else has (body-conducted murmur from a low-cost sensor), it needs real hardware and real measurement, and it builds on low-signal sensing experience from the ODMR work.
- **Gate:** see `programmes/p1-personal-edge-ai/silent-speech/README.md`. If the gate fails by 2027-01-31, fall back to quiet voiced speech through a throat or jaw contact sensor.
- **Revisit:** at the gate.

### D-006 · 2026-12-19 · Every microphone and speaker pair is an "audio endpoint"
- **Why:** the room (mic array + monitors) and the wearable (murmur sensor + bone conduction) feed the same speech, memory and voice pipeline. Build the pipeline once; endpoints differ only in sample rate, echo path and gain.
- **Revisit:** if an endpoint needs on-device recognition rather than streaming.

### D-007 · 2026-12-19 · Datasets and weights never go in git
- **Why:** size, and a public git history cannot be cleaned reliably if something private slips in.

### D-008 · 2026-12-19 · P1.2 becomes "silent speech": commands nobody can hear
- **What:** the goal is giving the assistant commands with nobody nearby hearing anything, in quiet or noisy rooms. Murmur is stage 1; silent mouthing and reduced articulation through surface EMG are stages 2 and 3. Folder renamed from `murmur/` to `silent-speech/`.
- **Why:** "silent speech interface" is the research field's own term, and the end goal does not stop at murmur. A closed command set comes before open dictation because it is far more reliable on a weak signal.
- **Revisit:** at the stage 1 release.

### D-009 · 2026-12-19 · Compute roles
- **What:**
  - Always-on layer (Raspberry Pi 5, both Jetsons): wake word, audio, speech-to-text, speech synthesis, a small language model for instant replies and command parsing, scheduler and reminders.
  - Large model and computer use: MacBook Pro M1 Max 64 GB, when it is awake. Actions go through structured interfaces first (Shortcuts, AppleScript, browser automation, mail and calendar APIs); clicking on screenshots is the last resort.
  - Training: a borrowed RTX 4090 when it is idle; the MacBook (MLX) for small runs; Jetsons for deployment tests.
  - No paid API by default.
- **Why:** text generation speed is limited by memory bandwidth (tokens per second ≈ bandwidth ÷ bytes read per token). The Mac has about 4 times the bandwidth and 8 times the memory of a Jetson Orin Nano, so it runs a much stronger model. Computer use has to run on the machine being controlled. The always-on layer must not depend on a laptop that sleeps or leaves the house.
- **Considered:** adding a GPU to an older office desktop (power supply and case too limited), running everything on the Jetsons (8 GB caps the model size).
- **Revisit:** if a dedicated always-on machine with 24 GB or more of GPU memory becomes available.
