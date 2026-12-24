# Build brief for the wearable (read first)

The pendant is a microphone, a small speaker and a screen for **Cauta**. It does no thinking: Cauta's core runs on a Raspberry Pi 5 (`../agent/DESIGN.md`). Hardware notes: `README.md`. Decisions: `../../../DECISIONS.md` (D-006, D-018 to D-021).

## How to work
- Edit on the Mac, flash the board from the Mac by USB.
- Build it, then explain it in simple words. No coding exercises.
- Board: Waveshare ESP32-S3-Touch-AMOLED-1.75. Check Waveshare's current docs and pin map before writing code.
- The pendant's program, pins and how to start it: `pendant/README.md`.
- Never put Wi-Fi passwords or tokens in git. Keep them in a git-ignored `secrets.h`.

## Steps
| Step | Done when |
| --- | --- |
| W1 | The screen shows text and responds to touch |
| W2 | Both mics record 5 s to the SD card and it sounds clear |
| W3 | A tone plays on the speaker connector |
| W4 | Hold the screen to talk: audio reaches a test program on the Mac over Wi-Fi, delay measured |
| W5 | The same link points at Cauta on the Pi (needs agent layer L2) |
| W6 | Bone-conduction transducer replaces the speaker (check its power rating first) |
| W7 | Works away from home through the phone |

## Link between the pendant and Cauta

Built on 2026-12-24 (`pendant/`, `../agent/core/pendant.py`). It takes the place of draft v0: no Wi-Fi, so no password on the board. Two ways, the same words: the Mac's USB cable (`../agent/mac/pendant.py`), or Bluetooth LE to the iPhone app (`Pendant.swift`), which passes everything to `/pendant` on the Pi. The cable goes first.

- **To the pendant:** one fact a line, `name words`; a new line inside is written `\n`, parts are divided by tabs. `clock, mood, heard, doing, answer, note, ask, weather, today, light, music, job, devices, hush`. `clock` comes every 10 s and is the sign of life.
- **From the pendant:** `v=1 pendant battery=80 …` says how it is. Lines with `> ` are wishes: `talk 1`, `talk 0`, `yes 7`, `no 7`, `stop`, `seen`, `voice on`, `light 60`, `light off`, `music next`.
- **Sound, both ways:** 16 kHz, 16 bit, mono, 20 ms. On the cable: `F5 AF`, 640 bytes, a check. In the air: packets of 165 bytes (`ear/sound.h`).
- The microphones are open only while a finger holds the screen or the BOOT key, or while it records to its card.
- Changing this means changing `pendant/face.h`, `core/pendant.py` and, for the air, `Pendant.swift`.
