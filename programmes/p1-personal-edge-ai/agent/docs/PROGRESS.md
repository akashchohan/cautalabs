# Cauta: progress and handover

New session or another Claude account: read this file, then continue. Update it after every step.
Last updated: 2026-12-22

## State

| Part | State |
| --- | --- |
| Service on the Pi, page, storage, timing | Working |
| Password login | Working. The first password can be chosen only on the Pi's own screen |
| Claude (Haiku, Sonnet, Opus), web search | Working. In Auto, Haiku starts at once and hands over to Sonnet or Opus in the middle of the answer when the *meaning* deserves it (`think_deeper` in `core/tools.py`) |
| Gemini (Helium, Hydrogen), web search | Working. Used when chosen, or when the message says "Gemini" |
| Camera: live view, any angle, zoom, click to turn | Working. Left and right were swapped on 2026-12-22 to match the picture; check once in daylight |
| Claude and Gemini turn the camera and see through it | Tested on the Pi with a test picture |
| Camera follows a person ("track me") | Rule installed; switches on (0.8 s) and off (0.5 s) on the real camera. Following a person not seen yet: it was dark |
| Natural voice | Working from the Pi to the Mac and back: Chatterbox Turbo. Not yet heard through the room speakers. See "Voice" below |
| Pi desktop: icons for Cauta and Switch user, top bar check at login | Installed. The check has not been through a real login yet |
| Memory: facts, current work, files, daily conversations, search | Working. Tested with real models: Claude learned a fact, Gemini knew it in a new conversation |
| Mac control: apps, sound, status, Shortcuts, AppleScript, and a real browser (open, search, read, scroll, click, type, play music) | Working, tested with real models. See "Control" below |
| Commands on the Pi | Working, in a closed room (`core/shell.py`): it sees only the owner's files |
| Voice and Mac helper start at Mac login | Working (`com.cauta.voice`, `com.cauta.helper`) |
| Talking to Cauta | Jetson part running and measured with made-up speech. Not yet tried with the author's own voice and microphone |
| Jetsons | `cauta@jetson` runs the ears (`jetson/`), at every start. `pjetson@jetson2` is free. Both: Orin Nano Super, 8 GB, JetPack 6.2 |
| New look: glass, menus, Live panel, moving ring, microphone and speaker choice | Working on the Mac and phone size. Not yet seen on the Pi's own screen |

## How it fits together

```
page (any device) --Tailscale--> core/app.py on the Pi --> core/router.py
   fixed commands  -> core/actions.py, core/camera.py
   everything else -> core/chooser.py -> core/backends/claude.py or gemini.py
                         they reach core/tools.py (camera, memory, Mac) through core/bridge.py
   speech, Mac, microphone -> core/link.py <- core/bridge.py <- SSH <- mac/voice.py, mac/helper.py, jetson/ears.py
   memory          -> core/memory.py (files); core/keeper.py notes new facts 45 s after a conversation goes quiet
```

`core/store.py` is the database, `core/tracking.py` the camera's follow mode, `core/password.py` the login, `core/status.py` the settings panel, `core/web/` the page.

| On the Pi | Where |
| --- | --- |
| Running copy of the code | `/home/cauta/cauta` |
| Conversations, settings, password fingerprint, private sockets | `/home/cauta/.local/share/cauta/` (no backup yet) |
| Memory: `me.md`, `now.md`, `files/`, `days/`, older versions in `.old/` | `/home/cauta/.local/share/cauta/memory/`, also in the page under Memory |
| Ears on the Jetson | `/home/cauta/ears`, service `systemctl --user status ears`. Its key can only join the ears socket on the Pi |
| Cauta's Chrome profile on the Mac | `~/Library/Application Support/Cauta/Chrome` |
| Address and long token (spare key) | `/etc/cauta/env`, root only |
| Service | `/etc/systemd/system/cauta.service`, from `cauta.service` here |

## Commands, from this folder on the Mac

