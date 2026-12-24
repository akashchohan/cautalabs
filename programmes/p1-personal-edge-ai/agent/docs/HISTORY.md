# Cauta: older entries

Moved here from `PROGRESS.md`, newest first. Some of it has changed since.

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
