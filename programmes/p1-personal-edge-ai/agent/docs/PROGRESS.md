# Cauta: progress and handover

New session or another Claude account: read only this file, then continue. Details by topic (listening, control, screen, voice, lessons, measurements, privacy) are in `NOTES.md`; open it when a task touches one. Update it after every step.
Last updated: 2026-12-24

## State

| Part | State |
| --- | --- |
| Service on the Pi, page, storage, timing | Working |
| Password login | Working. The first password can be chosen only on the Pi's own screen |
| Claude (Haiku, Sonnet, Opus), web search | Working. In Auto, Sonnet (medium thinking) starts since 2026-12-23: its first words came as soon as Haiku's (1.1 against 1.4 s, but only 10 answers) and it understands better. It hands over to Opus when the *meaning* deserves it (`CHOOSING`, `think_deeper`). "Change your model to Opus" works by voice |
| Gemini (Helium, Hydrogen), web search | Working. Used when chosen, or when the message says "Gemini" |
| Camera: live view and photos in 4K (3840x2160, 30 a second), closer look at a part, any angle, zoom, click to turn | Working. 4K measured on 2026-12-22: 360 pictures in 12 s, the first 4 are empty and are thrown away. It sets automatic exposure, automatic white balance and neutral colours each time it switches on; another program had left it on manual |
| Camera steering by hand: joystick, arrow keys, click in the picture, hold to zoom | Working on the real camera through the page. 30 pictures a second while it turns |
| Claude and Gemini turn the camera and see through it | Tested on the Pi with a test picture |
| Camera follows a person ("track me") | Rule installed; switches on (0.8 s) and off (0.5 s) on the real camera. Following a person not seen yet |
| Natural voice | Working from the Pi to the Mac and back. The usual one is "Deep, studio" again since 2026-12-23, now about 176 words a minute (210 was too fast, 150 too slow), without stretching the sound (new recordings; the others are in `voices/before/fast` and `voices/before/slow`). The author's own voice ("My voice") can still be chosen. No acted sounds. Others can be chosen in the sound menu, with loudness and pace. See `NOTES.md` |
| Under every answer: Speak, Copy, Again (newest only), tokens and tokens a second | Working |
| Pi desktop: icons for Cauta and Switch user, top bar check at login | Installed. The check has not been through a real login yet |
| Memory: facts, current work, files, daily conversations, search | Working. Tested with real models: Claude learned a fact, Gemini knew it in a new conversation |
| Mac control: apps, sound, status, Shortcuts, AppleScript, and a real browser (open, search, read, scroll, click, type, play music) | Working, tested with real models. See `NOTES.md` |
| The whole Mac screen: see, click, drag, scroll, type, keys, in any app | Working through "Cauta Hands", tested with real windows and a real model. See `NOTES.md` |
| Commands on the Pi | Working, in a closed room (`core/shell.py`): it sees only the owner's files |
| **Cauta.app for the Mac** (`mac/app/`, packed as `dist/Cauta.dmg`, 20 MB) | Built on 2026-12-22. Menu bar, own glass window, a setup window that lists every permission and account, on and off in one switch. Tested: start, quit, crash, self-healing, a whole talk with the window closed. The author runs the copy in `dist/`; the .dmg of 2026-12-22 22:00 or later must be installed once. After that `./deploy.sh` gives it new Mac programs without a new build. See `NOTES.md` |
| Voice, hearing and Mac helper start at Mac login | Working (`com.cauta.voice`, `com.cauta.helper`, `com.cauta.ears`). When Cauta.app is switched on it takes over from them and removes them; `mac/start-at-login.sh` brings them back |
| Codex as a third brain | Not built. Needs the author's yes for a download on the Pi, then a `core/backends/codex.py`. Sign-in: `codex login --device-auth`, after switching device login on in ChatGPT's security settings |
| Talking to Cauta | Runs on the Mac first (`com.cauta.ears`), the Jetson is the reserve. Rehearsed with made-up voices: it learns the owner's voice, ignores others, stops when interrupted, pauses during a call. The author is trying it since 2026-12-22 |
| Voice window: always listening, ignores what is not meant for it | Working in rehearsal with computer voices, and 34 of 36 test sentences judged correctly by the real Haiku. Not yet tried with the author's voice. See `NOTES.md` |
| Wake on "Cauta" without a click; stop when talked over | Working in rehearsal with computer voices. Limits in `NOTES.md` |
| Look: green like the light of the G2 glasses, glass, one round font for everything, the name as a drawn wordmark (`brand/`). Green glow = on and at home, blue = cloud, amber = needs a yes | Working on the web page, the Pi and the iPhone, light and dark. The Mac app in this look is built in `dist/` but not installed |
| The owner's own Safari and Chrome: knows the tabs, scrolls, clicks, switches, closes. A tab that is not there is looked for in Cauta's own window. "Scroll down" and "next tab" need no model | Working, checked in the author's Chrome on 2026-12-22 |
| Everything opens in the owner's own Chrome profile (Settings, "You": name and profile, kept on the Pi only) | Working, checked in the real Chrome on 2026-12-22: new tab, play, a second video in the same tab, pause, next. The Profiles menu, for when no window of that profile is open, is not tested |
| Knows each tab: list by window and display goes along with every question (`now`, asked when the first word is heard) | Working. "Third tab" counts in the window in front |
| Personality: a friend who works beside you. Answers exactly what was said, reacts in real words, no acted sounds; the owner's name about one time in six | Working with the real Sonnet (14 questions, most of them the author's own from the night before). Not yet judged by the author |
| The app and every browser show the same: look, voice, loudness, pace, listening choices, and new messages | Working between two pages (`/page`, `/news`). Microphone and speaker stay per device |
| The webcam's microphone (it is plugged into the Pi): choose "Webcam (on the Pi)" as microphone, or say so. Sound goes from the Pi straight to the ears (`core/room.py`) | Working in tests, and the real microphone delivers steady sound. Not yet tried with the author's voice from across the room |
| The webcam's picture for Zoom and other Mac apps: OBS 33.0.3 (installed 2026-12-22 with Homebrew) shows `/camera/picture` and passes it on as "OBS Virtual Camera" | Working on 2026-12-22: approved, signed in, the real picture is in OBS and the virtual camera runs; macOS lists it for apps. Not yet seen in Zoom itself |
| The webcam lent to other Mac apps by itself: an app records from "BlackHole 16ch" and the Pi sends the microphone; an app opens "OBS Virtual Camera" and OBS starts hidden, closes 90 s after the call (`mac/webcam.py`, `lend_webcam` in `core/app.py`, switch in the sound menu, setting `lend`) | Written and unit-tested on 2026-12-22; the sound path into BlackHole works on the Mac. Deployed at 22:25. The real microphone reaches BlackHole (40 of 40 pieces). On 2026-12-22 at 22:45 a real app opened the camera and OBS started by itself, but without its camera; since 22:49 it comes on too (6 s). The picture works in FaceTime and in WhatsApp Web (Chrome). Microphone: since 23:15 it is on the channels apps listen to (before, only on the third), measured with real sound at -20 to -30 dB; confirmed in a call, but with an echo. So a call now uses the close-up mode (installed 2026-12-22; seen on the real camera: back to the whole room within seconds after BlackHole was let go); the other person in the call confirmed that close-up sounds better |
| Two displays: move, resize and zoom windows, drop files across displays | Working, checked on the author's real displays on 2026-12-22 |
| Answers as cards, numbered sources, tables, Copy on code, jump to the newest | Working, light, dark and phone size |
| Pages reload themselves after an update | Working |
| Light and dark look | Working, follows the Mac unless chosen (button at the top, or Settings) |
| Conversations: list, search, rename, switch, continue; above 40,000 tokens they are summarised in a quiet moment. Each has a short summary, shown in the list and given to a model that joins late | Working, tested with real models |
| Voice clips of what the author said to Cauta | Saved on the Pi. "Delete that recording" removes the newest. The copy to Google Drive is not set up: it needs the author's sign-in |
| Reminders and timers, also repeating | Working. Simple ones need no model (4 ms). Shown on open pages and as a Mac notification; missed ones are shown later |
| **iPhone app** (`phone/`, native, Swift) | Runs in the simulator (iPhone 18 Pro Max) since 2026-12-23 and was tried there with real ears: talk, "stop", "bye", name, Dynamic Island, locked phone, live camera, chats, charts, long talks. Installed on the author's iPhone 14 Pro (iOS 27.2.1) on 2026-12-23 with a free account; signed in; microphone, voice, waiting for the name and the background were measured there and work. The author talks with it there. The new look (side panel, bubbles, times, haptics, own light, memory and settings pages) is installed there since 2026-12-23, until 2026-12-30 (free account). Not installed yet: the darker green panel, and the normal pace for the voice. Ask, then `phone/install.sh`. The glasses page opens in the Even app. See "The iPhone app" in `NOTES.md` |
| **Glasses** (`core/web/glasses/`, `glasses/`): Even Realities G2 with the ring R1, as a home: clock, menu, answers, eyes, ways, long talks, light, music | Works with Even's real kit (SDK 0.0.16, taken from the author's older glasses app) over a pretend Even app, 2026-12-23. 0.4.0 is at Even since 2026-12-23 as a private beta, the author is its only tester: accept the invitation email, then Even app > Me > Beta tester > Cauta > Install. 0.4.0: the ring moves on the start page, the menu stands still, and it listens on after every answer until a press or "that's all". Not yet seen on the real glasses. See "Glasses" in `NOTES.md` 0.4.1 (2026-12-23, after the author's first tries): the menu's words stand still, a start page with Delhi's time, both batteries and a line for the day, a faster ring, the picture straight from the Even app, a patient search for the place, and who speaks is told by the glasses. The author tried 0.4.1 on the real glasses: laggy, no iPhone battery, and the iPhone did not list Cauta over Bluetooth. 0.4.2 answers that: one page for talk, menu and answers, cards as text, a ring that leaves the line free, the battery asked when the iPhone app opens, a music screen, and another Bluetooth sign. The author then said it does not hear them: 0.4.3 keeps the microphone on through a talk, starts it again when no sound comes, and says so if that fails; `~/.local/share/cauta/glasses.log` on the Pi tells how each listening went. Not yet tried by the author |
| **Media keys of the iPhone** (`core/remote.py`, `core/bluetooth.py`): play, pause, next, louder for whatever plays there, in Safari or any app, from the glasses, by voice or on the page | Live on the Pi since 2026-12-23. Rehearsed on the Pi with a pretend iPhone (pause in 0.08 s); the author's iPhone did not list it, so the sign now asks for Apple's notification service (which is never read); a real iPhone has not been paired yet: Settings > Your iPhone's music > Connect my iPhone. Reaches as far as the Pi's Bluetooth. See `NOTES.md` |
| **Cauta's own computer** (`room/`, `mac/room.py`, `core/worker.py`): a sealed Debian machine on the Mac where a second mind does longer jobs in the background | Working since 2026-12-24. Details in `NOTES.md`, decision D-024 |
| **Voice test** (`core/voicetest.py`, sound menu, “Test how well you hear me”) | Built and tested with computer voices; the author does it on the morning of 2026-12-24 |
| **Cauta Ear** (`../wear/ear/`): reSpeaker Flex XVF3800 linear with XIAO ESP32S3 as a paired Bluetooth microphone for the iPhone app | Written on 2026-12-23 before the board was connected. It builds; packing, unpacking, lost packets, saving in a quiet room and the change between the two microphones are tested on the Mac with the real ears. **On the real board since 2026-12-24:** the program is on it, the microphone chip answers (1.0.0, already with the I2S program), the clock runs at 48,000, the level is good without extra gain, and the hearing read a spoken sentence from its recording. It is paired with the iPhone. Without its antenna it dropped every few seconds (-83 to -89, reason 0x08); with it, 50 seconds of sound without a break and nothing lost. Since 2026-12-24 the app listens for “Hey Cauta” as soon as it is open, End goes back to waiting instead of switching the microphone off, and a level row shows how loud you arrive and through which microphone (iPhone or Cauta Ear). Checked in the simulator with the real hearing, installed on the iPhone. On the real phone the name first failed: the Pi refused a waiting phone while the Mac app was listening. Fixed: both may wait, and the first to hear a sentence answers it. “Cauta” alone now shows “Yes? I'm listening.”, with a buzz and a louder sound. The Mac app heard you only through the webcam behind you: in a test with 5 voices the name woke it 13 of 25 times, close to a microphone 25 of 25. So the Mac now listens through the Cauta Ear on its USB cable (`mac/ear.py`), and through the webcam while the board is away. Checked live on both. From the bed the author then got no answer (2026-12-24, 02:27), for three reasons, all fixed: after a restart the Mac app kept the Jetson's weaker hearing; if no hearing was ready at that moment, it stopped listening for good; and a short “Hey Cauta” from far away was written as “Hey” or “Good day”. Now a short sentence gets a second look: 29 of 30 calls from bed distance instead of 13, with 1 of 80 ordinary sentences waking it by mistake (computer voices). “Cauta” alone stays weaker: 20 of 30. Not yet tried with the author's voice. **Not yet:** talking through it. |
| **Your devices** (`core/devices.py`, `/devices`): batteries of glasses and iPhone, how long the glasses last, ear, Mac, Pi | On the page (start page and Settings) and in the iPhone app since 2026-12-23. Models can ask for it (`devices`). Cauta says once when the glasses fall to 20% |
| Glasses 0.4.4 and their battery | The author has it since 2026-12-23, 15:41. A press while you talk means "done". Battery notes are in `glasses-battery.log` on the Pi. 58% at 15:27 after wearing them since 10:30, so 8 to 9% an hour |
| Memory rules | Since 2026-12-23: only what is still true in three months, no repeats, at most three open things in `now.md`, files found by how many words fit. `me.md` was rewritten from the author's own papers; the old one is in `.old/` |
| **Long talks** (`core/talks.py`): who said what, translated into English, with sound, date and time, in `~/Cauta/Talks` on the Mac. Works without a network and sends later | Working from the iPhone app (simulator) and the stand-in glasses, with a made-up meeting in three languages. See `NOTES.md` |
| Charts, key figures, steps and tables inside answers, sources as cards, suggestions for the next question | Working on the web page and the iPhone. The real Sonnet uses them by itself (2026-12-23) |
| Diary, habits, reminders from what was said | Working on the Pi. Setting `diary` is `shared` and the Drive copy is on, both at the author's wish (2026-12-23) |
| Backup | Every day a copy of the database on the Pi (14 kept); memory, diary and conversations also in Google Drive, folder `Cauta` (`core/backup.py`). Not encrypted, and voice clips are not in it (D-022 still open) |
| Phone and Mac together | Only one device listens and answers at a time (`take_floor` in `core/app.py`) |
| Jetsons | `cauta@jetson` runs the ears (`jetson/`), at every start. `pjetson@jetson2` is free. Both: Orin Nano Super, 8 GB, JetPack 6.2 |
| New look: glass, menus, Live panel, moving ring, microphone and speaker choice | Working on the Mac and phone size, renewed in the night of 2026-12-23. Not yet seen on the Pi's own screen |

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
| Conversations, settings, password fingerprint, private sockets | `/home/cauta/.local/share/cauta/`, daily copies in `backup/` there |
| Memory: `me.md`, `now.md`, `files/`, `days/`, `diary/`, older versions in `.old/` | `/home/cauta/.local/share/cauta/memory/`, also in the page under Memory |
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
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer xcodebuild -project phone/Cauta.xcodeproj -scheme Cauta -destination "generic/platform=iOS" CODE_SIGNING_ALLOWED=NO build   # does the iPhone app compile
mac/app/build.sh dmg                       # build dist/Cauta.dmg (without `dmg` also dist/Cauta.app; not while that one runs)
open -a OBS                              # only to look at it: Cauta starts and closes OBS itself when an app needs the camera
mac/programs.sh                            # give the installed app new Mac programs (deploy.sh does this too)
ssh cauta@rasp5 'cd cauta && .venv/bin/python -m core.check'            # what is ready: service, accounts, camera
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

## Moving to another Claude account

1. **On the Mac:** sign in to Claude Code with the new account, open this folder and say "Read docs/PROGRESS.md and continue".
2. **On the Pi:** run the Claude account command above, then press New conversation. Saved messages stay.

The code comes from GitHub. Not on GitHub: the Pi's database, the logins, and the downloaded voice.

## Next

**2026-12-24, pendant plan:** draft in `../wear/PENDANT.md` (necklace: pendant in front, battery at the back, bone pad and murmur sensor behind one ear, Bluetooth to the iPhone). Waits for the author's choice between one necklace and two separate pieces; then N1.

**2026-12-24, 03:30, Cauta's own computer and a voice test (on the Pi and the Mac):**
- Say or write a longer job; Cauta gives it to its own computer (`own_computer`), you go on talking, and the result comes into the chat with a message. Panel: “Computer” in the side panel (its live screen, jobs, stop, answers, what it has learned, back to a copy).
- **First to do with the author:** the voice test, two minutes at the Mac. Its result is `recordings/tests/<time>/result.json` on the Pi, with the sounds. Read it before changing the hearing again.
- **Not done:** the panel in the iPhone app (results do arrive in its chat); accounts of its own (the author makes them); a stronger wall for paying and posting than having no accounts and its instructions; the 30-task measurement of D-024; the pendant (plan in `NOTES.md`).

**2026-12-24, 02:55, after the author's words "not fluent, not smooth, sometimes iPhone, sometimes Mac" (on the Pi and the Mac; the iPhone app did not change; tested by programs, not yet by the author):**
- **One device answers:** while Cauta on the Mac listens, a phone that only waits for its name leaves the call to the Mac. If the Mac heard nothing within 0.6 s, the phone wakes (`is_for_the_mac()` in `core/app.py`). A talk started on the phone with the ring stays there.
- **Long chats get shorter at last:** `--disable-slash-commands` had also switched off `/compact`, so this never worked, and the stand-in for the tests hid it. The author's chat went from 89,000 to 12,000 tokens. A question that comes meanwhile goes first. Not measured yet: how much sooner the first words come after a long pause (it was 6.1 s once, after 2.5 h).
- **Accent:** Cauta learns the author's voice through the Cauta Ear by itself (`voice-print-ear.json`), because matches there were only just good enough (0.29 to 0.36, the limit is 0.3). "Takeout" counts as its name when said alone or after "hey".
- **Time and date** are answered by the Pi without a model. The voice stays loaded for an hour instead of 5 minutes (loading takes 3 to 6 s).
- **Open:** the iPhone's battery use while waiting is not measured; the app's settings show it after half an hour unplugged.

**2026-12-24, 00:30:** the author's three Philips WiZ lamps work in Cauta (`core/lamps.py`): all or one by name, brightness, any colour, warm to cold, 33 WiZ scenes (fireplace, candlelight, party...) with speed, and 20 looks of Cauta's own over all lamps, made for where the author's lamps stand: one up to the ceiling, one behind the desk in a shade, one close to the desk. By voice, in the web page's Light menu, in the iPhone app (installed) and for the models. The colours were measured with the room camera on 2026-12-24 (14 against a screen, then all 20 looks from two sides), so Cauta's green is green. All scenes were tried on the real lamps: 0.1 to 0.2 s each. Glasses 0.4.6 has a Scenes menu: in the private beta since 2026-12-24, tried with the stand-in only; the author must install it in the Even app. Not built: lamps at a set time (a wake-up light). `test_steering_like_a_joystick` fails on the Mac when it is very busy (it needs exact timing) and passes on the Pi.

**2026-12-23, 22:45:** in the iPhone's camera a tap on a thing or a label gives an answer. Cauta's voice is now an Indian woman with hmm, umm and feelings (`natural-vox-5`), the author's choice of four; the other three are gone. Her recording exists only on the Mac (`voices/vox-5*.wav`): copy it when moving to another Mac.

**2026-12-23, 22:10, after a day of real use (logs read, fixed, on the Pi, the Mac and the iPhone; glasses 0.4.5 is in the beta and must be installed in the Even app):** chats switch at once, no more answers to a phone call, camera answers stay, the Mac does not answer the iPhone's voice, glasses spare battery and note why they closed. Not yet seen in real use: a real call, the new camera card on the real iPhone, 0.4.5 on the real glasses. Unknown: why the plugin closed at 18:39 and what showed "no internet connection" (no such words in Cauta).

**2026-12-23, night (the author slept; all of this is installed on the Pi, the Mac and the Jetson, tested by programs, not yet in the real room):**
- **The loop is gone.** Cauta heard its own copy of the author's voice as commands. Now it takes its own sound out of the microphone (`jetson/echo.py`), and while it speaks only "stop / wait / pause", its name, or somebody clearly talking over it count. Rehearsed through the whole chain with a pretend room: 8 of 8 interruptions caught after about 0.6 s, none by itself in 105 s. **First thing to try with the author:** interrupt it in the real room.
- **Feelings in the author's own voice** (happy, gentle, serious, surprised): the real recording first, then the feeling. The first sound now comes after 0.35 s (plain) or 0.45 s (with a feeling).
- **New look and phone version:** start page with weather, light, next reminder and diary; answers appear evenly at 60 pictures a second; windows rise from below on a phone. The look before it: `git tag look-before-2026-12-23`. To go back: `git checkout look-before-2026-12-23 -- core/web` and `./deploy.sh`. The weather needs "Your town" in Settings.
- **Diary** (`core/diary.py`, `mac/diary.py`): which app is in front, and in Chrome the page, site and search words (never private windows), every 20 s; a page for each day in Memory, and "What I've learned about your days" from the last week.
- **Reminders from talks** (`core/keeper.py`, setting `nudge`): "I must send the form before Friday" becomes a reminder by itself, two at most for each talk.
- **iPhone app** with talking while locked, live camera, lock screen and reminders; the Pi can use the phone through the tool `iphone` (`core/phone.py`).

- **A restart of the service** takes 4 instead of 14 seconds: lines that never end are closed first (`lasting` in `core/app.py`).
- **Not tried yet:** everything on a real iPhone, real glasses and in a real room; talks longer than 2 minutes; charts and research in the author's own conversation.

**2026-12-23, late morning, built and tested here, not deployed (needs the author's yes, pictures were sent):** the web page and with it the Mac app get the iPhone's look (side panel with tiles and chats, bubbles, times, darker green side and icons), the media keys of the iPhone, a few more tones for the voice. `./deploy.sh` puts all of it live. To go back: `git revert` that commit.

**Needs the author, in this order:**
1. iPhone app: Xcode > Settings > Accounts (Apple ID), the team number and `CAUTA_PI` into `phone/Local.xcconfig` (not in git; done on this Mac), iPhone by cable, Developer Mode on, `phone/install.sh`. Free: 7 days for each installation. Developer Program: 99 dollars a year. No https needed.
   Glasses: next versions with a higher `version` in `glasses/app.json`, `glasses/pack.sh`, `evenhub upload`, `evenhub promote <version> --to beta`. Steps in `glasses/README.md`. No https needed: the author's older app already works over plain http through Tailscale.
   Mac app in the green look: a yes for replacing the installed one (macOS then asks for the microphone again).
2. Try interrupting in the real room; record the voice again with `docs/VOICE-RECORDING.md`.
3. "Your town" in Settings for the weather.
4. ReSpeaker with XIAO: plug it into the Pi, make it the one microphone (`core/room.py`), teach the voice again through it.
5. Mail for the diary: which account (sign-in by the author, reading only).
6. Try the friends' faces with a real person: live camera, "Who's this?".
7. GitHub is up to date (2026-12-23), D-022 and D-023 included. Check every outgoing commit before the next push.
8. Only for the web page's microphone on the iPhone: https with `sudo tailscale serve --bg http://<the Pi's Tailscale address>:8420`. The Pi's name then appears in public certificate lists.

**The clone** (habits, style, voice, face, calls): the plan is in `CLONE.md`.

**2026-12-23, 01:55:** deep voice, buddy personality, live weather (`core/weather.py`), "okay" and "bye" (all in `NOTES.md`, Voice). Installed. Then, at the author's wish, the copy of their own voice became the usual voice ("My voice"), with protection against taking itself for the owner. To try in a real talk: interrupting it, and a spoken yes.

**2026-12-23, 01:25:** wake word, side menu and ⌘Q.
- Wake word (installed): the voice check knew only the practice sentences and refused 46% of the owner's own 1-second clips. Now `voice-print-used.json` on the Pi, made from 104 recordings and growing by itself, brings that to 5%. The name also counts at the end and in the middle of a sentence, in more spellings (`KIN`, `CALLS`, `AFTER_PAUSE` in `jetson/ears.py`). Computer voices: at the end 14 of 16 (was 1), in the middle 15 of 24 (was 2), at the start 50 of 64 (was 45). The author confirmed it by speaking.
- Page: a redesign (full-height side menu, smaller text, no boxes) was tried and taken back the same night. The author finds it too small and prefers the floating menu with big icons, text and buttons. Keep that size; improve it only in small steps and show a picture first.
- Mac app: ⌘Q only closes the window and Cauta goes on listening; "Quit Completely" really ends it. Installed 2026-12-23 as 202612230123 and tried: asked to quit, the window closes and all programs keep running. Every new build has a new signature, so macOS wants the microphone (and Safari, Chrome, Finder) allowed again; allowed by the author at 01:28. With the window closed the webcam's microphone went on recording and the author's voice was recognised 5 times out of 5 (0.43 to 0.67). The author confirmed that "Hey Cauta" wakes it with the window closed.

**Installed 2026-12-22, 23:41:** `Cauta.app` 202612222340 makes the window easy to drag (top edge, header and menu). Measured in hidden test windows; not dragged by hand yet.

**2026-12-23:** Cauta went on listening during WhatsApp Web calls, because only call apps counted; a page that records counts now (installed, not yet seen in the running app). The author closed or lost Cauta.app at about 23:50 and waits for a ReSpeaker (exact model unknown): plug it into the Pi, make it the one microphone (`core/room.py`), leave the EMEET as a camera only. Hindi and mixed Hindi-English become English (installed, tested with computer voices, the author's own voice not yet); Punjabi is open. See NOTES. Bulb: works on the real one since 2026-12-23 ("light off", "dim the light to 30%", "make the light blue"), 0.1 to 0.7 s, and Cauta checks that it really changed. Free wishes ("make my room cosy", "too bright in here") work through the tool `light`, about 2 s with Haiku. The page has a Light button in the menu: on/off, brightness, 12 colours. New key after adding the bulb to Smart Life again: `ssh -t cauta@rasp5 'cd cauta && .venv/bin/python -m core.bulb'`.

**First (2026-12-22, 22:40):** the new `Cauta.app` is installed and takes new programs by itself. The author teaches their voice through the webcam (sound menu), tries it from across the room, and tests a call in Zoom, or WhatsApp Web in Chrome (BlackHole 16ch + OBS Virtual Camera).

The webcam's microphone was in its noise cancelling mode, which cuts far voices. It is now "The whole room" (`reach`, sound menu; `Gimbal.hear`). It has its own voice print (`voice-print-room.json`); through it the author matched the first print only 0.27 to 0.42, and 0.40 is needed. Range not measured yet.

**Watch:** at about 22:18 the Pi still answered ping, but SSH was reset and `/login` gave 500, until a restart. Cause unknown: Raspberry Pi OS keeps its log only in memory (`40-rpi-volatile-storage.conf`), so it was lost. After the restart: 5 A supply, not throttled, 48 C, no disk errors, database intact. If it comes back, keep the log on disk first (`Storage=persistent`, needs sudo and the author's yes).

0. The author quits Cauta, installs the new `dist/Cauta.dmg` into Applications and opens that one. Until then the open app runs older Mac programs (the Pi copes with both). Then, with their yes: a signing certificate made on this Mac (without it macOS asks for the microphone and automation again after every new build), Codex, and an app for the Pi. The real pinch waits for a new build of Cauta Hands.
1. The author teaches Cauta their voice (sound menu, five sentences), then tune the waits and limits in `ears.py`.
2. Check "follow me" with a person in the picture.
3. The author compares the voices (sound menu) and picks one. Then delete the ones not wanted, after asking: Drama 3 alone is 24 GB.
4. Try it during a real call. A Google Meet call in Chrome cannot be told apart from Cauta in Chrome.
5. Encrypted nightly backup of the database, memory and voice clips (D-022), then the copy to Google Drive.
6. Measure, write `docs/L0.md`, tag `L0`. A full teaching recap for the author at the end.

## Undo

Each night's work is its own commit: `git revert <commit>`, then `./deploy.sh`. The older code ignores the new database columns. Single parts can be switched off in the page: voice, "Answer only after Cauta", recordings, "Ask me first".
