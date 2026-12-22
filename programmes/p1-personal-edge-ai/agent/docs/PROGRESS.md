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
| Camera: live view and photos at 2560x1440, closer look at a part in 4K, any angle, zoom, click to turn | Working, checked in daylight on 2026-12-22. It sets automatic exposure, automatic white balance and neutral colours each time it switches on; another program had left it on manual |
| Camera steering by hand: joystick, arrow keys, click in the picture, hold to zoom | Working on the real camera through the page. 30 pictures a second while it turns |
| Claude and Gemini turn the camera and see through it | Tested on the Pi with a test picture |
| Camera follows a person ("track me") | Rule installed; switches on (0.8 s) and off (0.5 s) on the real camera. Following a person not seen yet |
| Natural voice | Working from the Pi to the Mac and back. Chatterbox Turbo ("Simple") is the usual one since 2026-12-22, because the author found Drama 3 robotic. VoxCPM2, Orpheus and Drama 3 can be chosen; sound menu, "Compare the voices" plays the same words with each. Loudness (40 to 250%) and pace (0.7 to 1.5, same pitch) are sliders there. See "Voice" below |
| Under every answer: Speak, Copy, Again (newest only), tokens and tokens a second | Working |
| Pi desktop: icons for Cauta and Switch user, top bar check at login | Installed. The check has not been through a real login yet |
| Memory: facts, current work, files, daily conversations, search | Working. Tested with real models: Claude learned a fact, Gemini knew it in a new conversation |
| Mac control: apps, sound, status, Shortcuts, AppleScript, and a real browser (open, search, read, scroll, click, type, play music) | Working, tested with real models. See "Control" below |
| The whole Mac screen: see, click, drag, scroll, type, keys, in any app | Working through "Cauta Hands", tested with real windows and a real model. See "Screen" below |
| Commands on the Pi | Working, in a closed room (`core/shell.py`): it sees only the owner's files |
| Voice and Mac helper start at Mac login | Working (`com.cauta.voice`, `com.cauta.helper`) |
| Talking to Cauta | Runs on the Mac first (`com.cauta.ears`), the Jetson is the reserve. Rehearsed with made-up voices: it learns the owner's voice, ignores others, stops when interrupted, needs "Cauta" again after a minute, pauses during a call. Not yet tried with the author's own voice, microphone and speakers |
| Voice window: always listening, ignores what is not meant for it | Working in rehearsal with computer voices, and 34 of 36 test sentences judged correctly by the real Haiku. Not yet tried with the author's voice. See "Listening" below |
| Light and dark look | Working, follows the Mac unless chosen (button at the top, or Settings) |
| Conversations: list, search, rename, switch, continue; long ones are summarised by themselves | Working, tested with real models |
| Voice clips of what the author said to Cauta | Saved on the Pi. "Delete that recording" removes the newest. The copy to Google Drive is not set up: it needs the author's sign-in |
| Reminders and timers, also repeating | Working. Simple ones need no model (4 ms). Shown on open pages and as a Mac notification; missed ones are shown later |
| Jetsons | `cauta@jetson` runs the ears (`jetson/`), at every start. `pjetson@jetson2` is free. Both: Orin Nano Super, 8 GB, JetPack 6.2 |
| New look: glass, menus, Live panel, moving ring, microphone and speaker choice | Working on the Mac and phone size. Not yet seen on the Pi's own screen |

## How it fits together

```
page (any device) --Tailscale--> core/app.py on the Pi --> core/router.py
   fixed commands  -> core/actions.py, core/camera.py
   everything else -> core/chooser.py -> core/backends/claude.py or gemini.py
                         they reach core/tools.py (camera, memory, Mac) through core/bridge.py
   speech, Mac, microphone -> core/link.py <- core/bridge.py <- SSH <- mac/voice.py, mac/helper.py, jetson/ears.py (on Mac and Jetson)
   memory          -> core/memory.py (files); core/keeper.py notes new facts 45 s after a conversation goes quiet
```

