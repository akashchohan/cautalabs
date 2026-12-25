# Cauta: progress and handover

New session or another Claude account: read only this file, then continue. Details by topic (listening, control, screen, voice, lessons, measurements, privacy) are in `NOTES.md`; open it when a task touches one. Update it after every step.
Last updated: 2026-12-25

## Newest (2026-12-25, 16:50): the voice stopped in the middle of sentences

- **Cause:** Cauta's own window. Its drifting fog, shine and ring made macOS redraw the 49" screen all the time: 41 to 47% of the graphics chip with the window shown, 11% with it hidden. The studio voices then made 0.6 to 1.1 s of speech a second, so the sound ran out. On top, the second piece of sound was too big and came too late.
- **Fix:** the background moves only while the page is used and Cauta has nothing to do (`settleDown` in `app.js`, `body.still`); the ring draws 30 pictures a second, 10 after 20 s without use. The first pieces of sound are smaller (`Vox.PIECES`), and `Reserve` (`mac/acting.py`) holds the beginning back as long as the last sentences say is needed.
- **Measured** with the window shown: 1.25 to 1.32 times real time, no silence in four long answers (before: 1 or 2 in each), first sound after 1.1 to 1.2 s (0.6 to 0.8 before). Made silently; not yet heard by the author.
- Tried without gain: preparing the next step early, compiled steps, a higher priority.

## Before (2026-12-25, 14:05): an alarm at 8:00 with a rising song, and "Where you left off"

- **Every day at 8:00** (a reminder on the Pi, `does = {"bright": 60, "song": "", "loud": 45}`): the screens come on at 60%, a note shows the weather and the day, and a song starts at 30% (the owner found less too low to wake up) and rises over 4 minutes to 45% (`mac/alarm.py`). By voice: “wake me at 7 with my music” (tool `mac_screens`, `song`, `loud`, at most 60). Any word about the sound, or a hand on the volume, stops the rising.
- **Which song:** one of the last 40 that were asked for (`songs.json`, only on the Mac), not the same twice in a row, then the owner's own YouTube mix (`list=RDMM`) in their own Chrome.
- **It tries four times**, ten seconds apart, if the Mac's line is gone. Misses are in the Pi's log ("The morning on the Mac").
- **Start page:** “Where you left off”: current work (`now.md`), the last three steps of the project (git on the Mac) and the pages open longest on the last day. The alarm opens Cauta there. It opens **no tabs**: the owner leaves their windows open and wants that only when they say so.
- **The owner set the lock to 8 hours** after the screen goes dark, so in the morning no password is asked. Still none is stored or typed.
- **Faults found:** “open” with two or more words crashed from 13:43 to 13:54 (`use_mac` read the second word as a brightness). Notes from Cauta never showed on the Mac: `words` is a reserved name in AppleScript now. The quick test script of the session had left out `tests.test_core` since 2026-12-24, 23:06; always run it too: `uv run python -m unittest tests.test_core` (76 tests).
- **Tested** once on the real Mac, unlocked, then still from 6 to 20%: screens 0.1 s, song after 4.7 s, rising, stopped by hand. **Not tested:** behind the lock, the whole way to 45%, and a real morning.
- An entry written into the Pi's database by hand is seen only after a restart of the service.

## 2026-12-25, 13:45: the screens wake by themselves, and the ears know the owner's accent

- **Screens** (`mac/displays.py`): “good morning”, “wake my Mac”, “turn off the screens”, “brightness 40”, “make the screen darker”, without a model. At a set time: “wake my Mac at 7:30 every day at 60 percent” (tool `mac_screens`, kept as a reminder with `does = 'wake 60'`). The screens come on, a note shows the weather and today's reminders, and on an unlocked Mac Cauta opens. Tested for real with a one-time wake-up: 2.4 s. An outside screen is set over its own cable (DDC); the HP only sends empty replies, on or off, so it goes through BetterDisplay (already on this Mac), and nobody can check from here whether it really changed. **No time is set yet.**
- **It never unlocks the Mac.** No password is stored or typed, on purpose. The owner can choose in System Settings, Lock Screen, how long after the screen goes dark the password is asked (now: at once), or use an Apple Watch.
- **Accent:** Settings > You > “Your accent” (setting `accent`) goes to the careful reader as a hint. 52 real sentences: 12.4% of the words wrong before, 9.7% with it; the wording matters. Its name was still never heard where nobody said it (0 of 166).
- **Tried and left out:** the recogniser of macOS for the same accent (17.1% wrong; as a second opinion it did not help Claude: 10.6 and 14.2% with one, 12.6 and 15.3% with two). Letting the reader choose the language itself was worse too (16 to 18%).
- **Next step for hearing:** the owner reads about ten minutes of known sentences and song names, so errors can be measured exactly and the reader can be trained on that voice.

