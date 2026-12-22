# Cauta: progress and handover

Read this first when continuing in a new session or from another Claude account. Rules are in `../CLAUDE.md`, the design in `../DESIGN.md`. Update this file at the end of every step.

Last updated: 2026-12-22

## Where things stand

Cauta runs on the Raspberry Pi 5 as a service. You open its page from any device on Tailscale, log in with the Cauta token, and type. Fixed commands (`uptime`) run on the Pi. Everything else goes to Claude, which can answer but has no tools yet.

| Part | State |
| --- | --- |
| Core, storage, timing, page | Working |
| Automatic start and restart (systemd) | Working |
| Claude, with a choice of Haiku, Sonnet or Opus | Working, answers only |
| Conversation memory across restarts | Working |
| Read answers aloud, with the browser's own voices | Built; the sound has not been checked by ear |
| Mac helper (last part of L0) | Not started |
| Tools and Yes/No approvals for Claude (L1) | Not started |
| Gemini through Antigravity | Not installed |
| Microphone, Jetsons, room speakers (L2) | Not started |

## What we did, in order

1. **Looked at the Pi:** Pi 5, 8 GB, Debian 13, SSD, wired network.
2. **Made a `cauta` user** without sudo, reached with the Mac's SSH key. Code is deployed and run as this user.
3. **First page and deploy script:** listens on Tailscale only and needs a token. Copies only named files.
4. **Storage:** every command is saved in SQLite before anything acts on it.
5. **First action:** a fixed list of commands. Typed text never reaches a terminal.
6. **Claude:** the official Claude Code program, signed in by the user, kept open for speed, all tools off.
7. **Service:** systemd starts Cauta at boot and after a crash.
8. **Interface:** streaming answers, model choice, status, usage today, reading aloud, phone layout. Green means it stayed on the Pi, amber means it went to the cloud.

The order in the README changed: Claude (from L1) came before the Mac helper, because the author wanted the brain first.

## Measured on the Pi

| What | Time |
| --- | --- |
| Browser to core and back | 2.5 ms |
| Saving a command, at human pace | 3.9 to 5.0 ms |
| `uptime` | about 2 ms |
| Claude Sonnet, first words, first question | 1.3 to 1.6 s |
| Claude Sonnet, first words, later questions | 0.6 to 0.8 s |

These are single tries, not averages. L0 still needs a proper measurement.

## Where everything lives

| What | Where |
| --- | --- |
| Code (edit here only) | this folder on the Mac |
| Code (running copy) | `/home/cauta/cauta` on the Pi |
| Conversations and settings | `/home/cauta/.local/share/cauta/cauta.db`, not backed up yet |
| Address and token | `/etc/cauta/env`, readable by root only |
| Service file | `/etc/systemd/system/cauta.service`, from `cauta.service` here |
| Claude's login | managed by Claude Code itself; Cauta never opens it |

| File | Job |
| --- | --- |
| `core/app.py` | web server, login, sends each command where it belongs |
| `core/router.py` | decides who handles a command |
| `core/actions.py` | the fixed commands the Pi may run |
| `core/backends/claude.py` | talks to Claude Code |
| `core/store.py` | the database |
| `core/status.py` | what the settings panel shows |
| `core/web/` | the page |

## Everyday commands, from this folder on the Mac

```bash
uv run python -m unittest discover tests   # test
./deploy.sh                                # copy to the Pi and restart
ssh cauta@rasp5 'systemctl status cauta'   # is it running?
ssh -t cauta@rasp5 '~/.local/bin/claude auth login --claudeai'   # sign in or change account
```

A change to `cauta.service` also needs installing with sudo on the Pi. `rasp5` asks for a password, so the author runs that.

## Agreed rules

- Ask before any sudo and before any push. Check all outgoing commits for secrets and personal data before a push.
- The author asked not to be given coding exercises. Build it, then explain it in simple words.
- Passwords, tokens and sign-in codes never go into the chat, git or Cauta's page.
- Claude Code must stay unmodified, for one person, signed in by that person. Do not use `--bare`: it does not work with a subscription login, and Anthropic says it will become the default for `-p`, so check this when Claude Code updates.

## Changing the Claude account

There are two separate logins. Moving one does not move the other.

1. **The Pi**, which gives Cauta its brain: run the sign-in command above with the new account, then press New conversation. Saved messages stay. Claude's own memory of the old conversation may not carry over; Cauta then starts a fresh one.
2. **Claude Code on the Mac**, used to build Cauta: sign in with the new account, open this folder and say: "Read docs/PROGRESS.md and continue."

## Next steps

1. Mac helper: connects out to the Pi and runs one Shortcut. Then measure, write `docs/L0.md` and tag `L0`.
2. Gemini: install Antigravity on the Pi (ask first), sign in, add a second backend. Check its terms again.
3. Tools for Claude, one at a time, with Yes/No approvals.
4. Voice: plug the USB sound adapter and room microphone into the Pi, then speech-to-text and speech on the Jetsons (`jetson` and `jetson2` on Tailscale).
5. Daily readable export and encrypted backup of the database (D-022).
