# Cauta: details, by topic

Open this only when a task touches the topic. The handover is `PROGRESS.md`.

## Listening

Open the voice window with ⌘J (Ctrl+J), or press the ring. It can stay on top of other apps (Chrome's small window) and can start with the page (sound menu).

**Wake by name.** With "Wake when I say “Cauta”" on (sound menu, the usual setting), any open Cauta page listens for the name, without a click, once the browser has microphone permission. Only one page listens at a time. While it waits, sound goes to the Pi and the Mac only, and sentences without the name are dropped. After 60 quiet seconds in a talk it goes back to waiting.

**Talking over Cauta.** It stops in about 0.2 to 0.6 s and answers what you said instead. While it speaks, the last 0.7 s of sound are compared with the owner's voice every 0.13 s: one clear look (0.42) or two weaker ones in a row (0.3) stop it, and from 0.24 it turns its own voice down, which makes the next look clearer. Cauta alone stays below 0.25 in 95% of the looks. On recordings: stopped 18 of 24 times (before 16), Cauta stopped itself 0 times in 140 s of talking. A sentence that is clearly the owner's (0.45) also teaches how they sound through today's microphone. Also, "stop", "wait" and similar words count from any voice at the microphone. Weak spot: a lone "Stop" under a loud speaker is sometimes missed (still so after the change of 2026-12-22); "Cauta, stop" or a few words work better. Rehearsed with computer voices only.

**The quick voice plays while it is being made** (`Turbo._speak`). The first piece is 18 steps (0.7 s of sound), then up to 46, 120 and 300, because each piece costs the work of all the steps before it. Fixed small pieces fell to 1.4 times real time. First sound 0.37 s for any length; 24 sentences checked, no wrong words that can be heard. It plays at 0.96 of its own speed (`CALM` in `app.js`), with 0.26 s of rest between sentences.

**Hearing** ends 0.43 s after the last word (before: 0.49 s, slowest 0.81, now 0.50): a sure judge waits no longer, and nobody waits more than 0.45 s for the careful reader.

**Who is it for?** Talking over Cauta no longer counts as talking to it (that kept a whole phone call going on 2026-12-23): the model judges that sentence too, and after two in a row that were not for it, the page and the iPhone wait for the name again. A question asked with a button on the iPhone makes the Mac deaf for 20 s, or it would answer Cauta's own voice from the phone.

**Six lines:** a browser opens only six connections to one address. The page made its short phrases with five requests at once, so clicks on a chat waited 12 s. `inTurn` in `app.js` now gives speech two lines and the phrases one.


**Only the start of a sentence.** After you cut in, words such as "No, wait" are not sent. Cauta stays silent up to 3 s for the rest (`STARTING` in `app.js`). Escape also stops it.

| Mode | What it does |
| --- | --- |
| Smart (usual) | The page decides first: the name "Cauta", a talk just now, or a sentence that sounds like a request. In doubt the sentence goes to Claude Sonnet, which may answer exactly `[ignore]`. Then nothing is shown or kept, **but that sentence did go to the cloud** |
| After "Cauta" | Without the name nothing leaves the author's machines |
| Everything | Answers every sentence |

A spoken yes counts only from the learned voice; until the author has taught it, Yes must be pressed. The rule for the model is `OVERHEARD` in `core/app.py`.

**Which words to expect.** The careful reader gets up to 48 names: from the newest answers, the memory and a fixed list (Finder, Chrome, tab...) (`expected_words` in `core/app.py`). `better` in `ears.py` then believes it, unless it only recites the names or wrote more than the time allows. Replayed on the author's own clips, names of singers, films and apps that were wrong before are now right. Silence, hiss, hum, clicks and a tune still give nothing. Some mumbled sentences are still wrong.

**One listener.** While Cauta.app listens, browser tabs do not wait for the name (`LINES` in `core/app.py`); pressing the ring in a tab still works.

**Who may wake it:** three prints count: practice sentences, the webcam's, and everyday sentences (`print_used`; a sentence at least 0.45 like the first print moves it by 1%). A sentence that says the name needs only 0.2 instead of 0.3 or 0.4, but a spoken "yes" to a question still needs 0.3. People who sound alike and know the name can wake it; tested only against computer voices.

**Its own voice taken out** (2026-12-23, `jetson/echo.py`). The page sends every piece it plays (`played <at> <now> <sound>`, only with the webcam's microphone). The ears find how late the room gives it back, learn the room's echo (a Wiener filter over some seconds) and subtract it: 10 to 19 dB. What is left tells whether somebody speaks:
- More left than usual for 0.2 s: the page turns itself down, and the careful reader looks for "stop", "wait", "pause" or the name. 0.9 s of talk with at least three words counts too.
- If what is left still resembles what was played (more than 0.5), a speaker or a head moved. Then it learns the room again, in about 3 s, and nobody is suspected.
- With the owner's own voice as Cauta's voice the ears are closed otherwise: nothing is written down, checked or learned until the echo is over. That ended the loop.
- Measured with a pretend room and real recordings: 8 of 8 interruptions, 0.5 to 0.8 s; in a harder test at -10 dB 6 of 8, and the two missed were a soft "Cauta". By itself in 105 s: none. Another person who talks loudly over Cauta interrupts it as well, because a voice print is not reliable on what is left.

## Cauta.app
- **Moving the window:** the page fills the window and takes every click, also under the clear title bar. So `DragStrip` (`mac/app/Drag.swift`) covers the top 40 points, and the page sends "drag" from empty places in the header and the menu. Nothing clickable may lie in those 40 (`.in-app` rules in `style.css`).

`mac/app/`: `Services.swift` runs `helper.sh`, `voice.sh` and `ears.sh` and checks what is ready, `Page.swift` is the window with the page, `Views.swift` the glass, menu panel and setup window, `Main.swift` the menu bar and ⌃⌥Space. The app holds copies of the scripts, `uv` and Cauta Hands; the Python libraries and models stay in `~/Library/Application Support/Cauta` and are shared with the older setup. It writes nothing into itself, or its seal breaks.

- Say "Cauta" while the window is closed: a small one appears at the top right, does not take the keyboard, and leaves when the talk ends.
- The page finds `window.webkit.messageHandlers.cauta` and sends `pin`, `wake` (sound may start without a click), `woke`, `slept`.
- WebKit stops sound parts that no variable holds, so `listening` keeps them all. macOS slows hidden apps; `stayAwake` prevents that while it is on.
- Cauta Hands is copied, never rebuilt: a new build loses its two permissions. Cauta.app itself is signed without a certificate, so macOS asks for the microphone and automation again after each new build.
- Tests: `CAUTA_APP_STAY_OFF=1` opens it without starting anything.
- No Apple notarisation (needs a paid developer account), so a copy downloaded from the internet would be blocked at first. The one built here opens normally.

**How changes reach the app.** The page comes from the Pi, so page changes show by themselves. The Mac programs (voice, helper, ears) are copied by `deploy.sh` to `~/Library/Application Support/Cauta/programs`; the app looks every 4 seconds, takes them when their version is newer than its own build, and starts the three again. Only Swift changes need a new .dmg, and macOS then asks for microphone and automation again (no signing certificate).

**The webcam and the Mac.** The camera's cable is in the Pi. The Mac's "EMEET Virtual Camera" and "EMEET Virtual Audio" belong to EMEET Studio and stay empty without the cable. Cauta's page shows the picture on every device. "EMEET Virtual Audio" was even chosen as Cauta's microphone, so it heard silence; the page now takes the webcam on the Pi instead (`chosenMicrophone`). Zoom and other apps take the microphone through BlackHole and the picture through OBS, both started when an app opens them. OBS switches its own camera on too, so whether an app still uses it shows only while OBS is closed; the end of a call is seen by the microphone. OBS: its profile and scene "Cauta" (in `~/Library/Application Support/obs-studio`) hold one browser source, `http://localhost:8420/camera/picture`. The camera is on as long as OBS is open. The sign-in inside OBS lasts 30 days (select the source, Interact; the preview takes no typing). The approval is in System Settings, General, Login Items & Extensions, By Category, Camera Extensions, not under Privacy & Security. "Could not find the virtual camera system process" right after approving: quit OBS and open it again. Right after installing, OBS said "Extension not found in App bundle" (code 4); quitting and opening it again was enough. The other way is to move the cable to the Mac, but then Cauta on the Pi has no camera.

## Control

**One video at a time.** `_one_player` in `mac/browser.py`: a new video uses the same YouTube tab and silences the others. Closing the last tab ends the window, so no blank tab stays. "Close the previous tab" and the like go to a model, because on 2026-12-22 the quick command closed a tab of the author's that was not meant. In the author's own browser the cursor glides to the tab first.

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
- **Displays and windows** (`_window` in `mac/screen.py`): every look lists the displays and says which window is on which. One step moves a window to a display or to a half, or makes it larger or smaller, by dragging its title bar and corner. Files can be dropped into a named window on any display (`to_window`). Zoom uses ⌘+ and ⌘−; a real pinch would need a rebuild of Cauta Hands. Common sentences ("move the Finder to the other screen") run without a model (`on_screen` in `core/router.py`). Checked on the author's two displays on 2026-12-22: a move takes 1.6 to 4.5 s, dropping a file on the other display 1.8 s. The displays have different heights, so a straight line between them can hit a gap where the cursor gets stuck; `_way` goes around it. With the next rebuild of Cauta Hands, set position and size directly, which would be instant.
- **The owner's browser is the usual one.** Pages open as a new tab there, and the `screen` tool works in it. Cauta's own Chrome is for research and videos. `mac/tabs.py` lists and changes tabs through macOS; the owner's Chrome is addressed by its process number, so it is never mixed up with Cauta's. A tab on claude.ai is left alone, but the other tabs are listed so that a model can go on.
- **Scrolling without a place** used to scroll whatever was under the cursor. Now the window that is meant comes to the front and the cursor goes to its middle (`_middle`).
- **Order of what a model sees:** things to click first, long text after, menus in one line. At the end of the text the quick model overlooked a button.
- **Before each question** the model gets the title of the window in front on each display (`screen.now`), so these titles go to the cloud with every question. Tab titles go only when it looks at a browser.
- **What still asks with full control:** deleting, paying, sending when the owner did not ask for it, Terminal, and the privacy, password and reset parts of System Settings. A button is judged by its own words; the text beside it counts only for "OK", "Continue" and buttons without a name. Links never ask in `screen`.
- **The ring beside the cursor** (`mac/hands/pointer.swift`) shows while Cauta moves the cursor. It is a program of its own without permissions, so it can change without a rebuild of Cauta Hands.
- It looks only when a task needs it, and stops when the author moves the mouse.
- Never: password boxes and password apps, macOS permission windows, Claude, Antigravity, and Cauta's own page, so it cannot press its own Yes. Terminal and System Settings always need a Yes; so do buttons that delete, pay or send.
- While a password box is selected it sends no keys at all, also not ⌘W.
- Known limit: any program running as the author could start Cauta Hands and use its permissions.
- A model can press a wrong button. It sees the result after each step; in the Calculator test it noticed and corrected itself.

## Lessons that cost time

- SwiftUI: a row inside `ForEach` must not look into the live list by number. A row that is leaving asks again when the list is already shorter: "New chat" from an open chat closed the app until 2026-12-23.
- **Newest models:** `sonnet` and `opus` mean the versions known when that Claude Code was made. `NEWEST` in `core/backends/claude.py` names 5.6 directly; it works, with only a warning.
- **Claude Code:** do not use `--bare`; it does not work with a subscription login. Options that take several values swallow the text after them.
- **Gemini's login:** outside SSH, `agy` looks for a desktop keyring. `clean_environment()` sets an undocumented switch, `AGY_CLI_FORCE_FILE_TOKEN_STORAGE`. Check it when `agy` updates.
- **Gemini's files:** it saves camera photos as files, so it may read only its own `brain` folder. Private folders are denied by name. Google documents that anything unlisted is refused without a person to ask; that part has not been tested.
- **Camera:** it turns and follows only while it is switched on. The camera's own "pan" counts the opposite way to the picture. While following, a manual move must switch following off first.
- **Zoom:** the camera has none in 4K (EMEET: 1.5x, not in 1080p60 and 4K). `Camera.position["zoom"]` (100 to 300) goes to every open picture page over `/camera/steer`, and the page enlarges the picture; up to 200 a Full HD call stays sharp. Photos are cut on the Pi (`_cut`, 0.18 s). Zooming alone does not end the following.
- **BlackHole has 16 channels, and apps listen to the first two.** Sound of one channel lands on the third ("centre"), which no app hears; so `Cable` plays 16 equal channels and sets no channel layout (with one, nothing is heard). `Level` lifts far voices to about -23 dB. Measure with a Core Audio IOProc: ffmpeg's avfoundation loses most of the sound.
- **In a call the webcam hears only close by** (`set_reach`), whatever `reach` says: with "the whole room" the other person heard the room's echo, "like a big speaker" (2026-12-22).
- **Hindi (2026-12-23):** you may speak Hindi or mix it with English; Cauta writes English only. Qwen3-ASR hears it (also with `language="English"`), `mac/english.swift` turns it into English with the model inside macOS 26+ (nothing downloaded, nothing leaves the Mac), begun already during your pause: 0.1 to 1 s, sometimes 2. Rules around it in `jetson/ears.py`: "ruko" is Stop at once, "ban/band kar" is always off, and an answer that turns off into on is dropped. Never put an example with extra details into its instruction: it repeated them. Tested only with computer voices.
- **Accent (2026-12-25):** `Reader.expect` in `jetson/ears.py` tells Qwen3-ASR how the owner speaks. Test any other wording on real sentences first: “Indian English accent.” alone made it worse (15.8% wrong words), the full sentence better (9.7%, against 12.4% without).
- **Punjabi:** neither Qwen3-ASR nor Nemotron 3.5 knows it. AI4Bharat IndicConformer 600M (MIT, but asks for a Hugging Face account) does.
- **The lamps** (`core/lamps.py`): Philips WiZ bulbs, talked to directly at home over UDP port 38899, without a library. Firmware 1.39 answers everybody but obeys only signed messages: HMAC-SHA256 over the compact `params` with `sigTs` (the clock must be right), as pywizlight 0.6.7 (MIT) describes it. The key (one per WiZ home) comes from the WiZ app: Settings > Integrations > Local integrations, export the home (a link that lasts 15 minutes, or a file). The owner gives the file to the Light menu of the web page; key, names and addresses stay in `lamps.json` on the Pi (0600) and are never shown, logged or put into git. With the key, a neighbour's lamps on the same Wi-Fi are left out, because their answers are signed with another key. Messages to everybody get lost on Wi-Fi (once only one of three lamps answered), so the search also asks each address by itself; a lamp that moved is found again. Scenes run inside the bulb, so nothing is sent while they move; candlelight and alarm have no speed. A scene goes on when only the brightness changes, and comes back after off and on. **Colours:** a bulb takes its numbers as light, a screen does not, so every colour is bent (`BEND` 2.2) on the way there and back. In these bulbs red is also about twice and blue about three times as strong as green, and their green is a little blue by itself (`RED`, `BLUE`, `BLUE_IN_GREEN`). Measured on 2026-12-24 with the room camera on a lamp shade, white balance 4500 K and exposure held still, against 14 colours of a screen; before that Cauta's green came out teal and cyan blue. **Looks over all lamps** (`TOGETHER`) have a part for the lamp that shines up, the one behind and the one at the desk, in the order of `lamps.json`. Brightness for all keeps the mix, and what a look keeps off stays off. Sources: Brown and others, PLOS Biology 2022 (light by day and before bed); av.se, office lighting (light from above, 300 lux in the room and 500 at the desk, which these three lamps do not reach). New lamp: add it in the WiZ app, export again, choose the file again.
- **The older light** (`core/bulb.py`, since 2026-12-24 one more lamp beside the WiZ lamps, called Energizer): a Tuya bulb, talked to directly at home on port 6668 with TinyTuya 1.22.0 (MIT). One line stays open (a new one per step took 2 to 3 s), and after each change the state is read back, because on an open line an answer can belong to an earlier question. Its address and protocol version are found by themselves and kept in `bulbs.json` on the Pi, with the key. Adding the bulb to Smart Life again changes the key: run `core.bulb` again. Tuya's cloud is used only for the key; its free access ends after about a month.
- **A call in a browser** has no app name of its own, so `calls.in_a_browser` keeps OBS open while a page records.
- **OBS switches its camera on with `mac/camera.lua`**, entered in the scene file under `modules` > `scripts-tool`. `--startvirtualcam` never worked here: it tries before the camera extension is ready. Started hidden, the camera is on after 6 s.
- **An empty picture in the live view** makes a browser stop showing it and keep everything that follows in memory (17 MB a second) until the page crashes, as it did in OBS on 2026-12-22. The camera sends 4 empty ones when it starts in 4K; `Camera._read` drops them, and `camera.html` starts again when it shows nothing.
- **The WhatsApp app cannot use OBS Virtual Camera:** it asks macOS only for built-in cameras, and OBS counts as external. WhatsApp Web in Chrome has calls since 2026 and Chrome lists every camera. Do not remove the app's signature, as forums suggest.
- **Webcam microphone, how far it hears** (`Gimbal.hear`): same channel, device `05`: `00 03` sets and `00 04` reads 1 noise cancelling, 2 live, 3 original. Bytes from pixycamos and emeet-pixyd (both MIT), checked on this camera. Set each time the microphone opens. Its level (ALSA) is already at the top. The ears' log shows `alike` and `loudness` for each sentence.
- **Camera motors** (`core/gimbal.py`): the standard zoom and tilt commands jerk, so it uses the camera's own channel (`/dev/hidraw*`), found by reading its replies. A command gets lost now and then, so `Camera._arrive` looks and sends it again. Never send its firmware or reset messages.
- **Pages that fill late:** the BBC page read as empty until `_settle` in `mac/browser.py` waited for the page to stand still.
- **Pi desktop:** after a user switch, the top bar or wallpaper was missing. The likely cause is the Pi's own starter script giving up when the login screen's session ends.

- "Next" once went on to the owner's own video tab and changed it, and my test then closed that tab. Now only pause may look at other tabs. Tests in the owner's browser: remember tabs by what was opened, not by "address not seen before", and wait until the owner is away.
- Tabs of one browser share `localStorage`, so a page cannot see there whether another page changed something (`shown` in `app.js`).

## Voice

**Nothing is acted any more** (2026-12-23). Sighs, chuckles, breaths, stretched words and put-in recordings sounded fake to the author, and models copied them from their own earlier answers (40 of 60 answers began with one). They are gone from the instructions, from the voice program, and `unmarked` (`core/backends`) takes old marks out of what a model gets to read. Do not bring them back. What stays is a **tone** for a whole answer: `[happy]`, `[gentle]`, `[serious]` or `[surprised]` at the very start, chosen by the model when the feeling is clear, hidden in the page.

| Voice | Size, licence | First sound | Speed | Notes |
| --- | --- | --- | --- | --- |
| **Deep, studio** (VoxCPM2, speaker 3) | 3.2 GB, Apache 2.0 | 0.4 to 0.9 s | 1.05 to 1.8 | The author's choice: a calm baritone (about 88 Hz), 48 kHz, with tones. The library gives a sentence only when it is finished (3.7 s); `Vox._speak` is its loop, heard while it is made |
| Deep, quick; Warm, studio | 3 GB | 0.3 s; 0.4 to 0.9 s | 2.8; 1.7 | The same man in Turbo (`Turbo.LIKE`); a younger man in VoxCPM2 |
| Simple (Chatterbox Turbo) | 3 GB, MIT | 0.35 s | 2.5 | The usual one until 2026-12-23 |
| Quick Drama: bright, warm, deep | 3 GB, runs in Turbo | 0.5 s | 3.6 | **Taken out of the menu on 2026-12-22: the author hears a robot.** Drama's three speakers inside Turbo, from clips `quick-1` to `quick-3` that Drama recorded. Turbo repeats words of its clip when a sentence is similar, so these clips tell a story about a walrus in a bakery. 24 test sentences without a wrong word |
| VoxCPM2, woman and man | 3.2 GB | 0.4 to 0.9 s | 1.6 to 2.0 | Makes its own pauses |
| **Indian woman** (VoxCPM2, speaker 5), usual since 2026-12-23, 22:45 | 3.2 GB | 0.4 s | 1.5 to 1.8 | The author's choice of four. Invented from a description, no real person. She says "hmm" and "umm" because her recording does (`Vox.THINKS`), and has the four tones. The recording `vox-5.wav` is only on the Mac. The model may write a hmm only while she is chosen (`THINKS` in `core/app.py`) |
| Orpheus: Tara, Leah, Leo, Dan | 2.2 GB, Apache 2.0 | 0.35 to 0.9 s | 1.05 to 1.25, slower while other programs use the graphics chip | Tara speaks slowly |
| Drama 3, three speakers | 24 GB, free for personal use | 0.4 s once loaded | 1.0 to 1.4 | Many moods; needs 15 to 26 s to load |

Measured directly on the Mac. The levels in `LEVEL` (`mac/voice.py`) bring every voice to about -16 LUFS; before, speech was about 8 dB too quiet. Try one: `voice.py --try vox-2 out.wav "text"` in `mac/`. Voxtral 3.1 was looked at and left out on 2026-12-22 (author's decision): only through Mistral's servers, not local.

Fish Audio Drama 3 (`mlx-community/fish-audio-drama-3-4bit`, 23.8 GB on disk, checksums verified) on the Mac, through `mlx-audio`. It has no voice of its own: the three speakers follow short clips in `~/Library/Application Support/Cauta/voices`, which the model made itself, so no real person is copied. Not in git; without them the voice changes from sentence to sentence. Free for personal use, and commercially under $500k revenue.

The voice copies the *manner* of its clip, not only its sound. The first clips were flat readings, so it sounded robotic; the lively ones replaced them on 2026-12-22 and the old ones are in `voices/before/` (copy them back and restart the voice to undo).

**How the tone works** (`Vox.MOODS`). The deep speaker has one recording for each tone, made by the model itself from his usual one, and goes on in the manner of that recording. Voice check: every tone is the same man (0.80 to 0.94; other voices 0.25 or less). "Excited" was left out: it jumped nearly an octave.

**What is said** goes through `as_spoken` in `mac/acting.py`: "do not" as "don't", no "hmm", "sooo" as "so". The old recordings by Drama are in `voices/before/sounds`, the others in git before 2026-12-23.

**The owner's own voice** can be copied: VoxCPM2 needs a recording and its words. A first try from 17 s of the clips on the Pi scored 0.71 to 0.76 in the voice check (the owner's own clips among each other 0.67 to 0.87). 30 to 60 s read calmly close to a microphone would be better. Installed on 2026-12-23 at the owner's wish as "My voice" (`natural-vox-me`): `vox-me.wav` and `.txt` in `~/Library/Application Support/Cauta/voices`, readable by them only, never in git. It has no tones, because they made it less alike (0.53 to 0.68 against 0.73).

**A copy of the owner's voice would fool the voice check**, so while Cauta speaks with it (`speaking mine`), and 0.8 s after, a voice that fits proves nothing: it cannot interrupt, say yes to a question, or teach the prints (`_may_be_a_copy` in `jetson/ears.py`), and the page needs three words that are not Cauta's own, or "stop". Measured with 10 s of the copy: 31 self-interruptions without this, none with it. The price: talking over it takes a few words more, and a very quick "yes" must be said again.

**The latest, always** (`LATEST` in `core/backends`): everything that can have changed is searched first. Weather comes live from open-meteo.com (`core/weather.py`; free for personal use, no account, data CC BY 4.0; it gets only the name of the town), because web search found only old weather pages.

**Okay and bye** (`BYE`, `NOTED` in `app.js`): "okay", "cool" and the like get no answer, unless Cauta had asked something. "Okay, bye", "good night" or "that's all" end the talk; then it waits for its name.

**How it talks** (`SPEAKING`). One to three short sentences; anything longer goes below a line with `---`, which the page shows but does not read aloud (`aloud` in `app.js`).

**Only one voice is in memory at a time** (author's wish, 2026-12-22, after 25 + 24 + 3 GB were loaded together). The old one leaves before the next loads, and after 5 unused minutes (`LEAVES`) the last one leaves too. Nothing loads at login. When a talk begins, the chosen voice loads again: Turbo 2 s, VoxCPM2 4 s, Orpheus 5 to 6 s, Drama 15 to 26 s. Measured with the small ones: 2.7 to 3.6 GB while loaded, 0.25 GB afterwards. Never test a big voice while the running program may hold one. Until it leaves, `stay_awake` keeps macOS from putting it to sleep, which once made the first sentence take 8.8 s.

Orpheus runs through its own loop in `mac/voice.py`: it is shrunk from 8 to 4 bits when it loads, and needs the two marks in `BEGIN` before the sound; without them it rambled.

**The graphics chip is shared.** The page's animated background once took 28 to 42% of it and slowed every voice, so the background stood still. The look of 2026-12-24 made it move again, with the same result; since 2026-12-25 it moves only while the page is used and Cauta is idle. Before adding anything that moves, compare the share of `WindowServer` (`ioreg -r -c IOAccelerator -l`, `accumulatedGPUTime`) with the window shown and hidden. Two copies of Drama at once (a test beside the running one) fill the memory and the Mac starts swapping.

Ideas not tried yet for Drama: its sound decoder at half precision (about 1 GB less), its largest part at 3 bits (about 4.5 GB less; the sound must be compared by ear).

The usual voice is a choice of the page, kept on the Pi (now `natural-vox-5`). 

Speech to text: NVIDIA Nemotron Speech Streaming EN 0.6B (int8, sherpa-onnx) writes the words while you speak. On the Mac, Qwen3-ASR 1.7B (Apache 2.0) reads the sentence again during the pause, with a short list of names from the memory; its text counts unless it differs too much, because in silence it recites the names. The Jetson has only the first one. Smart Turn v3.2 judges from the tone whether you have finished: 0.15 to 1 s of silence. CAM++ compares the voice with the owner's; it is a filter, not a lock. It writes "Cauta" wrongly, so `ears.py` corrects the usual mistakes at the start of a sentence.

**Feelings in the owner's voice** (2026-12-23). `vox-me-<mood>.wav` was made by the model from the real recording; the best of 36 tries was chosen by the voice check. The real recording always comes first and the feeling second: likeness 0.66 to 0.72, as good as without a feeling (0.65). With the feeling alone it was 0.58 to 0.65. A recording is read once and remembered (`Vox.read`), which saves 0.07 to 0.1 s for every sentence. How to record better ones: `VOICE-RECORDING.md`.

**Why it spoke too fast, and what helped** (2026-12-23): VoxCPM2 continues from a recording and copies its pace. The deep man's recording had 278 words a minute, so answers came at about 210, and the page slowed the sound afterwards (0.9), which sounds artificial. Asking for "slow, warm" in words changed nothing. What works: his own recording slowed down (factor 0.67, tones likewise) as the example. Answers now: 154 words a minute, same man 0.92 (voice print), melody 2.7. First sound 0.7 to 0.8 s, 1.05 to 1.8 times real time. At pace 1 the page does not touch the sound any more. Feelings are slighter in "serious" and "gentle" than in "happy" and "surprised". Speaking each sentence as a continuation of the one before it made it flatter, not calmer.

## Diary

`mac/diary.py` tells what is in front when the Pi asks (every 20 s): the app, and for a tab of Chrome its title, site and search words. Never the whole address. Nothing from private windows, sign-in pages, banks, health, mail or messages (`SECRET`): there only the app's name is noted. After 2 minutes without a key or movement nothing is noted. Safari's pages are not noted, because it does not tell whether a window is private.

`core/diary.py` keeps it in the table `seen` and writes `memory/diary/<day>.md` by counting, without a model. "private": no model can read it (`read_file` refuses, `search_memory` does not look there). "shared": a new conversation starts with the last two days, without page titles, because websites write those; at 21:00 Haiku adds "In short" and "For tomorrow" (4 s), and yesterday's first idea is on the start page. "Forget the last hour" removes it for good.

Not built: iPhone (its apps do not tell what you use; a Shortcuts automation could report chosen apps once https works), e-mail (needs the author's sign-in), sound recordings of the day.

## Look and brand

- Green, like the light of the G2 glasses. Colours in `core/web/style.css`, `phone/Shared/Talk.swift` (`Color.brand`, `Color.soft`) and `mac/app/`: change all three.
- Only the name is drawn (`brand/`, one program makes every size and format). Everything else uses Apple's round font with the one-storey a (`ss07`); on the Pi, URW Gothic.
- Charts: `core/web/charts.js` and `phone/Cauta/Charts.swift` draw the same ` ```chart ` blocks (line, bar, donut, stats, steps, map, quiz, try); ` ```next ` holds the suggestions. The rules for the models are `SHOWING` and `RESEARCH` in `core/backends/__init__.py`. Four colours, checked for colour blindness, light and dark.
- Research starts with Reddit, Quora, forums and comments. Tried with the real Sonnet on 2026-12-23: it searched there first, but could not open Reddit itself (it blocks programs) and said so.

- **Calm look (2026-12-24):** soft fog behind glass (5 pictures a second), one lit edge at the message box, a logo that rests when nothing happens. Reasons: people judge a page in 50 ms and like simple, familiar ones (https://research.google/pubs/pub38315/); saturated, bright colours excite, soft ones calm (https://pubmed.ncbi.nlm.nih.gov/28612080/). Graphics chip: the web fog costs about 2%; the simulator fell from 24 to 26% to 15% with the resting rings.
- **The magnifier** (`.drop`, end of `core/web/app.js`): a larger copy of the menu inside a glass that glides. Bending the picture with an SVG filter showed every word twice, because the side panel is glass itself.

## Long talks

- **The device comes first.** iPhone (`phone/Cauta/Talks.swift`) or glasses (`keep.js`) write every piece of sound into their own storage, then send it over `/talk` or `/glasses/talk`. The Pi says how much it has, and the device goes on from there. Nothing is deleted on the device before the Pi has all of it.
- `core/talks.py` lets the ears write along, live or 3 times faster when late, makes a memory file `Talk <date time>.md` and gives text and sound (`Sound.m4a`, about 15 MB an hour) to the Mac, folder `~/Cauta/Talks`. If the Mac sleeps, it tries again later.
- 30 languages. Translation on the Mac with Apple's own model (`mac/english.swift`). Nothing goes to the cloud.
- Tried with a made-up meeting (English, Spanish, German): 5 of 5 sentences right, 2.9 s of work for 19.6 s of sound. With the Pi gone for 6 s, no word was lost. A whole talk without a network reached the Mac 18 s after the Pi came back.
- Speakers are "You", "Person 1", "Person 2". Not tried with a real room yet.
- D-022 kept only the owner's voice. A long talk also records others, at the author's wish: tell them. In many places that is required.

## Glasses

- `app.js` is the app, `draw.js` the pictures, `way.js` the route, `keep.js` the recorder, `pretend.js` a stand-in for the glasses in a browser (`/glasses/app/?pretend`; keys: Enter, arrows, Escape, M). The Pi's side is `core/glasses.py` and `/glasses/...` in `core/app.py`.
- G2: 576x288, 16 greens, one font, at most 8 texts and 4 pictures. The stand-in complains when a limit is broken.
- **Eyes** (setting `eyes`): `phone` or `room`. Phone: the open iPhone app sends a picture, otherwise the glasses app takes the photo. The answer is shown on the glasses. In the iPhone app, "Answers only on my glasses" keeps it silent.
- **Ways** (`core/way.py`, tool `guide`): Photon finds the place, FOSSGIS Valhalla the route. They get the position and the destination, nothing else about the owner. Both are free public servers with fair use and no promise. The phone follows the route itself and only asks again after a wrong turn. Map data © OpenStreetMap.
- **What the real kit does** (seen by running it, and in the author's older glasses app): one press can be reported twice within 120 ms, as `sysEvent` and `textEvent`; a press can come without its number; a failure is a quiet `false` or `sendFailed`, never an error; the glasses' own menu (press, then hold) takes up to 10 items of an app (`OWN_MENU`). With `sdk.js` there, `?pretend` plays the Even app underneath the real kit; `pretend.double(0)`, `pretend.choose("Talk to Cauta")` and `pretend.away = true` try these cases.
- **Listening on** (`flow` in `app.js`): after every answer it opens the ears again, until a press, "that's all", or three minutes without a word. Since 0.4.5 every sentence after the first (unless it has "Cauta" in it) go to the Pi as overheard, so a talk with somebody else is not answered.
- **0.4.5:** after three sentences in a row that were not for it, it stops listening until a press. At 30% battery or less the quiet screen is empty, because even a dim clock keeps the display on. A forgotten message goes away after a minute, a page after five. `glasses.log` on the Pi now says `started` (and how many minutes it was away), `behind`, `glasses lost` or `closed`. Measured on 2026-12-23: about 7% an hour with the plugin, about 3% in 90 minutes with it closed.
- **The menu** shows pages of eight lines that never move; only the arrow does, in a text of its own (`MARK`).
- **At Even** (`evenhub`, private beta): a build needs the channel `beta` and a tester whose status is `Active`, otherwise the phone says "test version expired".
- **The box that takes the ring's turns also scrolls its own words** (Even's docs, "device apis"; seen by the author in the menu). So an empty box `HANDS` behind everything takes them, in every plan. `pretend.js` refuses anything else.
- **No place** (`whereAmI`): Even answers `null` without a permission and also without a fix in time, so nobody can tell which. It asks for a rough place first and listens for moving updates beside it, up to 20 s, and keeps a fix for 15 minutes.
- **The iPhone's battery** (`phone_battery`): over Bluetooth near the Pi, otherwise from the Cauta app on it. iOS stops that app as soon as another one is opened, so the Pi asks the moment the app opens its news line. Older than 20 minutes it is shown with "~", after 3 hours not at all.
- **Light on the line** (`paintAlong`): every picture is sent whole; Even measured 800 ms for a full screen, and words share that line. So only the ring, the clock and the map are pictures; building another page flickers, so talking, menus, answers and music share the page `words`; the ring moves in small steps, waits after a press and uses the line at most half of the time. `pretend.slow = 400` plays a slow line: the arrow still moves within 70 ms.
- **Music** (`openMusic`): shows what the iPhone plays; press: pause, turn: next or back. The iPhone must be near the Pi. iPhones list a Bluetooth accessory in Settings only if it asks for the notification service, so the sign does (`NOTICES` in `bluetooth.py`).
- **The microphone of the glasses can stop without a word** (Even's docs, "background lifecycle": a locked phone, another app). So `needMicrophone` makes one change after the other, the microphone stays on through a whole talk (sound leaves the phone only while it listens), and `watchMicrophone` switches it off and on after 2.5 s without sound. "Listening" appears with the first sound. To look into "it does not hear me", read `~/.local/share/cauta/glasses.log` on the Pi: one line for each listening with numbers only (`first` ms until sound, `pieces`, `peak`, `why`). `pretend.refuse` and `pretend.microphone = false` play the faults. A new version goes into `glasses/app.json` and `VERSION` in `app.js`.
- **Who speaks** (`Listener.worn` in `ears.py`): a short sentence through the glasses reached only 0.28 and 0.33 against the owner's print. So a press or the Even app's `speakerRole` decides, and only without both the voice does, with the limit 0.22. The owner's voice through the glasses is learned in `voice-print-worn.json`.
- Even says that a glasses app may be paused when the phone is locked. So for long meetings with a locked phone, use the iPhone app.

## Phone

A home-screen app and a tab need https for the microphone. While talking the screen stays on (`stayAwake`). When the phone takes the microphone away and you come back, `listenAgain` opens it anew. Earphone and lock-screen buttons: pause makes it quiet or mutes, play unmutes. Tested in Chrome only.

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
| Camera: photo 2560x1440 / closer look (before 4K for everything) | 1.1 s / 2.1 s |
| Camera on the Pi's USB: 4K / 2560x1440, 30 a second | 18 / 10 MB a second |
| Camera: photo when it was off | 0.6 s |
| Camera: 30 random turns | none missed, middle 1.1 s |
| Joystick: starts / stands still after letting go | about 0.4 s / 0.3 to 0.7 s |
| Spoken question: text sent to first sound | 1.5 s for a greeting, 2.3 to 3.0 s for others |
| A sentence it decides to ignore | 0.6 s |
| Voice after a quiet minute | 0.7 s |
| Greeting, first words | 0.6 s |
| Five everyday questions on the Pi, first words (2026-12-23) | Sonnet medium 0.72 s, Sonnet low 0.63 s, Haiku medium 1.36 s |
| The author's own voice, first sound | 0.35 s, with a feeling 0.45 s (before 0.49 and 0.6 s) |
| A long answer appearing in the page | 374 pictures at 60 a second, none late |
| First words when a task needs tools | 0.6 to 0.8 s, because the model says what it is about to do (before: 7.5 to 10 s of silence) |
| Browser: open Wikipedia, click a link, read, answer | 5.2 s |
| Browser: open BBC News, read the headline | 4.6 s |
| Quick Mac command (open an app), no model | 0.1 s |
| Noting facts after a conversation (in the background) | 4.3 s |
| Voice: first sound, measured on the Pi | 0.31 to 0.75 s; 1.3 to 1.5 s for the first sentence of a newly chosen speaker |
| Voice: speed | 1.4 times real time, no gaps |
| Mac memory | hearing about 3.5 GB, always on; voice 0.25 GB when unused, 2.7 to 3.6 GB with a small one, about 24 GB with Drama 3 |

**2026-12-24, night:** real Sonnet, single tries. First words in the author's last 14 questions: 0.7 to 1.9 s, middle 1.25 s; Cauta's own part is 1 to 22 ms. Lessons begin after 2.8 to 5.7 s with medium thinking, 2.3 to 3.7 s with low (three pairs); medium stays. System prompt 5,908 to about 3,250 tokens, own system prompt instead of Claude Code's. Voice: all voices at about -16 LUFS, pauses inside a sentence at most 0.6 s plus breath; 12 drawing steps were slower without a gain, so 8 stay. Speed 1.4 to 1.9 times real time.

## Privacy

- The diary stays on the Pi and no model sees it, unless the author chooses "Cauta may use it". The copy in Google Drive is a separate switch, off.
- Photos are not saved by Cauta. A photo a model looks at goes to that company, and its program keeps a copy in `/home/cauta/.claude` or `.gemini`. The page always shows it too.
- In Smart listening a sentence near the microphone can go to Claude although it was not meant for Cauta. "After Cauta" prevents this.
- While it waits for its name, sound goes to the Pi and the Mac only.
- Models can use the camera only while answering a message. The live view stays between the Pi and the browser.
- The memory files are sent to whichever company's model answers. Facts are noted by Claude Haiku, which is told never to store passwords or codes.
- Sound from the microphone goes to the Pi and to the Mac or Jetson only. Only sentences really sent to Cauta are saved, on the Pi (switch in the sound menu). The last 90 s are held in memory, not on disk.
- When you switch between Claude and Gemini, the new one gets up to 6 recent questions and answers.
- Speech is made on the Mac and never sent to the cloud.

## Cauta's own computer

- **What it is:** Debian 13 (arm64) in a virtual machine on the Mac, made with macOS's own Virtualization framework (`room/Room.swift`, no other program). 6 processors, 8 GB of memory while it runs, a disk of at most 30 GB. Everything lies in `~/Library/Application Support/Cauta/room/` (not in Time Machine); deleting that folder removes it. Made from `debian-13-generic-arm64.tar.xz` (301 MB, checked with SHA-512); its programs come from Debian's servers. The first setup takes about 8 minutes; later it answers 4 s after being switched on. Its console is in `console.log`.
- **Why the Mac:** 64 GB and fast. The Pi has 8 GB and must keep Cauta running; the Jetson too, and its ownership is open. It works only while the Mac is awake; a job waits until the Mac is back.
- **The wall:** no network card, microphone, shared folder or clipboard. A loudspeaker since 2026-12-24, for music (`room/music.py`). One way out (`room/wall.py`): public websites on ports 80 and 443; names are looked up on the Mac, and any private, home, Tailscale or Mac address is refused. `visited.log` lists every site. One way in: `room/guest.py`. Files leave only through `~/outbox` (20 MB each) and reach the owner as downloads, never opened by themselves.
- **The mind:** a Claude Code session of its own on the Pi with only the tools in `core/worker.py`, so a bad website cannot reach the owner's things through it. Sonnet, or Opus for hard jobs. At most 45 minutes and 150 steps for each job, one job at a time. It uses the author's Claude plan.
- **It never** pays, posts, messages, makes accounts or solves “are you human” pages. The first four rest on its instructions and on having no accounts, money or passwords; captcha pages are also blocked in `room/web.py`.
- **Copies:** “clean” (fresh) and one of the day before its first job; made in a moment (APFS). “Go back” brings one back. Skills, results and chats are on the Pi and stay.
- **Learning:** short notes in `~/.local/share/cauta/skills/` on the Pi, written after a job that worked, and read before the next one. No training of a model.
- **By hand:** `python3 mac/room.py state | start | stop | look | run '…' | keep <name> | back <name>`. It switches off after 30 minutes without a job.
- **Pendant (plan, facts read on 2026-12-24):** the Waveshare ESP32-S3-Touch-AMOLED-1.75 has screen, touch, two microphones, a speaker connector (its speaker is 8 ohm, 2 W), a charger (AXP2101) with an MX1.25 connector for a 3.7 V battery, and a button that programs can use (PWR). So the 1100 mAh battery goes straight to it, after checking plus and minus. It has no camera connector. Camera: XIAO ESP32S3 Sense (21 x 17.8 x 15 mm, about 155 mA while streaming, says Seeed), pictures on demand. The Pi Zero 2 W is 65 x 30 mm and has no charger; the Pico 2 W has 520 KB of memory and no camera connector.

## Cauta Ear (the microphone board)

- `Mix` in `phone/Cauta/Ear.swift` decides which microphone counts: the board, except while Cauta speaks (only the iPhone can take that voice out) and when nothing came from the board for a second.
- A packet is 20 ms: number, value, step, 160 bytes. A lost one becomes silence, so time stays right. `Saver` in `sound.h` uses the same rule to send almost nothing while Cauta waits for its name.
- The simulator has no Bluetooth. Start the app there with `-ear YES` to see its settings.
- The board says nothing about its own battery: it has none.
- **On the Mac's cable:** the board sends plain sound over USB while it gets `U` every 2 seconds (`mac/ear.py`, `nearest()` in `core/room.py`); Bluetooth to the phone goes on beside it. In the sound menu: “Cauta Ear (reSpeaker), else the webcam”. `flash.sh` and `try_board.py` make `~/Library/Caches/Cauta/ear.busy`, and Cauta lets go of the cable meanwhile. A page that was woken by its name says `woke` and takes the floor, so the phone does not go on as well. Making the webcam's sound louder does not help (14 of 25): the echo grows with it.
- **A short call from far away:** while a line only waits (`waits` in the ears' message), `_name_in()` in `jetson/ears.py` asks the careful reader again with “Hey Cauta” and some ordinary words. Short sentences that are not the name are written to `~/Library/Logs/com.cauta.ears.log` on the Mac (“Short, and not its name: …”), so new ways of mishearing it can be added to `KIN` and `PARTS`. `better_ears()` in `core/app.py` moves a waiting line from the Jetson to the Mac.
- **Waiting for the name (iPhone):** since 2026-12-24 off unless “Listen in the background” is switched on; without it the app closes fully outside a talk (`wentToPocket`). `waitForName()` starts it whenever the app comes to the front, if that is on and the battery is above 20%. iOS does not let an app start the microphone from the background, so after a restart of the phone, a call or the lock screen's stop button, open the app once. `Hearing.swift` is the level row; it draws only while the app is in front. In the simulator a file `/tmp/cauta-pretend/ear` makes the sound come as if from the board. The Pi lets the phone wait beside the Mac app (only browser tabs are sent away, `listen()` in `core/app.py`); `heard_twice()` stops double answers. Many `/listen?waits=1` lines within a second in the Pi's log mean that the Pi is refusing the phone.

## The iPhone app (`phone/`)

- **Why native:** iOS stops a web page's microphone when the phone locks. An app with background audio may go on, needs no https, and iOS removes Cauta's own sound from the microphone.
- **Files:** `Cauta/Cauta.swift` decides (talk, name, reconnect, approvals), `Rules.swift` holds the same talk rules as `core/web/app.js` (change both), `Sound.swift` microphone and loudspeaker, `Pi.swift` the line to the Pi, `Eyes.swift` the live camera, `Hands.swift` what Cauta may do on the phone, `Live/` lock screen and Control Center. Chats, memory and settings are the web page inside the app.
- **Mac and phone both hear you:** the Mac answers (`CALLED`, `is_for_the_mac()`); the phone waits up to 0.6 s for it and wakes only if the Mac heard nothing.
- **Shortening a long chat** needs `/compact`, so Claude Code must run without `--disable-slash-commands`. It starts after 45 quiet seconds above 40,000 tokens and takes about 30 s.
- **Battery:** while it waits for its name, nothing goes over the network until somebody near the phone speaks; the last second is kept, so the name is not cut. On the Mac, with 4 real sentences in 10 minutes of noise: 21 to 25 s sent instead of 600, and at most a tenth of a second lost. It stops by itself at 20% or in Low Power Mode. The real use of battery is not measured yet; the app shows "Waiting used x% in y h" in the talk window.
- **Live camera:** the phone reads text, codes and things by itself, free. A model gets one picture of 768 px (about 600 tokens) with a question. "Watch along" sends a new one only when the view has really changed, at most every 6 s, and ends after 5 minutes.
- **Answers in the live camera** (`sight` in `Cauta.swift`) stay as a card until you close it or ask again; before, only the sentence being spoken was shown and other sounds cleared it. What the phone reads by itself stays at least 4 s.
- **Tapping in the live camera** (`about` in `Eyes.swift`): a tap on the picture sends only the part around the finger (`Lens.picture(around:in:)`, 55% of the width), a tap on a label (text, thing, friend) asks about it, the small button beside a text copies it. A tap while an answer is running stops that answer; before, the button was switched off then and nothing happened.
- **Calls on the iPhone** (`Calls.swift`, CallKit's observer, no permission): the app stops listening and tells the Pi (`/phone-call/on`), so the Mac stops too. It works while the app is open or listening; the Pi forgets a call after 3 minutes without news.
- **Using the phone** (tool `iphone`): look, open an address or app, run a Shortcut, location, calendar, add an event, battery, clipboard. iOS does not let an app tap inside other apps, read messages or see which apps are used. When the phone is locked, "open" becomes a notification to tap.
- **Media keys** (`core/remote.py`): an iPhone app cannot press play in another app. An accessory can: Apple Media Service gives the keys of the "currently active media app" to a paired Bluetooth device, also with the phone locked. The Pi is that accessory (`core/bluetooth.py`, in the Pi's own Python because of D-Bus; no sudo, nothing installed). It can be found only for 3 minutes after "Connect my iPhone", pairs only then, and refuses to become a loudspeaker. Later the wearable can do the same everywhere. Next and previous work only if the web page offers them.
- **Look:** one ring, drawn by the graphics chip (`Ring.swift`, compiled on the phone), glides between the start page, the talk and the conversation. The last talk is kept on the phone, locked with it, so the app opens at once.
- **Friends' faces** (`core/faces.py`): the phone finds a face, the Pi compares it (38 ms to find, 28 ms for each face) and Cauta greets the person by name, once in three hours. Added in the live camera ("Who's this?"), in Settings > People, or by voice ("this is Mina, remember her"). Kept: the name and up to 6 prints in `~/.local/share/cauta/faces/`. Models: OpenCV YuNet (MIT) and SFace (Apache 2.0), fetched with `python -m core.faces`, which checks their fingerprints. A name is given from a likeness of 0.42 (OpenCV suggests 0.363). Not tried with real faces yet.
- **Ways to install** (Apple's pages, read on 2026-12-23): free account by cable, 7 days; paid program by cable, about a year; TestFlight (paid) without a cable, 90 days for each build. **App Store:** needs a review with a working demo sign-in (rule 2.1), and background sound only for its purpose (2.5.4), so listening for the name all day may be refused. It also has to be useful to people without this Pi. So: first cable, then TestFlight; the store only after a version with a guided set-up for others.
- **First time on a real iPhone:** Xcode writes down the team number (`IDEProvisioningTeamByIdentifier`) only after a project is opened. Developer Mode must be on before installing, and iOS starts the app only after the owner trusts it in Settings > General > VPN & Device Management.
- **Whose voice is it** (2026-12-23): with the copy of the owner's voice Cauta closes its ears while it speaks, because that copy is up to 0.74 like the owner. The deep voice stays below 0.17, so it is the usual voice now (`natural-vox-3`). The limit for "this is the owner" went from 0.4 to 0.3 (short sentences 0.26): of 140 own sentences 1 to 3% stay below it instead of 3 to 17%, and 24 strangers get in 0 to 2% of the time. An approval by voice still needs 0.3.
- **The iPhone's side panel** (`Panel.swift`): swipe from the left edge. Light, memory and the usual settings are the phone's own pages now; the room camera and rare settings are still the web page (`Web.swift`). Every haptic goes through `Touch.swift`. iOS silences haptics while the microphone is open unless `setAllowHapticsAndSystemSoundsDuringRecording` is set.
- **Practice in the simulator:** start it with `-address http://127.0.0.1:PORT` against a stand-in Cauta. It may be signed in to the real Pi, so look before asking or switching anything.
- **Sound on a real iPhone** (2026-12-23): iOS stops the sound engine once when echo removal comes on (`AVAudioEngineConfigurationChange`). The same engine must then be started again (`settle` in `Sound.swift`). Building a new one makes iOS stop it again, for ever: no sound at all, and the screen at 9 pictures a second. The simulator has no echo removal and does not show this. All sound work is on its own queue, shared with the recorder.
- **No sound may get lost** (2026-12-24, `Sound.swift`): when an engine stops, the player reports every waiting piece as "played back", so that report counts only while the engine runs and the player is the same (`round`). A freshly built engine can also stand still without a word from iOS; `mind()` notices it after a second and starts it again.
- **Look inside the real phone:** `phone/probe.sh 30 talk` installs a test build and prints microphone, line, screen and processor use, never the words. Then `phone/install.sh`. Measured on the iPhone 14 Pro: 10 pieces of sound a second, 119 pictures a second, none late, about 10% processor in a talk, 2 to 3% in the background while it waits for its name.
- **The name `rasp5` may not work on the phone** although Tailscale is on (seen 2026-12-23: the Pi could ping the phone in 15 ms, but no traffic from the phone ever came). The number from `tailscale ip -4 rasp5` works in the glasses' QR code and is built into the app from `CAUTA_PI` in `phone/Local.xcconfig`; it does not belong in git. The sign-in page checks the line without a password, says what is wrong, and goes back to the built-in number when the typed one does not answer.
- **When the Pi is away:** the app says so, keeps an unsent question with "Try again", and catches up by itself when the Pi is back. Long talks go on being recorded.
- **Simulator:** `phone/Cauta/` reads pretend sound and pictures from `/tmp/cauta-pretend/` in the simulator only (`say.raw`: 16 kHz, 16 bit, mono).
- **Way of the work:** `core/phone.py` puts a job on the news line (`/news`) of the page whose name starts with `phone-`; the app answers with `POST /phone/<number>`.