## 2026-12-24, 23:30: it did not hear the author, was slow, and the iPhone app stayed awake

- **iPhone: closed means closed.** The app no longer waits for its name by default. Microphone, line to the Pi, Bluetooth and background work are off unless the app is open or a live talk (or long recording) goes on; a talk goes on with the phone locked and ends after a quiet minute. Settings > “Listen in the background” brings the old way back (new key `background`, so the old choice does not count). Found on the way: the old sound engine took the sound back after `stop()`, and the ring kept drawing in the pocket; both fixed (`Sound.halt`, `SleepyView`). Installed at 23:20, valid until 2026-12-30 09:17 UTC. **Not measured on the real iPhone:** the battery itself (iOS Settings > Battery).
- **Your voice:** 0.25 to 0.9 alike, and the limit was 0.30. In a talk that goes on (30 s after a sure sentence, no music on the Mac) 0.20 is enough (`Listener._limit`). A yes to something risky still needs 0.30.
- **Hindi:** macOS puts its translator away after a rest (1.6 s to come back). It is fetched when speech begins (then 0.3 s), and nothing waits longer than 1.5 s for it.
- **Small orders without a model:** “scroll”, “scroll more”, “a little”, “volume thirty to forty”, “previous song”, two at once with “and”. They took Claude 4 to 12 s. No next song, or no such tab: then a model gets it.
- **Volume:** 2.3 to 3.8 s before, 11 ms now (`sound.volume` asks the Mac directly instead of five AppleScripts).
- **Names:** the ears also expect words of the last orders, codes such as E14, the town, and names in open tabs. “Argus” finds the Argos tab.
- **Open:** the author must try all this by voice. 22:04 to 22:42 the Mac's line was open but no sentence was logged; now “No words in … s” is written, so next time it is clear whether the room was quiet.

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
| Page repairs itself after a broken line | Fixed on 2026-12-24. An update restarted the Mac's line to the Pi while Cauta.app was loading the new page: it had the page but no style file, so the window was grey with black shapes, and stayed so. Now `index.html` (`missing()`) waits for the line and loads again. Reproduced and tested in Safari's engine with a line that breaks. By hand: Window menu, Load Again (Cmd+R). A second repair in `mac/app/Page.swift` (the page itself fails to load) is only in the new `dist/Cauta.dmg`, not installed |
| Cauta's computer: clear buttons | Fixed on 2026-12-24. “Start” in its window only sent a typed job and did nothing with an empty box, so the computer seemed not to start. Now: “Start the computer”, and “Do it” for a job; “Do it” with an empty box also starts the computer. The progress and a failure stay readable. Clicked in Safari's engine against a stand-in; the computer itself starts in 5 s |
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
| **Pendant** (`../wear/pendant/`, `core/pendant.py`, `mac/pendant.py`, `phone/Cauta/Pendant.swift`): the round Waveshare screen as Cauta's face: clock, today, light, music, job, recording to its card, devices, talk by holding, answers, Yes and No | Written on 2026-12-24, **not yet on the real board**. It builds (1.0 of 3 MB). Tested on the Mac: the same screens and line as a pretend pendant, through the real `mac/pendant.py`, with real speech recognition: words 0.5 s after the finger is lifted. The Pi and the Mac have their part; the iPhone's part builds but must be installed (`phone/install.sh`). Start: `../wear/pendant/Start the pendant.command`, then plug it in. First thing to look at on the board: picture, touch and the lines of `try_board.py` |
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

