# Cauta: progress and handover

New session or another Claude account: read this file, then continue. Update it after every step.
Last updated: 2026-12-22

## State

| Part | State |
| --- | --- |
| Service on the Pi, page, storage, timing | Working |
| Password login | Working. The first password can be chosen only on the Pi's own screen |
| Claude (Haiku, Sonnet, Opus), automatic choice of model and effort, web search | Working |
| Gemini (Helium, Hydrogen), web search | Working. Used when chosen, or when the message says "Gemini" |
| Camera: live view, any angle, zoom, click to turn | Working. Left and right were swapped on 2026-12-22 to match the picture; check once in daylight |
| Claude and Gemini turn the camera and see through it | Tested on the Pi with a test picture |
| Camera follows a person ("track me") | Built. Needs `pi-camera.rules` installed once with sudo, then a test |
| Natural voice | Working from the Pi to the Mac and back: Chatterbox Turbo. Not yet heard through the room speakers. See "Voice" below |
| Pi desktop: icons for Cauta and Switch user, top bar check at login | Installed. The check has not been through a real login yet |
| Mac helper, approvals, microphone, Jetsons | Not started |

## How it fits together

```
page (any device) --Tailscale--> core/app.py on the Pi --> core/router.py
   fixed commands  -> core/actions.py, core/camera.py
   everything else -> core/chooser.py -> core/backends/claude.py or gemini.py
                         they reach core/tools.py (camera) through core/bridge.py
   speech          <- core/voice.py <- core/bridge.py <- SSH <- mac/voice.py on the Mac
```

`core/store.py` is the database, `core/tracking.py` the camera's follow mode, `core/password.py` the login, `core/status.py` the settings panel, `core/web/` the page.

| On the Pi | Where |
| --- | --- |
| Running copy of the code | `/home/cauta/cauta` |
| Conversations, settings, password fingerprint, private sockets | `/home/cauta/.local/share/cauta/` (no backup yet) |
| Address and long token (spare key) | `/etc/cauta/env`, root only |
| Service | `/etc/systemd/system/cauta.service`, from `cauta.service` here |

## Commands, from this folder on the Mac

```bash
uv run python -m unittest discover tests   # test
./deploy.sh                                # copy to the Pi and restart
mac/voice.sh                               # natural voice; leave it running
./desktop-icon.sh                          # set up the Pi's desktop (once)
ssh cauta@rasp5 'systemctl status cauta'
ssh -t cauta@rasp5 'cd cauta && .venv/bin/python -m core.password'      # change the password
ssh -t cauta@rasp5 '~/.local/bin/claude auth login --claudeai'          # Claude account
ssh -t cauta@rasp5 '~/.local/bin/agy login --no-browser'                # Google account
```

Log in to the Pi's desktop as `rasp5`. `cauta` has no password on purpose. Changes to `cauta.service` or `pi-camera.rules` need sudo, which asks for `rasp5`'s password, so the author runs them. For the camera rule:

```bash
scp pi-camera.rules rasp5@rasp5:
ssh -t rasp5@rasp5 'sudo install -m 644 pi-camera.rules /etc/udev/rules.d/99-cauta-camera.rules && sudo udevadm control --reload && sudo udevadm trigger --subsystem-match=hidraw'
```

## Moving to another Claude account

1. **On the Mac:** sign in to Claude Code with the new account, open this folder and say "Read docs/PROGRESS.md and continue".
2. **On the Pi:** run the Claude account command above, then press New conversation. Saved messages stay.

The code comes from GitHub. Not on GitHub: the Pi's database, the logins, and the downloaded voice.

## Lessons that cost time

- **Claude Code:** do not use `--bare`; it does not work with a subscription login. Options that take several values swallow the text after them.
- **Gemini's login:** outside SSH, `agy` looks for a desktop keyring. `clean_environment()` sets an undocumented switch, `AGY_CLI_FORCE_FILE_TOKEN_STORAGE`. Check it when `agy` updates.
- **Gemini's files:** it saves camera photos as files, so it may read only its own `brain` folder. Private folders are denied by name. Google documents that anything unlisted is refused without a person to ask; that part has not been tested.
- **Camera:** it turns and follows only while it is switched on. The camera's own "pan" counts the opposite way to the picture. While following, a manual move must switch following off first.
- **Pi desktop:** after a user switch, the top bar or wallpaper was missing. The likely cause is the Pi's own starter script giving up when the login screen's session ends.

## Voice

Chatterbox Turbo (MIT), full quality, English only, with its built-in voice; no real person is copied. It can do: sigh, gasp, chuckle, laugh, clear throat, sniff, cough, groan, shush. It cannot sneeze, and has no breath sound of its own. Its makers stopped updating it in August 2026. Higgs TTS 3 can sneeze, but its licence forbids commercial use. Speech input, when added, should be English-only too. `mac/voice.sh` must be running for the voice to work, and it does not start by itself yet.

## Measured (single tries)

| What | Time |
| --- | --- |
| Browser to Pi and back | 2.5 ms |
| Saving a command | 3.9 to 5.0 ms |
| Claude Sonnet, first words | 0.6 to 1.6 s |
| Gemini Helium, web search answer | 7.2 s |
| Claude Haiku: turn the camera, look, answer | 8.7 s |
| Gemini Helium: look, answer | 14.1 s |
| Voice: a short sentence (1.7 s of speech) | made in 0.7 s |
| Voice: a long reply (15.2 s of speech) | made in 4.1 s |

## Privacy

- Photos are not saved by Cauta. A photo a model looks at goes to that company, and its program keeps a copy in `/home/cauta/.claude` or `.gemini`. The page always shows it too.
- Models can use the camera only while answering a message. The live view stays between the Pi and the browser.
- When you switch between Claude and Gemini, the new one gets up to 6 recent questions and answers.
- Speech is made on the Mac and never sent to the cloud.

## Next

1. Mac helper: runs one Shortcut. Then measure, write `docs/L0.md`, tag `L0`.
2. Speech in, English only (the camera has a microphone), so "track me" can be spoken. Later on the Jetsons; the Mac's SSH key is not on them yet.
3. Tools for Claude with Yes/No approvals.
4. Daily readable export and encrypted backup of the database (D-022).
