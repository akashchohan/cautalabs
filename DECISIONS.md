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

### D-010 · 2026-12-19 · Screens, and how the Mac takes commands
- **What:**
  - Pi screen (MSI 1080p): the assistant's face. Listening and thinking state, replies, graphs, reminders.
  - Second 1080p screen (HP), on the Mac: the agent's workspace. Its own browser (Playwright, with a separate profile and its own logins), its logs, and approval prompts.
  - 49" monitor: my own work.
  - On the Mac: a push-to-talk hotkey and a typed command box; actions built as macOS Shortcuts that the agent runs by name; the local model served over Tailscale only.
- **Why:** the agent's real work happens on the Mac, so that is where it needs to be visible. Playwright drives a browser without moving the system cursor, so the agent and I can work at the same time. A second kiosk screen on the Pi would add rendering load to the machine that has to keep audio real-time.
- **Revisit:** if the Mac is away from the desk often enough that the room needs a second display.

### D-011 · 2026-12-21 · Build the action layer (P1.5 agent) as a hybrid, starting from a fork
- **What:** fork an open-source Mac agent (licence checked first), make it mine module by module, and route between cloud and local models.
- **Why:** in testing, local models felt slow mainly because each agent step re-reads a long prompt (tools, screen state); cloud models read prompts far faster. Simple and private requests can still stay local.
- **Cost of the choice:** screen, camera or audio sent to a cloud model leaves the house. That is allowed only with a visible indicator and a block list of private apps.
- **Revisit:** when a local model reaches the cloud model's task success on the 30-command test.

### D-012 · 2026-12-21 · Build P1.5 agent from scratch instead of forking (replaces the starting point in D-011)
- **What:** own architecture and code, built in layers L0–L6 (agent README). Existing agents are reference only.
- **Why:** each layer teaches one concept and leaves a measured, tagged result in git, so the history itself shows the work. A fork would hide what is mine.
- **Cost:** about 100–135 hours. The voice loop of P1.1 is shared with L2, so the overlap is counted once.
- **Revisit:** if L1 is not working by 2027-01-10.

### D-013 · 2026-12-21 · The agent becomes its own public repository once L1 works
- **What:** `cauta-agent` (working name) moves out of this repo into its own Apache-2.0 repository with issues, releases and contribution guides. This repo keeps the research notes and evaluation results. Design: `programmes/p1-personal-edge-ai/agent/DESIGN.md`.
- **Why:** this is the case D-002 named for splitting: a tool other people install and contribute to needs its own issues and releases.
- **Logins:** backends use the user's own API keys or local models. The app never reuses another app's login tokens.

### D-014 · 2026-12-21 · Two kinds of backend: model backends and agent backends
- **What:** with API keys and local models, our own agent loop runs. With personal subscriptions (Claude Code, Antigravity), the vendor's agent runs and our app is a thin client: an Agent Client Protocol (ACP) client plus an MCP server that exposes our Mac tools.
- **Why:** subscription terms, as reported, allow driving the official CLI only while the vendor's agent keeps its own prompt, tools and history. Speaking ACP also makes any compatible agent pluggable.
- **To verify:** the exact terms for Claude Code and Antigravity (web search was off when this was decided).
- **Research angle:** compare our own loop with the vendor agents on the same 30 commands.
- **Update (same day):** Claude Code does not speak ACP natively; it gets its own stream-json adapter behind the same `AgentBackend` interface.
- **Verified 2026-12-21 (web):** Anthropic's Claude Code legal page allows an end user to sign in to the unmodified Claude Code binary with their own subscription, forbids apps from collecting or relaying Claude credentials, and says products using the Agent SDK should use API keys. Antigravity's 30 November 2026 terms (as quoted by a secondary source) allow third-party interfaces over ACP and MCP servers, and forbid using the harness as a raw model for another agent loop. Personal logins are for interactive use; background jobs use API keys or local models.
- **Prior art found:** Linger (SimplexAI Labs), AgentS (one interface over Claude Code, Antigravity and local models), Agent! (native Swift Mac agent). The agent itself is therefore not novel; its value here is learning, measurement and the silent-speech input.