**2026-12-24, 19:25, "play one song" with the Mac locked:** `mac_play` drove the owner's Chrome with the cursor, and macOS allows no cursor and no look at the screen behind the lock. The first answer (Brave inside Cauta's own computer, 19:04) went silent: **YouTube stops after about one minute in every window of Cauta's own**, with "Something went wrong". Measured the same in Brave and Chromium in that computer, in Brave on the Mac and in YouTube's official embedded player, so it is neither the advert blocker nor the speakers: nobody is signed in there. Not worked around, on purpose. The first tests only watched the first seconds: **watch a song for more than a minute before saying that it plays.** Now:
- **Songs always play in the owner's own Chrome**, signed in as them. Locked: `Screen._play_unseen` opens the address in a tab (macOS allows that behind the lock) and says "Playing" only once the Mac really hears it. Sound measured without a break past the first minute. 4 s to the start. Adverts come as in their Chrome.
- **Pause and go on while locked** (`media_unseen`): pause leaves the song's page, going on opens it again at the same second (measured: silent within 3 s, 7 s to go on). There is no "next" while locked. YouTube goes on to another song by itself.
- **Reserve** when Chrome is closed or stays silent: `mac/music.py`, that is Brave in Cauta's own computer (`room/music.py`, `room/brave.sh`, 151 MB, a loudspeaker but no microphone), then Cauta's window on the Mac. Only about a minute; Cauta says so.
- **Other sources looked at:** JioSaavn has that song only for paying members; SoundCloud's robots.txt keeps AI helpers out. A paid service (Spotify, Apple Music) would be the clean way to music without adverts and without Chrome.

**2026-12-24, 20:50, the Energizer bulb beside the WiZ lamps, and any question to the camera:**
- **Energizer:** the first (Tuya) bulb is one more lamp in Light, last in the row (`_ask_old` in `core/lamps.py`): on, brightness, all colours and whites, also by name ("Energizer blue"). A scene is its first colour, held still. It is there because `bulbs.json` with its key is still on the Pi. Off at the wall, it is left out quietly, and looked for in the whole home at most once a minute, in the background. **Tried on the real bulb at 21:00:** all colours, whites, brightness, off and on, in 0.1 to 0.9 s. After a change of colour it says the old one for a moment (12 of 24 times), so `_check` in `core/bulb.py` waits until it says the new one (0 of 24). To take it out: delete `bulbs.json` and its row in `lamps.json`.
- **Camera on the iPhone:** a box "Ask or say anything" and one row of quick questions. The author's own last four stay there (hold one to remove it). The picture is the one from when typing began; a tap on a thing while typing means that thing.
- **Camera on the web page:** the same box and buttons. `see: "room"` sends the room camera's picture along.

**2026-12-24, 20:10, a Hindi song title became an order:** the author asked four times for "Tum Nazar Mein Raho". The careful reader heard the Hindi rightly, but the ears pass on only its English translation, "stay in view", so Cauta moved the window, opened the camera and tried full screen. Now the ears send the original words along (`native` in `jetson/ears.py`), and the model gets them in a note (`native_note` in `core/app.py`). The chat still shows English only. Tried with the author's four sentences on Sonnet: all four lead to playing it (none before); "light off" and "a little softer" in Hindi still do what they should. **The author tried it live: the right song plays.** The pendant and the glasses should get it too, not tried.
- **"Next song" on a single video** found no next button and the model guessed another singer. `mac/helper.py` now tells it to stay close to what was on. The button itself is not looked into yet.
- **Volume over a song works with the author's own voice** (19:55, 20:02, 20:03).

