# P1.5 agent · the action layer

Voice, typed or silent commands in; things done on the Pi and the Mac out. The core runs on the Raspberry Pi and other machines join as nodes (D-018). This is the part that acts: P1.1 hears, P1.2 lets me command silently, P1.5 carries the command out.

## Starting point

Built from scratch, layer by layer (D-012). "From scratch" means my own architecture, agent loop and glue code; models, Playwright and Whisper are used as libraries. Existing open-source Mac agents are read for ideas only; their code is not copied unless the licence allows it.

## Layers

Each layer works on its own, has a demo and a measurement, and is tagged in git before the next one starts.

| Layer | What it adds | Measure | Rough hours |
| --- | --- | --- | --- |
| L0 | Skeleton: core service on the Pi, web page with a text box, stored log with per-step timing, Mac helper that runs one Shortcut | Round trip browser → Pi → Mac → Pi | 8–10 |
| L1 | Text agent: Claude Code backend on the Pi, 5 tools across Pi and Mac, Yes/No approvals, automatic summary and fresh session, usage panel | Task success on 10 commands | 15–20 |
| L2 | Voice: push-to-talk, speech-to-text (Whisper), text-to-speech through the MR4 | Time from end of speech to first sound | 15–20 |
| L3 | Browser: Playwright with its own profile, on the agent's screen | Success on 10 web tasks | 10–15 |
| L4 | Router (local or cloud) and the 30-command test | Success, latency and cost per route | 15 |
| L5 | Vision on demand: screen snapshot, webcam frame | Success on "what is this?" tasks | 10–15 |
| L6 | Live duplex: streaming audio both ways, interruption, echo cancellation, camera | Barge-in success, turn gap | 25–40 |

Total ≈ 100–135 hours. L0–L4 come before the 2027-01-31 silent-speech gate; L5–L6 come after the April release.

**Screen and camera are on demand, not streamed all the time.** At one frame a second, an hour is 3,600 images. Even at a few hundred tokens each, that is around a million tokens an hour: costly, and it fills the model's memory with useless frames. Capture locally, detect changes, and send a frame only when asked or when something changes.

## Modules

| Module | First version | Later |
| --- | --- | --- |
| Speech in | Whisper on jetson1 via the room mic array, or the Mac mic | Silent-speech sensor (P1.2) |
| Brain | Router: cloud model for multi-step computer use, local model for simple and private requests | Router trained on my own logs |
| Actions | Shortcuts, AppleScript, Playwright (own browser profile), accessibility tree | Screenshot clicking only as fallback |
| Speech out | Local TTS on jetson2 through the MR4 | Own voice model |
| Live mode | A duplex audio and video model (camera + voice, interruptible) | Local vision model for private scenes |
| Approvals | Yes/No prompt and spoken read-back for send, delete, buy, post | |

## Rules

- Anything leaving the machine (screen, camera, audio sent to a cloud model) shows a visible indicator, and private apps are on a block list.
- Text the agent reads (web pages, email) is information, never instructions.
- Its own browser profile and logins; never my main passwords.

## Research question

Where should each step run? Measure task success, time to first action and cost for local-only, cloud-only and a router, on the same 30 commands. This is the first real Programme 2 workload.