### D-015 · 2026-12-21 · The agent is called Cauta; it never drives Claude's or Google's chat apps by clicking
- **Name:** Cauta (wake word "Hey Cauta"), shared with the research programme.
- **Rule:** computer use covers ordinary Mac apps only. File and project updates go through Claude Code and GitHub, never by automating the claude.ai site, the Claude desktop chat or the Antigravity app.
- **Why:** automating consumer chat apps breaks their terms; Claude Code is the sanctioned route and is more reliable than clicking.

### D-016 · 2026-12-21 · The Pi owns the room hardware; other machines reach it over the network
- **Camera:** the webcam plugs into the Pi. One streaming service on the Pi opens the camera once and serves it to everything else (the vision pipeline on the Pi, the Mac, a video call on the Mac through a virtual camera). Prefer the camera's own compressed output (MJPEG or H.264) passed through, because the Pi 5 has no hardware H.264 encoder.
- **Speakers:** the MR4 is fed by the Pi's USB DAC, so the Pi's echo canceller knows everything the room hears. The Mac sends sound to the Pi over the network when needed.
- **Code:** each machine has its own git clone; changes move by commit, push and pull. No shared network drive for code: two agents editing the same files over a network share, macOS/Linux file differences and per-machine Python environments make that fragile. Large data (recordings, datasets) can sync with rsync or Syncthing.
- **Claude Code:** the main session runs on the Mac and reaches the Pi over SSH via Tailscale. A session on the Pi itself is only for Pi-specific debugging, never at the same time on the same files.

### D-017 · 2026-12-21 · Start with mic and speakers on the Mac; move them to the Pi together later (changes D-016)
- **What:** for agent layers L0–L2 the mic array and the MR4 (through the USB DAC) plug into the Mac, where the agent core runs. Once the voice loop works, both move to the Pi together. The camera can stay on the Pi.
- **Why:** fewer moving parts while the core is being written. The Pi's advantage is being always on when the laptop sleeps or leaves, which only matters once there is something worth keeping on.
- **Rule:** mic and speakers always sit on the same machine, because echo cancellation needs the played signal and the recorded signal on one clock.
- **Working folder:** one copy, on the Mac, with one Claude Code session at a time. Other machines reach it by SSH into the Mac or Claude Code Remote Control. The Pi runs a deployed git clone, never code from a network share.
- **Revisit:** when L2 is tagged.

### D-018 · 2026-12-21 · Cauta's core lives on the Raspberry Pi; every other machine is a "node" (replaces D-017, changes the Mac-first design)
- **What:**
  - **Pi 5 = the core:** conversation, memory, router, approvals, usage meter, web interface. It also owns the room mic array, camera and speakers.
  - **Mac = a "hands" node:** a small helper that connects out to the Pi and runs Shortcuts, AppleScript and Playwright. A large local model on the Mac is optional.
  - **Jetsons = compute nodes:** speech-to-text and speech synthesis.
  - **Pendant, phone, screens = endpoints** of the same conversation.
- **Why:** the laptop travels, the wearable needs the same conversation whether or not the laptop is there, and a Pi-first agent is something other people can install. Claude Code officially supports Linux on ARM64 with 4 GB+ RAM, so the Pi can run it directly; D-017 was made without checking this.
- **Interface:** a web page served by the Pi, opened from any device. It replaces the SwiftUI app as the first interface; the Mac part shrinks to the helper.
- **Network:** the web interface and node connections listen on Tailscale only and require a token.
- **Working copies:** agent code is edited in the Pi's clone (Claude Code over SSH from the desktop app, or directly on the Pi). Everything else is edited on the Mac. Git moves changes between them.
- **Speakers:** the Pi's DAC and the Mac's headphone output use different MR4 inputs; the manual says inputs can be used in parallel.
- **Cost of the choice:** actions on the Mac fail when the Mac is asleep or away, and the core must say so plainly. The Pi must be backed up.
- **Revisit:** if measured load on the Pi makes audio drop out.