`core/store.py` is the database, `core/gimbal.py` the camera's motors and follow mode, `core/password.py` the login, `core/status.py` the settings panel, `core/recordings.py` the owner's voice, `core/reminders.py` reminders, `mac/calls.py` finds out whether a call is on, `core/web/` the page.

| On the Pi | Where |
| --- | --- |
| Running copy of the code | `/home/cauta/cauta` |
| Conversations, settings, password fingerprint, private sockets | `/home/cauta/.local/share/cauta/` (no backup yet) |
| Memory: `me.md`, `now.md`, `files/`, `days/`, older versions in `.old/` | `/home/cauta/.local/share/cauta/memory/`, also in the page under Memory |
| Voice clips by day, `words.jsonl` with their text, `voice-print.json` to recognise the owner | `/home/cauta/.local/share/cauta/recordings/` |
| Copy of the database and memory from before the conversations change | `/home/cauta/backup/` |
| Ears on the Mac: programs and models | `~/Library/Application Support/Cauta/ears-python` and `…/ears` |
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
mac/start-at-login.sh ears                 # hearing on the Mac (first run: mac/ears.sh, about 3.2 GB)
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

## Listening

Open the voice window with ⌘J (Ctrl+J), or press the ring. It can stay on top of other apps (Chrome's small window) and can start with the page (sound menu).

| Mode | What it does |
| --- | --- |
| Smart (usual) | The page decides first: the name "Cauta", a talk just now, or a sentence that sounds like a request. In doubt the sentence goes to Claude Haiku, which may answer exactly `[ignore]`. Then nothing is shown or kept, **but that sentence did go to the cloud** |
| After "Cauta" | Without the name nothing leaves the author's machines |
| Everything | Answers every sentence |

A spoken yes counts only from the learned voice; until the author has taught it, Yes must be pressed. The rule for the model is `OVERHEARD` in `core/app.py`.

## Control

The author asked for full control on 2026-12-22, so it is on; "Ask me first" is in the menu at the top right.

- The author's rule of 2026-12-22: do everything at once, ask only before deleting. Cauta also asks before paying (added for safety).
- Sending and posting go through at once when the author's own words asked for it. They need a Yes when Cauta read a website in the last 10 minutes and the words did not ask for it, because a page can hide instructions. Pi commands then run without internet.
- `CLAUDE.md` still has the older rule "send, delete, buy and post always need a yes". The author should choose one.
- Never: typing into password, code or card boxes; claude.ai, the Claude app or Antigravity; Keychain and SSH keys.
- Volume: some screens do not let the Mac change their volume. Then Cauta changes Spotify, Music or its own browser instead, and says so.
- The browser is a separate Chrome window. The author signs in there once to the sites Cauta should use. Web addresses open there, not in Safari, unless the author asks for their own browser. Its open tabs go with every question, so "click that story" and "close the BBC tab" mean the right one.

## Screen

`/Applications/Cauta Hands.app` (source `mac/hands/hands.swift`) reads the screen through macOS Accessibility and moves the real cursor; `mac/screen.py` holds the rules. The author gave it both permissions (Accessibility, Screen & System Audio Recording) on 2026-12-22.

- **Do not rebuild it without need** (`mac/hands/build.sh`): macOS then forgets the permissions and the author must switch them on again. The build skips an unchanged source.
- It must be built for macOS 15 (`-target`). Without that, macOS marked it as unsupported and hid it in System Settings.
- It looks only when a task needs it, and stops when the author moves the mouse.
- Never: password boxes and password apps, macOS permission windows, Claude, Antigravity, and Cauta's own page, so it cannot press its own Yes. Terminal and System Settings always need a Yes; so do buttons that delete, pay or send.
- Known limit: any program running as the author could start Cauta Hands and use its permissions.
- A model can press a wrong button. It sees the result after each step; in the Calculator test it noticed and corrected itself.

## Moving to another Claude account

1. **On the Mac:** sign in to Claude Code with the new account, open this folder and say "Read docs/PROGRESS.md and continue".
2. **On the Pi:** run the Claude account command above, then press New conversation. Saved messages stay.

The code comes from GitHub. Not on GitHub: the Pi's database, the logins, and the downloaded voice.

## Lessons that cost time

- **Claude Code:** do not use `--bare`; it does not work with a subscription login. Options that take several values swallow the text after them.
- **Gemini's login:** outside SSH, `agy` looks for a desktop keyring. `clean_environment()` sets an undocumented switch, `AGY_CLI_FORCE_FILE_TOKEN_STORAGE`. Check it when `agy` updates.
- **Gemini's files:** it saves camera photos as files, so it may read only its own `brain` folder. Private folders are denied by name. Google documents that anything unlisted is refused without a person to ask; that part has not been tested.
- **Camera:** it turns and follows only while it is switched on. The camera's own "pan" counts the opposite way to the picture. While following, a manual move must switch following off first.
- **Camera motors** (`core/gimbal.py`): the standard zoom and tilt commands jerk, so it uses the camera's own channel (`/dev/hidraw*`), found by reading its replies. A command gets lost now and then, so `Camera._arrive` looks and sends it again. Never send its firmware or reset messages.
- **Pages that fill late:** the BBC page read as empty until `_settle` in `mac/browser.py` waited for the page to stand still.
- **Pi desktop:** after a user switch, the top bar or wallpaper was missing. The likely cause is the Pi's own starter script giving up when the login screen's session ends.

## Voice

| Voice | Size, licence | First sound | Speed | Notes |
| --- | --- | --- | --- | --- |
| Simple (Chatterbox Turbo), usual | 3 GB, MIT | 1.1 s | 3.2 times real time | Performs sighs and chuckles |
| VoxCPM2, woman and man | 3.2 GB | 1.7 s | 2.1 to 2.3 | Makes its own pauses; it does not perform [sigh] or [chuckle] |
| Orpheus: Tara, Leah, Leo, Dan | 3.5 GB, Apache 2.0 | not measured yet | not measured yet | Download running on 2026-12-22; it appears in the list once complete. Set its level in `LEVEL` after measuring |
| Drama 3, three speakers | 24 GB, free for personal use | 0.3 to 0.75 s once loaded | 1.4 | Many moods; needs 16 s to load |

Measured directly on the Mac. The levels in `LEVEL` (`mac/voice.py`) bring every voice to about -16 LUFS; before, speech was about 8 dB too quiet. Try one: `voice.py --try vox-2 out.wav "text"` in `mac/`. Mistral's Voxtral 3.1 (21 December 2026) has a speaking model, but it is offered only through Mistral's servers, for $13 per million characters, so it is not in. An older Voxtral TTS can be downloaded, for non-commercial use only.

Fish Audio Drama 3 (`mlx-community/fish-audio-drama-3-4bit`, 23.8 GB on disk, checksums verified) on the Mac, through `mlx-audio`. It has no voice of its own: the three speakers follow short clips in `~/Library/Application Support/Cauta/voices`, which the model made itself, so no real person is copied. Not in git; without them the voice changes from sentence to sentence. Free for personal use, and commercially under $500k revenue.

The voice copies the *manner* of its clip, not only its sound. The first clips were flat readings, so it sounded robotic; the lively ones replaced them on 2026-12-22 and the old ones are in `voices/before/` (copy them back and restart the voice to undo).

The models write sounds and moods such as [breath], [sigh], [chuckle] or [curious]. The rule is `SPEAKING` in `core/backends/__init__.py`; `SOUNDS` and `MOODS` in `mac/voice.py` translate them. They are performed, not read out, and hidden in the page.

macOS puts an unused model to sleep, which once made the first sentence take 8.8 s. `stay_awake` prevents that for an hour after use, and opening the microphone wakes it.

The usual voice is `best` at the end of `mac/voice.py`. The small voices stay loaded together; Drama 3 is loaded alone.

Speech to text: NVIDIA Nemotron Speech Streaming EN 0.6B (int8, sherpa-onnx) writes the words while you speak. On the Mac, Qwen3-ASR 1.7B (Apache 2.0) reads the sentence again during the pause, with a short list of names from the memory; its text counts unless it differs too much, because in silence it recites the names. The Jetson has only the first one. Smart Turn v3.2 judges from the tone whether you have finished: 0.15 to 1 s of silence. CAM++ compares the voice with the owner's; it is a filter, not a lock. It writes "Cauta" wrongly, so `ears.py` corrects the usual mistakes at the start of a sentence.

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
| Last spoken word to finished text, on the Mac | middle 0.55 s, slowest tenth 1.4 s (92 computer-voice sentences; Jetson before: 0.9 to 1.1 s) |
| Word errors, 48 commands with names, four computer voices | fast model alone 11.8%, now 2.6%; with people talking behind 17.5%, now 5.6%. Some of the names were on the list, so expect less in real use |
| The careful reader's extra delay | none measured (0.53 s with and without) |
| Voice check, 24 people, 2 s of speech | misses the owner 1%, lets a stranger in 1.7% |
| Stopping an answer | 0.01 s |
| Summarising a short conversation | 0.5 s |
| Camera: photo 2560x1440 / closer look | 1.1 s / 2.1 s |
| Camera: photo when it was off | 0.6 s |
| Camera: 30 random turns | none missed, middle 1.1 s |
| Joystick: starts / stands still after letting go | about 0.4 s / 0.3 to 0.7 s |
| Spoken question: text sent to first sound | 1.5 s for a greeting, 2.3 to 3.0 s for others |
| A sentence it decides to ignore | 0.6 s |
| Voice after a quiet minute | 0.7 s |
| Greeting, first words | 0.6 s |
| Browser: open Wikipedia, click a link, read, answer | 5.2 s |
| Browser: open BBC News, read the headline | 4.6 s |
| Quick Mac command (open an app), no model | 0.1 s |
| Noting facts after a conversation (in the background) | 4.3 s |
| Voice: first sound, measured on the Pi | 0.31 to 0.75 s; 1.3 to 1.5 s for the first sentence of a newly chosen speaker |
| Voice: speed | 1.4 times real time, no gaps |
| Mac memory | voice 23 GB (25 GB at its peak), hearing 3.2 GB; 81% of 64 GB still free, nothing swapped |

## Privacy

- Photos are not saved by Cauta. A photo a model looks at goes to that company, and its program keeps a copy in `/home/cauta/.claude` or `.gemini`. The page always shows it too.
- In Smart listening a sentence near the microphone can go to Claude although it was not meant for Cauta. "After Cauta" prevents this.
- Models can use the camera only while answering a message. The live view stays between the Pi and the browser.
- The memory files are sent to whichever company's model answers. Facts are noted by Claude Haiku, which is told never to store passwords or codes.
- Sound from the microphone goes to the Pi and to the Mac or Jetson only. Only sentences really sent to Cauta are saved, on the Pi (switch in the sound menu). The last 90 s are held in memory, not on disk.
- When you switch between Claude and Gemini, the new one gets up to 6 recent questions and answers.
- Speech is made on the Mac and never sent to the cloud.

## Next

1. The author teaches Cauta their voice (sound menu, five sentences), then tune the waits and limits in `ears.py`.
2. Check "follow me" with a person in the picture.
3. The author compares the voices (sound menu) and picks one. Then delete the ones not wanted, after asking: Drama 3 alone is 24 GB.
4. Try it during a real call. A Google Meet call in Chrome cannot be told apart from Cauta in Chrome.
5. Encrypted nightly backup of the database, memory and voice clips (D-022), then the copy to Google Drive.
6. Measure, write `docs/L0.md`, tag `L0`. A full teaching recap for the author at the end.

## Undo

Each night's work is its own commit: `git revert <commit>`, then `./deploy.sh`. The older code ignores the new database columns. Single parts can be switched off in the page: voice, "Answer only after Cauta", recordings, "Ask me first".
