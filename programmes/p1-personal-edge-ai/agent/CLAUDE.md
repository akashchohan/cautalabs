# Build brief for the agent (read first)

Name: **Cauta** (wake word "Hey Cauta"). Check GitHub and trademark clashes before the public repo is created; until then the folder stays `agent/`.

## What we are building

A personal agent whose **core runs on a Raspberry Pi 5** and is always on. Commands arrive by voice, typing or (later) silent speech; the Pi and the Mac carry them out; risky steps need a yes; replies are spoken. The Mac is a "hands" node, not the home of the software (D-018). Design: `DESIGN.md`. Decisions: `../../../DECISIONS.md` (D-009 to D-021). Layers L0–L6: `README.md`.

## How to work

- **Where:** edit only in this folder on the Mac. Deploy to the Pi with a script and test there over SSH (D-020). Flash ESP32 boards from the Mac by USB.
- **Teaching mode:** the author makes the decisions and wants to understand every part. For each step: explain the idea in simple words, say what to do, wait, then check the result. In every layer leave at least one important function for the author to write, then review it. End each layer with three questions the author answers in their own words.
- **Speed:** follow D-021 and show the time of every step.
- Build one layer at a time. Each layer ends with a demo, a measured number, a git tag (`L0`, `L1`, …) and a short learning note in `docs/` explaining what was built and why, for a reader learning as they go.
- Python 3.12 core, asyncio, packaged with uv, run by systemd on the Pi. The interface is a web page served by the Pi on Tailscale only, with a token. The Mac runs a small helper that connects out to the Pi.
- Before using any library version, model name, price or vendor rule, check it on the web: these change monthly. The facts below were checked on 2026-12-21.
- Claude Code on ARM64 Linux is officially supported (4 GB+ RAM). Sign in on the Pi through Claude Code's own login; do not copy credential files from the Mac.
- Give Cauta its own Linux user on the Pi without passwordless sudo.
- Never read, copy or move another app's credentials or session tokens.
- Ask before pushing to a public remote; show the diff.

## Current facts (checked 2026-12-21; re-check before relying on them)

**Speech in (local)**
- NVIDIA Parakeet TDT 0.6B v3 is reported to beat Whisper large-v3 on English accuracy at a quarter of the size. On Apple Silicon: `parakeet-mlx` (Python) or FluidAudio (Swift, Neural Engine).
- NVIDIA Nemotron Speech Streaming (~600M) is reported as the strongest low-latency streaming option; Whisper large-v3/turbo for language breadth (whisper.cpp, Metal).
- `mlx-audio` (MIT) wraps several STT and TTS models behind one API on MLX.

**Speech out**
- Chatterbox Turbo (Resemble AI): 350M parameters, MIT licence, zero-shot voice cloning from about 5 s of audio, paralinguistic tags such as [laugh], every output watermarked (PerTh). Vendor latency claims range from 75 ms to sub-200 ms; one independent write-up measured about 470 ms to the first chunk on an RTX 4090. Measure it on the Mac and on a Jetson before choosing. `pip install chatterbox-tts`; an ONNX export exists.

**Local language models**
- Qwen4-35B-A3B (mixture of experts, about 3B active parameters, native vision) is supported by Linger's engine as of December 2026; at 4-bit it fits the 64 GB Mac with room for daily work.

**Backends and terms**
- Claude Code: an end user may sign in to the unmodified binary with their own subscription; apps must not collect or relay Claude credentials; products using the Agent SDK use API keys; "Claude" may not be in our product name or logo. Claude Code does not speak ACP: use our own stream-json adapter.
- Antigravity (`agy acp`, 30 Nov 2026 terms as quoted secondhand): third-party ACP interfaces and MCP servers allowed; no use as a raw model inside another agent loop; do not replace its system instructions (append via `_meta.antigravity.systemPrompt.append`); send accurate `clientInfo`; personal logins for interactive use only, background jobs on API keys or local models. Read antigravity.google/terms before shipping.

**Prior art (learn from, do not copy)**
- Linger (SimplexAI Labs, TypeScript): separates the interface and coordination layer from the "runtime" that executes a request (Claude Code, Codex, Pi); local MoE engine PolyStrata; unsigned Mac build. Licence is a modified Apache 2.0 with commercial restrictions, so do not reuse its code.
- AgentS (one interface over Claude Code, Antigravity, local models), Agent! (native Swift, MIT).

## What makes Cauta different (keep every feature pointed at these)

1. **Silent-speech input** (P1.2) as a first-class input next to voice and text.
2. **Measured in public:** every step timed in the UI; the 30-command evaluation of own loop vs vendor agents vs local models is published.
3. **Split across devices:** always-on layer on a Raspberry Pi and Jetsons, large model on the Mac (D-009).
4. **Private both ways:** bone-conduction output, cloud indicator, approvals on by default.
5. **Accessibility:** mono and single-ear output as a first-class setting.

## Features asked for, and how they fit

- **Backends:** Claude Code (own stream-json adapter) and Antigravity (ACP client) behind one `AgentBackend` interface; API-key and local models behind a `ModelBackend` interface.
- **Model auto-switching (L4):** a small, fast router (rules first, then a small local model) decides per request: quick or private → local model; multi-step work → Claude Code (Haiku for quick steps, Sonnet by default, Opus for hard planning); long-context or Google work → Antigravity; vision → a vision-capable model. Log every decision and its reason.
- **Context handoff:** context lives in Cauta's own task store (SQLite: goal, steps, files touched, decisions, short running summary), never only in one model's chat history. A context packer builds the prompt for whichever backend is chosen, so switching models keeps the thread.
- **Usage meter:** per backend, per day: requests, input and output tokens, time, estimated cost. Local models and API keys report exact numbers; for Claude Code use the usage its stream-json results report (verify the fields); show "not reported" where a backend gives nothing. A small panel shows what used the most today.
- **Webcam and screen:** frames on demand or on change, never streamed continuously (README, L5).
- **Clicking and dragging (computer use):** allowed for ordinary Mac apps as the last resort, after Shortcuts, AppleScript and Playwright. **Never** automate the claude.ai website, the Claude desktop chat, or the Antigravity app by clicking and typing: that is automated use of consumer apps. To change project files, Cauta asks Claude Code, which edits the folders and pushes to GitHub; claude.ai Projects read the same files from GitHub.
- **Pendant endpoint (today's hardware):** Waveshare ESP32-S3-Touch-AMOLED-1.75: dual microphones (ES7210), speaker output (ES8311, MX1.25 header), IMU, battery, round touch display. Firmware streams 16 kHz mic audio to the Pi over Wi-Fi, plays replies, and shows Cauta's state and the current command on the display. It is an audio endpoint in the sense of D-006. The message format is in `../wear/CLAUDE.md`; support it from L2. The speaker header can later drive the bone-conduction transducer (check its power rating first).

- **Delegation:** use Claude Code's own subagents (`model: haiku` for searches, logs and small edits; Sonnet as the main session; Opus for hard planning). Do not build a second system for this.
- **Gemini:** Antigravity's Google AI Pro quota includes Gemini Helium and refreshes every 5 hours with weekly limits, so meter it like the others. Use it for tasks started by the user. Live voice and video goes through the Gemini API, which is billed separately (check before L6).
- **Echo and recording:** follow D-019.

## Next step

L0, edited here and running on the Pi: a deploy script and a systemd service with a web page (text box and live log). A typed command is stored with timestamps, then either runs one harmless command on the Pi or is sent to the Mac helper, which runs one macOS Shortcut. Show the time of every hop. Tag `L0`, write `docs/L0.md`.