### D-019 · 2026-12-21 · Echo reference and recording rules
- **Echo:** the canceller can only remove sound it has a copy of. For Cauta to ignore the Mac's sound, that sound must reach the MR4 through the Pi, not through a separate cable (corrects the speaker note in D-018). A direct cable stays as the simple option until L2.
- **On a call:** the Mac helper tells the core that the Mac's microphone is in use. Cauta then answers only to the wake word in the owner's voice, and replies on screen instead of aloud.
- **Speech without the wake word** is dropped from a short in-memory buffer, never stored.
- **Recording for training:** deliberate sessions of prompted speech only, own voice, started and stopped by hand with a visible light. No all-day recording: it captures other people without consent, and unlabelled room audio does not teach a murmur model.
- **Backup:** encrypt recordings before they go to any cloud drive.
- **Revisit:** all-day capture only if on-device voice detection plus speaker verification can discard everyone else before anything is saved, and that has been measured.

### D-020 · 2026-12-22 · All code is edited on the Mac; the Pi only runs it (changes "Working copies" in D-018)
- **What:** the Mac folder is the only place files are edited, including ESP32 firmware. A deploy script copies the agent to the Pi and restarts it. Claude Code runs on the Mac and uses SSH to test on the Pi. Boards are flashed from the Mac by USB.
- **Why:** one editing place means no conflicts, and the design docs and code stay together. The core still runs on the Pi.
- **Deploy target:** a separate folder on the Pi (`~/cauta`), not a git clone. The script never copies `.venv`, secrets or recordings, and never deletes the Pi's database.
- **GitHub:** history, backup and publishing. It is not how code reaches the Pi.

### D-021 · 2026-12-22 · Speed comes from streaming, not from moving cables
- **What:** mic and speakers stay on the Pi. Speech runs on the Jetsons over the wired network.
- **Why:** 3 s of 16 kHz, 16-bit mono speech is 96 kB, under 1 ms at gigabit speed. The wait comes from detecting the end of speech, the model's first words and the first piece of audio. Splitting mic and speakers across machines would save about 1 ms and make echo cancellation much harder.
- **How:** transcribe while the user speaks; keep model sessions warm; speak the first sentence while the rest is written; run simple commands without a large model; for long tasks, acknowledge at once and work in the background.
- **Targets to measure:** simple command under 1 s; first spoken words of an answer under 2 s; acknowledgement of a long task under 1 s.

### D-022 · 2026-12-22 · Keep every conversation with Cauta, including the owner's voice (extends D-019)
- **Text:** every message, step and answer is kept in the database on the Pi, with a readable daily export.
- **Voice:** save only speech addressed to Cauta: from the wake word or talk button until the end of the request, and only when it is the owner's voice. Everything else is still dropped from memory (D-019).
- **With each clip:** time, device, what was recognised, the corrected text if it was wrong, and whether the command worked. A clip without checked text is weak training data.
- **Format and size:** FLAC, 16 kHz mono. Before compression 100 commands of 5 s are about 16 MB a day, or 6 GB a year.
- **Where:** the USB SSD on the Pi, then an encrypted copy to cloud storage every night. Copy and verify, never move; keep both.
- **Controls:** a visible "saving" indicator, a pause command, and "delete that" for the last clip. Never in git.
- **Limits:** normal-voice commands help with recognition, wake word and speaker checks. They do not replace skin-sensor recordings for murmur.
- **When:** text from L0. Voice from L2.

### D-023 · 2026-12-22 · What Cauta is for, and the gate for a public Mac beta
- **Purpose:** a private assistant that belongs to its user, not to one AI company. It keeps its own memory, works across the user's devices, can swap models, and is the test bed for silent speech. General chat and computer use are not the contribution; others already do them.
- **The `.dmg` is a second door, not a replacement:** the web page stays for phone, Pi and other systems.
- **Own use:** the Mac app connected to the author's Pi.
- **Public beta only when all of these hold:**
  1. It works on a clean Mac with no Raspberry Pi: the core runs inside the app, or the user connects a core of their own.
  2. API key or local model by default. An already installed, unmodified Claude Code is an opt-in for its own user. The app never offers a Claude login of its own.
  3. "Ask me first" is on by default.
  4. No other program can use the screen and cursor permissions of Cauta Hands.
  5. Signed with a Developer ID and notarised.
  6. Every model, voice and sound that ships may be redistributed, and its licence is listed.
  7. No personal data, names or addresses in the build. Tested by five people first.
