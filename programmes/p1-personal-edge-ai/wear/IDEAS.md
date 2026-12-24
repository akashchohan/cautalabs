# Ideas: what to build with these parts and use every day

Researched on 2026-12-24. This is a list to choose from, nothing here is agreed. Hardware facts: `README.md`. Plan for the necklace: `PENDANT.md`.

**What owners report, in short:** people keep using small, sure things: a note, a reminder, a timer, a light. They stop wearing devices that record everything. So each idea below does one job.

How to read the evidence: "one person" means a single report. "Maker's claim" means nobody else checked it. Where no link is given, the reason is my own thinking. Effort: small = an evening or two, medium = one to two weeks, large = a month or more (estimates).

## The ideas

### Now, with what is on the desk

| # | Idea | Parts | Why it helps every day | Effort | Main risk or limit |
| --- | --- | --- | --- | --- | --- |
| 1 | **Press, speak, done.** Hold a button, say one sentence, and Cauta files it as a note, reminder, list item or timer | Waveshare board, iPhone app, Pi. Can be tried first with the ring and glasses | A ring that does only this is still used after "a few months" by [one reviewer](https://techcrunch.com/2026/12/05/pebbles-75-ring-puts-ai-agents-at-your-fingertips/). [Another](https://www.bgr.com/2317585/pebble-index-01-review/) made 10 to 15 recordings a day for two weeks | Medium | Wrong words. [A third reviewer](https://gizmodo.com/index-01-ring-review-2000850987) found it useful after a month but did not depend on it. Always show the text that was understood |
| 2 | **Yes or No on the chest.** When Cauta wants to send, buy, delete or post, the pendant shows the exact action and two big fields | Waveshare board, iPhone app, Pi | Cauta's jobs stop at every risky step. A quick answer keeps them moving without the phone | Medium | A wrong touch. Hold for Yes, tap for No, and no answer means No |
| 3 | **Desk stand first.** Before it is worn, the board stands on the desk on its cable: next reminder, running timer, state of the long job, lamp control, mute | Waveshare board, USB cable, 3D printer, WiZ lamps | Useful before the battery and case are solved. In a [forum thread](https://community.home-assistant.io/t/what-are-you-using-voice-control-for-on-a-regular-basis/625159) one person finds a wake word slower than a button, and 8 of 12 use voice for lights | Small to medium | A still picture can mark an AMOLED screen. Dim it and move the picture |
| 4 | **Three quiet moments.** News from Cauta comes in three bundles a day. Only a due reminder, a needed Yes and a named person may break in | Pi, glasses, iPhone, later the pendant | In a [field experiment with 237 people](https://scholars.duke.edu/display/pub1402953), three bundles a day gave better attention and mood. No notifications at all gave more anxiety | Small | Something urgent waits. Keep a list of what may break in |
| 5 | **Wake-up light.** The lamps rise slowly for 30 minutes before the alarm, then the glasses or the page show the first thing of the day | WiZ lamps, Pi | Three small studies found people less sleepy after waking: [16 people](https://doi.org/10.1111/j.1365-2869.2010.00828.x), [8 people](https://doi.org/10.1007/s00421-014-2831-z), and a [study at home](https://doi.org/10.3109/07420528.2010.496912) with two weeks for each setting (via PubMed) | Small | The subjects had trouble waking up. A normal lamp may be too weak. Keep a real alarm |
| 6 | **Answer the long job while walking.** Cauta's own computer asks one question, you hear or read it, and answer in one sentence | iPhone app, glasses, any headphones, later the pendant | [One developer](https://news.ycombinator.com/item?id=48965748) does this on a bicycle with a bone-conduction headset and a coding agent | Small to medium | Long answers are hard to follow by ear. One question at a time |
| 7 | **Captions in the glasses.** The Cauta Ear stands on the table, the glasses show what is said, also translated | Cauta Ear, iPhone app, G2 glasses | Helps in noise, with accents and with weak hearing. [One reviewer](https://9to5google.com/2026/02/19/review-even-realities-g2-smart-glasses/) liked live text on the G2, and it worked better with the phone as microphone. A table microphone may help more: test it | Medium | Other people's words. Ask first, keep nothing unless they agree |
| 8 | **Sunday sorting.** Once a week Cauta shows the week's notes. Keep, do or drop, in five minutes | Pi, web page or iPhone | [One owner](https://thoughts.jock.pl/p/limitless-pendant-eu-ban-what-i-did-with-voice-data) recorded for six months and called about 10 % valuable. [Another person](https://news.ycombinator.com/item?id=47132133) runs a personal agent for six months with a very small core memory and a searchable archive | Small | It becomes a chore. Show at most 20 items |
| 9 | **A second home for the memory.** The 2014 desktop takes an encrypted copy every night, and once a month Cauta proves that it can be restored | Ubuntu desktop, Pi | Everything above depends on the Pi's data. [restic](https://github.com/restic/restic) does this (BSD-2 licence) | Small | Old disk, power use, a lost key. Wake it only for the copy and check the disk's health first |
| 10 | **Cable-out evening.** With the internet unplugged, notes, timers, reminders and lamps must still work | Pi, Jetson, Mac, lamps | [Limitless ended its service in the EU, the UK and other places](https://techinformed.com/meta-acquires-limitless-pendant-users-moved-to-free-unlimited-plan/) within weeks of being sold | Medium | A local model understands less. Say clearly "offline, only simple things" |

### With one cheap extra part

Prices were read on the shop page on 2026-12-24, without delivery or tax. "Not checked" means look before buying.

| # | Idea | Parts | Why it helps every day | Effort | Main risk or limit |
| --- | --- | --- | --- | --- | --- |
| 11 | **Three silent taps.** One short buzz = done, two = needs a Yes, one long = link or battery lost | Pendant, plus a [motor (1.95 dollars)](https://www.adafruit.com/product/1201) and a [driver board (7.95 dollars)](https://www.adafruit.com/product/2305) | No sound and no look. In [a test with 12 people](https://arxiv.org/abs/1811.03888), five patterns were told apart about 90 % of the time | Small | That was a wristband with four motors, not a necklace. The [Waveshare parts list](https://docs.waveshare.com/ESP32-S3-Touch-AMOLED-1.75) shows no motor, so the buzz in `PENDANT.md` needs this part |
| 12 | **Private reply.** A bone pad speaks one short sentence that only you hear | Bone-conduction transducer, ESP32 DevKit, plus an [amplifier (5.95 dollars)](https://www.adafruit.com/product/3006) if none is there | The ear stays open. [Two people on Hacker News](https://news.ycombinator.com/item?id=31935082) like that on the street and at home. A phone can use the pad like headphones: [ESP32-A2DP](https://github.com/pschatzmann/ESP32-A2DP) (Apache-2.0) | Small to test, medium to wear | Others may hear it. I found no good measurement at 1 m. Same Hacker News thread: worse sound than normal headphones |
| 13 | **Bedside button.** One big button in the dark: press = lamps off and good night, hold = note, twice = what is first tomorrow | Pico 2 W, plus a big push button (not checked) | No bright screen and no talking at night | Small | One more thing on Wi-Fi. It must show at once whether the press arrived |
| 14 | **The room knows that you are there.** Light comes on when you enter and stays while you sit still. Cauta speaks only when somebody is in the room | Pico 2 W, WiZ lamps, plus a presence sensor (not checked) | [One forum user](https://community.home-assistant.io/t/what-are-you-using-voice-control-for-on-a-regular-basis/625159) hardly needed voice once such rules worked | Medium | [One owner](https://news.ycombinator.com/item?id=38477371) needed two sensors: a quick one for entering, a radar one for sitting still |

### Later, research

| # | Idea | Parts | Why it helps every day | Effort | Main risk or limit |
| --- | --- | --- | --- | --- | --- |
| 15 | **Whisper before murmur.** Hold the pendant near the mouth and whisper any sentence | Pendant microphones, Mac or Jetson | Works with any words, not only a list. In [one paper](https://arxiv.org/abs/2407.21211) word errors on whispered speech fell from 18.8 % (Whisper) to 9.2 % with a specially trained model | Medium | Studio-like recordings, not a street. People next to you still hear a whisper |
| 16 | **Twenty murmured commands.** A sensor on the skin behind the ear, a fixed list, and Cauta's knowledge of what is likely now | Skin microphone (P1.2), Jetson or Mac for training | The real difference of this project: a command nobody hears. A [nose-pad sensor with a microphone](https://arxiv.org/abs/2603.10324) improved recognition of very quiet speech | Large | It changes from day to day. A [neckband with muscle sensors](https://arxiv.org/html/2603.02847v2) got 77.5 % on 8 silent commands, but 59.3 % in a new session (4 people) |
| 17 | **Knowing when to speak.** Cauta learns from your own answers when a reminder is welcome | Pi, motion sensor, diary, presence from idea 14 | [A three-week study with 13 people](https://doi.org/10.1145/3494965) could predict if somebody would respond, right 71.6 % of the time | Large | Wrong about 3 times in 10. Use it only to delay small things, never for the urgent ones |

## The five I would do first and why

1. **Desk stand (3).** It gives daily use of the board in the first week. It also tests screen, touch, microphones and link before a case is printed.
2. **Press, speak, done (1).** It has the best evidence from people who wore something for weeks or months. It is also step N2 of the necklace.
3. **Yes or No (2).** This is what a phone reminder app cannot do. It makes the long jobs on Cauta's own computer useful away from the desk.
4. **Three quiet moments (4).** It is only software, and it has the largest experiment behind it. Without it, a pendant is one more thing that disturbs.
5. **Private reply, as a one-evening test (12).** Silent output is a main goal, so learn early if the pad is good enough. Try two places: on the bone behind the ear, and on the cheek side just in front of the ear opening. In a [study with 11 people](https://doi.org/10.1177/23312165221130185) (via PubMed) the front place (the condyle) was best for hearing and understanding speech. `README.md` plans the place behind the ear, so this can change the shape of the wearable. A second person stands at 1 m and writes down what they hear.

The wake-up light (5) fits into any free evening.

**A simple test for each:** count its uses for two weeks. If the count is under three a day and nobody misses it, take it out.

## What not to build and why

- **A pendant that records all day.** One owner stopped wearing it with friends, then in small meetings, then left it on the desk ([report after six months](https://thoughts.jock.pl/p/limitless-pendant-eu-ban-what-i-did-with-voice-data)). Another forgot to take it along [after a few weeks](https://news.ycombinator.com/item?id=44057370). A reporter with four devices found [the asking for consent not worth it](https://www.nbcnews.com/tech/tech-news/wore-bunch-ai-devices-was-probably-overkill-rcna263705). Laws on recording others differ by country.
- **A camera in the first version.** The same reporter got a wrong plant name from camera glasses. A camera also costs battery and trust. The iPhone already has one.
- **A name that wakes it, on the battery.** The microphones would always be on. Even on mains power one owner of three Home Assistant voice boxes missed [under 5 % in a quiet room and 20 to 25 % beside a kitchen hood](https://botmonster.com/smart-home/home-assistant-voice-preview-edition-review/). A button does not miss.
- **Many taps and swipes.** A [review of the G2 glasses and ring](https://engadget.com/2288658/even-realities-g2-smart-glasses-review) says taps were read as swipes and the other way round, until the reviewer no longer wanted to use the menus. Use hold, one tap, and Yes or No.
- **Free silent speech as a first feature.** The neckband above knows 8 commands. AlterEgo reports [about 90 %, but this is a maker's claim](https://tech.yahoo.com/wearables/articles/world-first-telepathy-device-lets-165803590.html). I saw it only in a search result, the page did not open. I found no independent test.
- **A pendant that chats through a loudspeaker.** Everyone hears it, and the phone answers just as fast (the NBC reporter's finding for two devices).
- **Anything that dies with one company.** Keep notes as plain files at home, with an export that is tested.

## Open projects to learn from

Licences were read on GitHub on 2026-12-24. Read them for ideas; copy no code without a decision.

| Project | Close to our parts | Licence |
| --- | --- | --- |
| [Waveshare examples](https://github.com/waveshareteam/ESP32-S3-Touch-AMOLED-1.75) | The exact board | Apache-2.0 |
| [xiaozhi-esp32](https://github.com/78/xiaozhi-esp32) | Voice assistant that runs on this board. Its maker's set-up needs the internet | MIT |
| [Omi](https://github.com/BasedHardware/omi) | Pendant and phone app | MIT |
| [Pebble mobile app](https://github.com/coredevices/mobileapp) | The app behind the note ring | GPL-3.0: our code would have to be GPL too if we copied it |
| [SilentWear](https://github.com/pulp-bio/SilentWear) | The 8-command neckband | Apache-2.0 for the code; check the data separately |
| [Linux Voice Assistant](https://github.com/OHF-Voice/linux-voice-assistant) | Room microphone on a Pi. It replaces Wyoming Satellite, which is no longer maintained | Apache-2.0 |
| [openWakeWord](https://github.com/dscripka/openWakeWord) | Wake words | Code Apache-2.0, ready models only for non-commercial use |
| [MentraOS](https://github.com/Mentra-Community/MentraOS) | Apps for smart glasses | Apache-2.0 |

## Sources and how sure they are

**Not reached:** Reddit refused automatic reading, and the archives I tried did not answer. So there is no Reddit evidence here, although it was wanted first. Owner reports come from Hacker News, the Home Assistant forum and blogs. I found no long-term owner report on the G2 glasses.

- **Long use, one person each:** note ring after a few months (TechCrunch) and about a month (Gizmodo); Limitless pendant after six months ([blog](https://thoughts.jock.pl/p/limitless-pendant-meta-acquisition-ai-wearable-lessons)); Home Assistant voice boxes after 15 months (Botmonster, own observations without a test method).
- **Short use:** BGR (two weeks), NBC (a few days), 9to5Google (about a week or more), Engadget (time not given).
- **What people do with voice:** 259,164 commands from 170 homes: music, search, then lights and other devices ([Ammari and others](https://doi.org/10.1145/3311956), [summary by Mozilla](https://blog.mozilla.org/ux/2019/12/how-people-really-really-use-smart-speakers/)). In 88 of these homes people [rarely tried new topics](https://doi.org/10.1145/3264901) over an average of 110 days. The data is from 2015 to 2017.
- **Studies read only as summary (abstract):** notification bundles, bone-pad placement, dawn light, vibration patterns, whispered speech, nose-pad sensor, proactive speaker. SilentWear was read as a full page.
- **Small studies:** 8 to 16 people for dawn light, vibration, bone pad and proactive speaker, 4 for the neckband. They show what is possible, not what will happen for one person.
- **To measure ourselves:** how far the bone pad can be heard, if it can be driven by the Waveshare speaker output (check its resistance and power rating first), and battery hours.
