# Cauta necklace: draft plan

Draft of 2026-12-24. Agreed by the author: one necklace, not two pieces, on their own silver chain, battery behind the screen, thin wire from the back of the neck to one ear. Hardware facts: `README.md`. Steps in `CLAUDE.md` stay valid until this is agreed.

**Job in one sentence:** ask, answer and approve without taking out the phone, and without anyone hearing the reply.

## Parts

| Where | What | Does |
| --- | --- | --- |
| Front | Waveshare ESP32-S3-Touch-AMOLED-1.75 | Screen, touch, button, two normal microphones, motion sensor; small speaker only when asked for |
| Behind the screen | The author's 1100 mAh battery, 30.5 x 44 x 9.4 mm, on a plate; vibration motor beside it | A day of use, if the goal below is reached |
| Behind one ear, thin silicone wire | Bone-conduction pad, murmur sensor | Private reply, private command |

The wire winds around the chain to the back of the neck, is held there by a small clip, and goes up as a spiral, so that the head turns freely. The pendant comes off a small holder on the chain (pegs and magnetic pins); chain, holder and ear wire stay on.

Outside it must also carry calls and music, so a small Bluetooth headset module goes in beside the battery (proposed, see `case/README.md`). The ESP32-S3 keeps screen, buttons and vibration.

## Rules

1. Private first: replies go to the bone pad and as short text. The speaker is off unless asked for.
2. Talk by holding the button. No listening for the name on the battery; at home the Cauta Ear and the Mac do that.
3. Screen off by default, because others can read it. Lifting it shows the time and the next thing.
4. Sending, deleting, buying and posting need Yes on the screen. No answer means no.
5. Mute is a state you can see and it stays after a restart.
6. Only the wearer's voice makes tasks. No recording of the people around.
7. It buzzes when the link is lost or the battery is low, and never fails silently.

## Who computes what

- **Necklace:** speech or no speech, mute, screen, later a few murmured commands on the spot.
- **iPhone:** the link, over Bluetooth, in the same way as the Cauta Ear (paired with six digits, 8 KB of sound a second). This replaces Wi-Fi first (W4, W5) and makes W7 (away from home) part of the first version.
- **Pi:** Cauta. **Its own computer on the Mac:** long jobs.

An ESP32-S3 cannot run the assistant. A small command model is realistic: ETH's SilentWear neckband ran 8 commands on the band itself (different chip, 20.5 mW, 27 h from 150 mAh). Silent accuracy fell to 59 % on a new day and rose to 72 % after about 10 minutes of new examples. https://arxiv.org/html/2603.02847v2

## Battery (estimates; measure first)

1100 mAh x 3.7 V = 4.1 Wh, about 900 mAh usable.

| Use | Current assumed | Hours |
| --- | --- | --- |
| Bluetooth streaming all the time | 85 to 125 mA (one forum report with other data, no screen) | 7 to 11 |
| Wi-Fi all the time | 0.3 to 0.5 W (`README.md`) | 7 to 11 |
| Goal: button to talk, screen off, asleep between | 38 mA on average or less | 24 |

Skin contact limit for all-day wear is given as 43 °C (IEC 62368-1, second-hand source); our own target is 40 °C. Battery with a protection circuit only, plus and minus checked, never charged while worn.

## 3D models

In `case/` (nothing printed yet): the necklace, 51.9 mm wide and 23.6 mm thick with the author's battery, or 18.0 mm with a 500 mAh one. Sizes, picture and building steps are in `case/README.md`. The murmur sensor has a place behind the ear but no electronics yet.

## Vibration

The author has a vibration motor module. It stands beside the battery (`case/`), so Cauta can tap: one short for news, two for a question, long for a reminder. It runs from its own driver, never straight from a pin of the ESP32. How strongly it is felt through clothes is tested in N1.

## Steps

The program for N1 to N3 is written (`pendant/`) and waits for the board.

| Step | Done when |
| --- | --- |
| N1 Bench | Screen, touch, button and motion work; current measured in rest, listening and answering |
| N2 Talk | Hold, speak, and the answer shows on the screen through the iPhone, also with the phone locked |
| N3 Useful | Yes/No, reminders, timers, news from Cauta's own computer |
| N4 Wear | Case on the chain; one whole day worn, weight, warmth and battery written down |
| N5 Private reply | Bone pad behind the ear, understood in a street, not heard at 1 m |
| N6 Murmur | 20 commands first, recorded on several days, then the 100 of P1.2 |
| N7 Camera | XIAO ESP32S3 Sense, one picture for each press, with a light. Only if missed in N4 |