**2026-12-24, 19:45, "Cauta does not listen" over a song:** the singer mixes with the owner's voice, so it counted as "someone else", and because a singer never pauses the careful reader never got a turn. At the real microphone the song is as loud as the voice or louder. Now, in three steps:
- **Orders for the music count whoever says them** (`ORDERS` in `jetson/ears.py`: volume up or down, pause the song, next song; short ones like "turn it down" only right after "Cauta"). "Volume down", "a little lower", "louder" need no model (`SOFTER` in `core/router.py`, steps of 15).
- **While something plays on this Mac, the careful reader looks at the last 4 s every second** (`_over_a_song`, 0.25 s a look). Never give it the orders as a hint: it then recites them.
- **The song is taken out of the microphone** (`jetson/tune.py`, `Song` in `ears.py`). The small app `mac/song` ("Cauta Song", built once by hand with `mac/song/build.sh`) hands over what Chrome, Brave, Spotify, Music, VLC, QuickTime and Cauta's own computer play, only while something plays, only to the ears, never stored. The author agreed. **macOS asks once; until "Allow" is pressed this step does nothing.**
- **Allowed by the author at 19:41. Measured in the real room (19:55):** the Cauta Ear has two sides. The left one, used until now, cleans the sound by itself all the time, so only 1 to 4 dB of the song could be taken out. The right one is plainer: 17.7 dB in one reading of 8 seconds. **In use the log says anything from 1 to 23 dB**, so do not count on it. So `mac/ear.py` asks the board for the right side, 8 times louder, while a browser or player makes sound (`WITH_MUSIC`), and goes back to automatic afterwards. The microphone waits 0.15 s, because the song's sound may arrive here later than it is heard (`HOLD`).
- **Orders said aloud by a computer voice over the song, through the Mac's own speakers:** 7 of 10 changed the volume, in 2 to 4 s. In a simulated room: equally loud 14 of 15 (7 before), 6 dB softer than the song 8 of 8. No wrong order in 40 s of the song alone. Not yet tried by the author.
- **Not done:** whole questions over a song (only the orders and the name count when the voice does not fit), the webcam and the iPhone as the microphone, stereo (the song is taken as one channel).

**2026-12-24, 17:30, "sometimes I can't hear Cauta on the iPhone":** four causes, found in the logs and by running the old and the new app side by side in two simulators.
- **The iPhone threw the answer away.** After waiting for the name, iOS stops the sound once when echo removal comes on; everything handed over by then was lost (old app: 0 of 6 s heard). `Sound.swift` now keeps each piece until it was heard and plays it again.
- **The voice was not ready.** Only speaker 1 was warmed up, and a missing feeling was recorded in the middle of an answer (25 s). Now the chosen speaker wakes when the iPhone app opens, a talk begins or the voice is changed; feelings are only made with `voice.py --moods <speaker>`. First words after waking: 0.4 to 0.5 s.
- **Another voice in the room ended the answer** although it was not for Cauta. The iPhone now goes on with the sentence it was cut off in (`hold`, `goOn` in `Cauta.swift`), at most three times. The web page and the Mac app do not do this yet.
- **No voice from the Mac** (asleep, away): after 7 s the iPhone speaks with its own voice (`OwnVoice.swift`).
- **On the author's iPhone since 18:37** (runs until 2026-12-30, 09:17; then `phone/install.sh` again). Not yet judged by the author. After each answer the app tells the Pi what came out (`journalctl -u cauta | grep "The iPhone's"`): loudspeaker, volume, sentences, restarts. Look there first if it is silent again.

**2026-12-24, 18:40, "speech recognition is not connected" on the iPhone:** an update restarts Cauta, and the ears need 8 to 15 s to be back. The iPhone was refused in that time and kept showing the message although it was connected again. Now the Pi waits up to 15 s for the ears (`its_ears` in `core/app.py`) and hears what was said meanwhile, and the app removes the message as soon as the line works (`lineWorks` in `Cauta.swift`). Replayed in the simulator: refused, back, "Listening" one second later.