```bash
uv run python -m unittest discover tests   # test
./deploy.sh                                # copy to the Pi and restart
mac/start-at-login.sh voice                # natural voice, at every login (add `off` to stop)
mac/start-at-login.sh helper               # Mac control, at every login
jetson/deploy.sh                           # ears on the Jetson, after setup-user.sh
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

Open Cauta: `http://localhost:8420` on the Mac (needed for the microphone; works while the helper runs), `http://rasp5:8420` from other devices, or the icon on the Pi.

## Control

The author asked for full control on 2026-12-22, so it is on; "Ask me first" is in the menu at the top right.

- Always needs a Yes: pressing or entering anything that sends, posts, buys, deletes, submits or accepts, and scripts with such words.
- For 10 minutes after Cauta read a website, AppleScript and Shortcuts need a Yes, because a page can hide instructions. Pi commands then run without internet.
- Never: typing into password, code or card boxes; claude.ai, the Claude app or Antigravity; Keychain and SSH keys.
- The browser is a separate Chrome window. The author signs in there once to the sites Cauta should use.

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

Chatterbox Turbo (MIT), full quality, English only, with its built-in voice; no real person is copied. It can do: sigh, gasp, chuckle, laugh, clear throat, sniff, cough, groan, shush. It cannot sneeze, and has no breath sound of its own. Its makers stopped updating it in August 2026. Higgs TTS 3 can sneeze, but its licence forbids commercial use. 

It stays on the Mac: one report puts it at about 4 s a sentence on an Orin Nano, another ran out of memory; the Mac takes 0.7 s.

Better voice found, not downloaded: Fish Audio Drama 3 (`mlx-community/fish-audio-drama-3-4bit`, 23.8 GB). It leads the open models in Artificial Analysis' blind tests (1279, first Chatterbox 1021). Free for personal use, and commercially under $500k revenue. Its speed on an M1 Max is an estimate, so measure before switching.

Speech to text: NVIDIA Nemotron Speech Streaming EN 0.6B, int8, through sherpa-onnx on the Jetson's processor. English only, words appear while you speak. It waits 0.5 s of silence, or 1.5 s if the sentence sounds unfinished. It writes "Cauta" wrongly, so `ears.py` corrects the usual mistakes at the start of a sentence.

## Measured (single tries)

| What | Time |
| --- | --- |
| Browser to Pi and back | 2.5 ms |
| Saving a command | 3.9 to 5.0 ms |
| Claude Sonnet, first words | 0.6 to 1.6 s |
| Gemini Helium, web search answer | 7.2 s |
| Claude Haiku: turn the camera, look, answer | 8.7 s |
| Gemini Helium: look, answer | 14.1 s |
| Changing Claude's model in an open conversation | 0.003 s (a restart took about 1 s) |
| Last spoken word to finished text | 0.9 to 1.1 s |
| Greeting, first words | 0.6 s |
| Browser: open Wikipedia, read, answer | 5.2 s |
| Quick Mac command (open an app), no model | 0.1 s |
| Noting facts after a conversation (in the background) | 4.3 s |
| Voice: a short sentence (1.7 s of speech) | made in 0.7 s |
| Voice: a long reply (15.2 s of speech) | made in 4.1 s |

## Privacy

- Photos are not saved by Cauta. A photo a model looks at goes to that company, and its program keeps a copy in `/home/cauta/.claude` or `.gemini`. The page always shows it too.
- Models can use the camera only while answering a message. The live view stays between the Pi and the browser.
- The memory files are sent to whichever company's model answers. Facts are noted by Claude Haiku, which is told never to store passwords or codes.
- Sound from the microphone goes to the Pi and the Jetson only, and is never saved.
- When you switch between Claude and Gemini, the new one gets up to 6 recent questions and answers.
- Speech is made on the Mac and never sent to the cloud.

## Next

1. Try the ears with the author's voice, then tune the pause length.
2. Voice: download Drama 3 if the author says yes, measure, compare by ear.
3. Listen while Cauta speaks (now the ring interrupts it).
4. Daylight check of camera directions and following.
5. Encrypted nightly backup of the database and memory (D-022). The readable daily files exist.
6. Measure, write `docs/L0.md`, tag `L0`. A full teaching recap for the author at the end.
