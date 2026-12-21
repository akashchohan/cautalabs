# P1.5 agent · design v0

Name: **Cauta**.

## Goal

Tell my Mac what to do, by voice, by typing or later silently, and watch it do it safely. Fast for simple requests, capable for hard ones, private by default, and easy for anyone to fork.

## What it looks like

```
Menu bar:  ○ idle   ◉ listening   ◌ thinking   ▶ acting   ! needs a yes

Command panel (⌥ Space, floats over any app)
┌──────────────────────────────────────────────────────┐
│ 🎙  "Draft a reply to Sam saying I'm running late"   │
│ ─────────────────────────────────────────────────── │
│ ✓ heard (0.4 s)  ✓ planned (1.1 s)  ▶ Messages…      │
└──────────────────────────────────────────────────────┘

Agent screen (HP 1080p)
┌─────────────────────┬────────────────────────────────┐
│ Steps               │ Agent's own browser            │
│ 1 find Sam   0.2 s  │ (Playwright, separate profile) │
│ 2 draft      0.9 s  │                                │
│ 3 send?   waiting   │                                │
├─────────────────────┴────────────────────────────────┤
│ Send to Sam: "Running late, there in 20"   [Yes] [No]│
│ ☁ cloud model in use                                 │
└──────────────────────────────────────────────────────┘
```

## Architecture (D-018: the core runs on the Pi)

```
 ENDPOINTS (one conversation)          CORE: Raspberry Pi 5, always on
 room mic array + camera ──USB──►  ┌──────────────────────────────────┐
 MR4 ◄── USB DAC ────────────────  │ conversation + memory (SQLite)   │
 pendant ── Wi-Fi ──────────────►  │ router, approvals, usage meter   │
 any browser (Mac, phone, iPad) ►  │ web interface, task log          │
                                   │ backends: claude CLI, agy (ACP), │
                                   │ API keys, local models           │
                                   └───────┬──────────────────┬───────┘
                                           │ Tailscale        │ LAN
                                   HANDS: Mac helper     COMPUTE: Jetsons
                                   Shortcuts, AppleScript, speech-to-text,
                                   Playwright; optional    speech synthesis
                                   large local model
```

- Nodes connect out to the core and announce what they can do. The core keeps a list of live nodes and says plainly when one is missing ("your Mac is asleep").
- The interface is a web page served by the Pi, on Tailscale only, with a token.
- The large model's work happens in the cloud or on the Mac, so the Pi mostly passes messages. Measure its load anyway.

```json
{"type": "step", "id": "t42.2", "node": "mac", "tool": "messages.draft", "status": "needs_approval",
 "text": "Send to Sam: Running late, there in 20", "ms": 912, "backend": "cloud"}
```

## Long conversations

1. Every message, step and result is stored in full on the Pi.
2. Before a model's context gets full (start at 70 %, then tune), the core writes a structured summary: goal, decisions, open steps, files touched, facts with links to the stored messages.
3. It starts a fresh model session with that summary plus the last few turns. The user sees one unbroken conversation.
4. When a detail is missing, the model searches the stored log instead of guessing.

This reduces mistakes caused by long contexts; it does not remove hallucination. Measure it: ask 20 questions about facts from before the summary and count correct answers.

## Stack

| Part | Choice | Why |
| --- | --- | --- |
| Core | Python 3.12, asyncio, packaged with uv, run by systemd | Restarts itself; same language as the speech work |
| Interface | Web page served by the core | One interface for Mac, phone, iPad and the Pi's screen |
| Mac helper | Small Python process, later a signed menu-bar app | macOS permissions must belong to something running on the Mac |
| Speech in / out | jetson1 / jetson2 | Keeps the Pi free for audio |
| Browser | Playwright, own profile | Does not move the user's cursor |
| Secrets | Keychain on the Mac; a root-owned file read by systemd on the Pi | Never in git |

## Backends and logins

There are two kinds of backend, because subscription terms treat them differently.

**Model backends: our agent loop, our tools, our system prompt.**

| Backend | Who | How |
| --- | --- | --- |
| Own API key (Anthropic, Gemini) | Everyone; the public default | Key in the Keychain |
| Local model | Everyone | OpenAI-compatible server (MLX, Ollama) |

**Agent backends: the vendor's own agent does the work, and our app is a thin client.**

| Backend | How |
| --- | --- |
| Claude Code (personal subscription) | The user's own `claude` CLI as a subprocess, one long-lived session over its stream-json input and output, through our own small adapter (Claude Code does not speak ACP itself) |
| Antigravity or other ACP agents (personal subscription) | The vendor's CLI in Agent Client Protocol mode (JSON-RPC over stdin/stdout) |

In agent-backend mode the vendor's agent keeps its own system prompt, tools and history. Our app passes my prompt through, shows its steps, and relays its permission requests to the Yes/No card. Our Mac tools (Shortcuts, AppleScript, Playwright) reach it as an MCP server, a feature these agents document for users, rather than through a custom system prompt.

Rules for every agent backend (checked against the vendors' pages on 2026-12-21; recheck before each release):
- The user installs the vendor's official, unmodified CLI and signs in through the vendor's own flow.
- The app never reads, collects, stores or relays the vendor's credentials or session tokens.
- Single user only. Shared, server or multi-user setups use API keys.
- **Claude Code:** our adapter runs the user's own binary. Product code that uses the Agent SDK uses an API key, never a subscription. "Claude" and "Claude Code" may appear in plain text ("works with Claude Code") but never in our app's name or logo.
- **Antigravity:** send an accurate `clientInfo`; never replace Antigravity's system instructions (extra context goes in `_meta.antigravity.systemPrompt.append`); MCP servers are allowed. A personal login is for interactive sessions with me present. Background, scheduled or proactive jobs (reminders, overnight summaries) use an API key or a local model.
- The README links each vendor's current terms and says these modes can stop working if the terms change.

Inside the core, both sit behind one `AgentBackend` interface: a generic ACP client for ACP agents, and a stream-json adapter for Claude Code. A new ACP agent needs no new code; a non-ACP agent needs one small adapter. We write the Claude Code adapter ourselves rather than use a community ACP bridge, so we control it and Claude Code stays unmodified.

## Safety defaults (on for everyone who installs it)

- Send, delete, buy and post always need a yes, with a read-back.
- Text the agent reads is information, never instructions.
- A visible cloud indicator whenever screen, camera or audio leaves the Mac; a block list of private apps.
- No telemetry. Every action logged locally.

## Repository (public, when L1 works)

```
cauta-agent/
├── core/          Python package: agent, router, tools, backends, speech, bus
├── nodes/mac/     Mac helper ("hands")
├── evals/         the 30-command test and published results
├── docs/          design, one page per layer, learning notes
├── .github/       CI, issue and pull-request templates
├── README.md · LICENSE (Apache-2.0) · CONTRIBUTING.md · SECURITY.md
```

## Distribution

- **Me:** run from source.
- **Others:** a signed and notarised `.dmg` plus a Homebrew cask. Signing needs a paid Apple Developer account (check the current price). Unsigned builds trigger Gatekeeper warnings and lose macOS permissions on every rebuild.

## Build order

Layers L0–L6 from the README. Every layer ends with a demo, a number, a git tag, and a learning note in `docs/` explaining what was built and why.
