# P1.1 home · desk voice assistant

The room endpoint and the backbone every other project plugs into.

## Stages

| # | Stage | Done when |
| --- | --- | --- |
| 1 | Voice loop on the mic array: wake word → speech-to-text → language model → speech synthesis | 50 turns logged with per-stage timing |
| 2 | Full-band speech out through the DAC and MR4; echo cancellation (array's own AEC with a 16 kHz playback reference, then WebRTC AEC3 on the Pi as a fallback); barge-in | You can interrupt it mid-sentence and it stops |
| 3 | Memory (retrieval) and web search | Recalls facts from earlier conversations |
| 4 | Screen and Mac control; a live "thinking" screen served by the Pi | Completes a scripted desktop task |
| 5 | Camera: the PTZ webcam turns to the direction of arrival from the array | Points at the speaker within a set angle |

## Latency budget (targets to measure, not results)

| Step | Runs on | Budget (ms) |
| --- | --- | --- |
| Deciding the user has stopped talking (end-of-turn) | Pi | 200–400 |
| Network hop | LAN | < 5 |
| Final transcript from streaming speech-to-text | Mac | 150–300 |
| Language model, time to first token | Mac or cloud | 150–400 |
| Speech synthesis, first audio chunk | Mac | 100–250 |
| Output buffer | Pi | 20–50 |
| **Total, end of speech → first sound** | | **≈ 0.6–1.4 s** |

Replies that need the large model on the Mac (D-009) take longer; the assistant starts with a short spoken holding phrase so the silence never passes about a second.

The typical gap between turns in human conversation is about 200 ms (Stivers et al., PNAS 2009). The end-of-turn step is usually the largest term and the least visible one: a silence timer that is too short cuts people off, and one that is too long feels slow. Predicting the end of a turn from the words and prosody, rather than waiting for silence, is a research question this project can measure.

## Mac helper (stage 4)

- **Push to talk:** hold a key (for example right Option) to speak, release to send. Hammerspoon handles the hotkey and an on-screen overlay; a small Swift menu-bar app can replace it later.
- **Typed commands:** a Spotlight-style box for when speaking is not an option.
- **Actions:** each one is a macOS Shortcut (add reminder, calendar event, draft message, open project). The agent calls `shortcuts run "<name>"`, and the same Shortcut works by hand. Clicking on screenshots is the last resort (D-009).
- **The agent's browser** runs under Playwright on the second Mac screen, with its own profile and logins.
- **Approvals:** anything that sends, deletes, buys or posts shows a Yes/No prompt and is read aloud.
- **Model server:** an OpenAI-compatible endpoint on the Mac, started at login, reachable only over Tailscale.

**Will the model fit next to daily work?** Weights take about total parameters × bits ÷ 8, plus about 10 %. At 4-bit: 16B ≈ 9 GB, 30B ≈ 17 GB, 70B ≈ 38 GB. Keep the model and its cache under about half of the Mac's 64 GB so the browser and other apps never swap. Speed depends on the parameters active per token, so mixture-of-experts models with a few billion active parameters reply fastest.

**Choosing the model:** run 30 real commands from the silent-speech `commands.yaml` against each candidate. Measure task success, valid tool calls and time to first action, and publish the table. Leaderboards measure someone else's tasks.

## Measurements

- Time every stage for every turn. Log on the Pi with one clock where possible; where a stage runs on another machine, sync clocks with chrony and record the offset.
- Word error rate at 1, 3 and 5 m, normal and quiet voice, beamforming on and off.
- Speaker check: false accepts and false rejects with a video playing at several volumes.
- Echo: echo return loss enhancement (ERLE) for the array's AEC against AEC3 on the Pi.
- Barge-in: share of interruptions that stop playback within 300 ms.
- Voice: blind listening test. A recorded human voice through the MR4 first (hardware ceiling), then each synthesis model.

## First steps when the hardware arrives

1. Flash the Flex to its USB firmware (follow Seeed's current instructions and note the firmware version in `notes/`).
2. On the Pi: `arecord -l` and `aplay -l`; note card numbers and channel counts.
3. Record 10 s of speech at 1 m; check levels and which channels are processed and which are raw.
4. Loopback test: play a click through the MR4 and record it on the Flex. This gives the hardware and acoustic delay, which the echo canceller needs.