- **Order:** silent speech first (gate 2027-01-31). Windows and Linux only after the Mac beta is stable.

### D-024 · 2026-12-24 · Cauta gets a computer of its own ("Cauta's room")
- **What:** a separate Linux desktop that only Cauta uses. The core stays on the Pi and controls it. The pendant, phone and page show it and send Yes or No.
- **Where:** first a virtual machine on the Mac, because snapshots undo any mistake. The free Jetson is the always-on option later, once its ownership is confirmed. Never a company machine.
- **Inside:** full freedom to install, delete, browse, run code and break things, without asking.
- **At the walls:** no shared folders, clipboard, passwords or accounts of the owner; internet, but no access to the home network; its own accounts; a disk and time limit; every step recorded. Files leave only through one outbox folder.
- **Still needs a yes:** paying, posting or messaging people, creating accounts, moving anything out.
- **Learning:** after a task works, Cauta saves the steps as a tested skill and uses it next time. This is a growing skill library, not training of the model.
- **Measure:** 30 tasks, three rounds from a clean snapshot: success, steps and time with and without saved skills.
- **Order:** after the first silent-speech recordings.
- **Changed on 2026-12-24 by the author:** built now, before the silent-speech recordings. Results for the author's own phone, page and chat come out without a yes. Paying, messaging, posting and making accounts are not allowed at all until it gets accounts of its own.

### D-025 · 2026-12-25 · CautaLabs builds new human abilities; Cauta is the layer between signals and people (widens D-023)
- **What:** the headline becomes "Evolution is slow. We're not waiting." with the line "CautaLabs builds new human abilities, and tests whether people can really learn them." Full wording in `VISION.md`.
- **Why:** it joins work that looked separate: sensing, silent speech, wearables and memory. The old line, "private, on-device AI that extends what a person can do", named a method and not a goal.
- **Considered:** "tools for problems people got used to". It fits Twin, but it describes a tool maker and not the research.
- **New Programme 4, new senses.** Experiment 1: feel where a sound comes from. Feeling direction is known; the open part is how it becomes natural, and whether an adapting signal teaches faster.
- **Cauta:** a working assistant today. Its next purpose is to choose and translate signals for a person.
- **Twin:** a useful side tool, not the direction. It gets testers and a fair benchmark, and few new features.
- **Unchanged:** independent research, not a company (D-001). Privacy stays a promise.
- **Focus:** one experiment at a time.
- **Revisit:** the line, not before June 2027. Programme 4 after Experiment 1, part B.

<<<<<<< Updated upstream
### D-027 · 2026-12-25 · Cauta has its own repository (carries out D-013)
- **What:** Cauta's code, the Cauta Ear and the pendant moved to [`akashchohan/Cauta`](https://github.com/akashchohan/Cauta), Apache-2.0, as an early beta. This repository keeps the research: programmes, decisions, benchmarks.
- **Why:** Cauta is a tool that supports the lab, like Twin. A tool that others may try needs its own first page, issues and releases.
- **Considered:** waiting until it passes the release list in `VISION.md` (D-026, a note of the same day). Not chosen: it is called an early beta until it passes.
- **New history:** it starts without the old one. The old history stays here.
- **Private:** working notes, recordings and what Cauta makes for its owner never go into either repository.
=======
### D-026 · 2026-12-25 · When a tool gets its own repository
- **What:** a tool gets its own repository when strangers download and install it. Until then it lives in this one.
- **So:** Twin has its own. Cauta, the wearables, the experiments and cautalabs.com stay here. The README here links to every tool.
- **Why:** a release needs its own downloads, issues and version numbers. Research parts share code and decisions, and splitting them early only makes more work.
- **Revisit:** when Cauta passes the release list in `VISION.md`.
>>>>>>> Stashed changes
