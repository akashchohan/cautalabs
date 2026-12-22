# Build brief for the wearable (read first)

The pendant is a microphone, a small speaker and a screen for **Cauta**. It does no thinking: Cauta's core runs on a Raspberry Pi 5 (`../agent/DESIGN.md`). Hardware notes: `README.md`. Decisions: `../../../DECISIONS.md` (D-006, D-018 to D-021).

## How to work
- Edit on the Mac, flash the board from the Mac by USB.
- Teaching mode: explain each step in simple words, say what to do, wait, then check. Leave one important function per step for the author to write.
- Board: Waveshare ESP32-S3-Touch-AMOLED-1.75. Check Waveshare's current docs and pin map before writing code.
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

## Link between the pendant and Cauta (draft v0; the agent uses the same rules)
- One WebSocket from the pendant to the Pi, with a token for that device.
- The ESP32 cannot easily join Tailscale, so the Pi opens a separate port for it on the local network only. It accepts pendant messages and nothing else.
- Audio up: 16 kHz, 16-bit, mono, 20 ms per frame (640 bytes), sent as binary.
- Audio down: the same format, sent in pieces so playback starts before the reply is finished.
- Everything else is JSON text:

```json
{"type": "talk_start"}
{"type": "talk_end"}
{"type": "state", "value": "listening | thinking | speaking | needs_yes"}
{"type": "show", "text": "Reminder set for 6 pm"}
{"type": "answer", "id": "t42.2", "value": "yes"}
```

- Replies go to the device that asked, unless told otherwise.
- v0 is half duplex: the mics are off while the pendant is speaking.
- Changing this section means updating both the pendant and the agent.
