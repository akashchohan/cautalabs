# Cauta: progress and handover

Read this first when continuing in a new session or from another Claude account. Rules are in `../CLAUDE.md`, the design in `../DESIGN.md`. Update this file at the end of every step.

Last updated: 2026-12-22

## Where things stand

Cauta runs on the Raspberry Pi 5 as a service. You open its page from any device on Tailscale, log in with your password, and type. Fixed commands (`uptime`) run on the Pi. Camera words (`look left`, `take a photo`) move the webcam. Everything else goes to Claude or Gemini, which may only search the web.

| Part | State |
| --- | --- |
| Core, storage, timing, page | Working |
| Automatic start and restart (systemd) | Working |
| Claude: Haiku, Sonnet, Opus, with automatic model and effort | Working. Fable is listed but needs extra paid credits |
| Web search, with results as cards | Working |
| Password login | Working. The first password is chosen on the Pi's own screen; other devices are refused. The long token still works as a spare key |
| Webcam: live view, photo, pan, tilt, zoom, "what do you see?" | Pan and tilt measured on the Pi. The live view in the page on the Pi has not been checked by a person |
| Cauta icon on the Pi's desktop | Installed. Should no longer ask "execute?"; not yet clicked again by a person |
| Conversation memory across restarts | Working |
| Read answers aloud, with the browser's own voices | Built. The speakers play a test sound; the Pi has no speech program yet, so the Pi itself stays silent |
| Mac helper (last part of L0) | Not started |
| More tools, with Yes/No approvals (L1) | Not started |
| Gemini through Antigravity: Helium and Hydrogen | Working, with web search. Used when chosen in the list or when the message says "Gemini". Cannot get photos yet |
| Room speakers | Seen by the Pi as "KT USB Audio" and selected as output; nothing speaks through them yet |
| Microphone, Jetsons (L2) | Not started |

## What we did, in order

1. **Looked at the Pi:** Pi 5, 8 GB, Debian 13, SSD, wired network.
2. **Made a `cauta` user** without sudo, reached with the Mac's SSH key. Code is deployed and run as this user.
3. **First page and deploy script:** listens on Tailscale only and needs a token. Copies only named files.
4. **Storage:** every command is saved in SQLite before anything acts on it.
5. **First action:** a fixed list of commands. Typed text never reaches a terminal.
6. **Claude:** the official Claude Code program, signed in by the user, kept open for speed, all tools off.
7. **Service:** systemd starts Cauta at boot and after a crash.
8. **Interface:** streaming answers, model choice, status, usage today, reading aloud, phone layout. Green means it stayed on the Pi, blue means it went to the cloud.

9. **Search, models and camera:** `core/chooser.py` picks a model and effort by simple rules. `core/camera.py` takes one photo when asked and moves the camera.
10. **Password, Gemini, new look:** a password page, a second brain, a live camera window and a redesigned page with motion.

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
| Password fingerprint | `/home/cauta/.local/share/cauta/password` |
| Claude's login | managed by Claude Code itself; Cauta never opens it |

| File | Job |
| --- | --- |
| `core/app.py` | web server, login, sends each command where it belongs |
| `core/router.py` | decides who handles a command |
| `core/actions.py` | the fixed commands the Pi may run |
| `core/backends/claude.py` | talks to Claude Code |
| `core/backends/gemini.py` | runs Google's `agy` once per question |
| `core/password.py` | the password's fingerprint, and the limit on wrong tries |
| `core/chooser.py` | picks model and effort |
| `core/camera.py` | the webcam |
| `core/store.py` | the database |
| `core/status.py` | what the settings panel shows |
| `core/web/` | the page |

## Everyday commands, from this folder on the Mac

```bash
uv run python -m unittest discover tests   # test
./deploy.sh                                # copy to the Pi and restart
./desktop-icon.sh                          # put the icon on the Pi's desktop (once)
ssh cauta@rasp5 'systemctl status cauta'   # is it running?
ssh -t cauta@rasp5 '~/.local/bin/claude auth login --claudeai'   # sign in or change account
ssh -t cauta@rasp5 'cd cauta && .venv/bin/python -m core.password'   # change the password
```

A change to `cauta.service` also needs installing with sudo on the Pi. `rasp5` asks for a password, so the author runs that.

## Privacy facts

- Cauta does not save photos. A photo sent with "what do you see?" goes to Claude, and Claude Code keeps its own copy of the conversation under `/home/cauta/.claude`.
- The live camera view stays between the Pi and the browser. The camera switches off about 4 seconds after its window closes.
- When you switch between Claude and Gemini, the newer one is sent up to 6 recent questions and answers, so it can follow the conversation.

## Good to know

- **Camera:** it turns only while it is switched on, so a move also switches it on for a few seconds.
- **Gemini's login:** signing in over SSH makes `agy` keep its login in its own file, but outside SSH it looks for a desktop keyring. `clean_environment()` sets an undocumented switch, `AGY_CLI_FORCE_FILE_TOKEN_STORAGE`, to fix this. Check it when `agy` updates.
- **Black desktop on the Pi:** the program that draws it (`pcmanfm-pi`) had stopped after logging out and in. `pcmanfm --desktop` was sent again from the Mac, but open windows covered the screen, so nobody has confirmed the wallpaper is back. The cause is unknown. If it is black again, restart the Pi.
- **Logging in to the Pi:** always as `rasp5`. `cauta` has no password on purpose.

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
2. Gemini: test by hand that it cannot run commands or read files. Cauta denies those, and Google's documentation says deny rules win and unapproved tools are refused, but this has not been tried. Its terms (read 2026-12-22) do not allow use as a raw model inside another agent loop, nor its login outside the official program.
3. Room voice: Piper on the Pi as a first version (ask before downloading: 35 MB program, 63 MB voice). The page plays the sound, so it comes out of the device that shows the page.
4. Tools for Claude, one at a time, with Yes/No approvals.
5. Talking to Cauta: choose the microphone, then speech-to-text and speech on the Jetsons (`jetson` and `jetson2` on Tailscale).
6. Daily readable export and encrypted backup of the database (D-022).