**2026-12-24, 05:00, night work (on the Pi and the Mac, the app is on the author's iPhone; tested by programs, not yet by the author):**
- **Learn** (`core/learning.py`, side panel): the questions at the end of a lesson become cards. They come back after 1, 3, 7, 16, 35 and 90 days, "not yet" starts again. "Teach me: …" starts a lesson. No model works there, so it costs no tokens.
- **Drawings to play with** (`try` in `core/web/charts.js`, `phone/Cauta/Learn.swift`): sliders change a number and its curve at once. The model's formula is read by a small reader, never run as code. Also new: `map` and `quiz`. The rules for all of them are `SHOWING` in `core/backends/__init__.py`.
- **Send to:** every answer can go to the glasses, the iPhone or the Mac (button, menu on the iPhone, or by voice through the tool `send_to`). Settings say for each device what to do when it is not there.
- **Calmer look:** fog glass, light from one side, wider threads in the logo, a drop of glass that magnifies the menu. No text is marked while dragging. Before it: `git checkout look-before-calm -- core/web phone` and `./deploy.sh`.
- **Cauta's computer:** its live screen and steps stand above the message box wherever the author chats, also on the iPhone (page “Computer”); results come with a picture. It may take what it needs from the Mac without asking (`room` jobs in `mac/helper.py`). A real job with a file from the Mac took 27 s.
- **Fewer tokens:** 4,650 instead of 7,470 tokens go in with each question (without tools and memory). The Mac's windows are only sent when they changed.
- **Glasses 0.4.7** (“My computer” with jobs and results) is packed as `dist/cauta.ehpk`, not uploaded. **Mac app** with a logo that rests while hidden is `dist/Cauta.dmg`, not installed (macOS then asks for the permissions again); the one before is `dist/Cauta-before.dmg`.
- **Pendant:** ideas in `../wear/IDEAS.md`, 3D models in `../wear/case/` (nothing printed yet; the chosen one is `necklace.py`).

**2026-12-24, necklace:** chosen by the author: one pendant on their own silver chain, their 1100 mAh battery behind the screen (30.5 x 44 x 9.4 mm, plug JST-PH, the board has MX1.25, so a short adapter lead must be soldered), a thin wire along the chain to the back and as a spiral to one ear. The pendant comes off a holder on the chain (pegs carry, magnetic pogo pins hold and connect). For calls and music outside, the S3 (Bluetooth LE only) is not enough: proposed is a small headset module beside the battery (CSR8645, 17 x 9 x 3 mm, not bought), which also carries Cauta's voice; the DevKit is for the desk test. Models, picture and building steps: `../wear/case/README.md`; plan: `../wear/PENDANT.md`. 51.9 mm wide, 23.6 mm thick (18.0 with a 500 mAh battery). Nothing printed. Next: the author measures magnetic pins, chain ring, converter plug, motor, bone pad and wire; then print the ring first; then N1.

**2026-12-24, 03:30, Cauta's own computer and a voice test (on the Pi and the Mac):**
- Say or write a longer job; Cauta gives it to its own computer (`own_computer`), you go on talking, and the result comes into the chat with a message. Panel: “Computer” in the side panel (its live screen, jobs, stop, answers, what it has learned, back to a copy).
- **First to do with the author:** the voice test, two minutes at the Mac. Its result is `recordings/tests/<time>/result.json` on the Pi, with the sounds. Read it before changing the hearing again.
- **Not done:** accounts of its own (the author makes them); a stronger wall for paying and posting than having no accounts and its instructions; the 30-task measurement of D-024; the pendant (plan in `NOTES.md`).

**2026-12-24, 02:55, after the author's words "not fluent, not smooth, sometimes iPhone, sometimes Mac" (on the Pi and the Mac; the iPhone app did not change; tested by programs, not yet by the author):**
- **One device answers:** while Cauta on the Mac listens, a phone that only waits for its name leaves the call to the Mac. If the Mac heard nothing within 0.6 s, the phone wakes (`is_for_the_mac()` in `core/app.py`). A talk started on the phone with the ring stays there.
- **Long chats get shorter at last:** `--disable-slash-commands` had also switched off `/compact`, so this never worked, and the stand-in for the tests hid it. The author's chat went from 89,000 to 12,000 tokens. A question that comes meanwhile goes first. Not measured yet: how much sooner the first words come after a long pause (it was 6.1 s once, after 2.5 h).
- **Accent:** Cauta learns the author's voice through the Cauta Ear by itself (`voice-print-ear.json`), because matches there were only just good enough (0.29 to 0.36, the limit is 0.3). "Takeout" counts as its name when said alone or after "hey".
- **Time and date** are answered by the Pi without a model. The voice stays loaded for an hour instead of 5 minutes (loading takes 3 to 6 s).
- **Open:** the iPhone's battery use while waiting is not measured; the app's settings show it after half an hour unplugged.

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

Older entries, by date: `HISTORY.md` (only open it to look something up).

## Undo

Each night's work is its own commit: `git revert <commit>`, then `./deploy.sh`. The older code ignores the new database columns. Single parts can be switched off in the page: voice, "Answer only after Cauta", recordings, "Ask me first".
