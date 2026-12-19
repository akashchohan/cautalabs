# P1.2 murmur · talking to the assistant without being heard

## The idea

Non-audible murmur (NAM) is speech articulated with very little breath and no vocal-fold vibration. Someone a metre away hears almost nothing, but the vibration still travels through the soft tissue of the head and neck. Nakajima and colleagues picked it up in 2003 with a "stethoscopic" microphone held on the skin just below the mastoid bone, behind the ear, and recognised it with a recogniser adapted to that signal.

Speech recognition has changed since then. Large pretrained models such as Whisper are trained on air-conducted speech, and as far as I know almost no body-conducted murmur is in their training data. This project asks whether a sensor costing under £10, plus a small amount of personal data, can make murmur a usable input to a private assistant, and releases the data so others can check.

## Research questions

Write the prediction in the last column **before** running each experiment.

| # | Question | Measured by | My prediction |
| --- | --- | --- | --- |
| RQ1 | Does a low-cost sensor capture murmur well enough for a person to understand it? | Listening test, signal-to-noise ratio | |
| RQ2 | How badly does Whisper do zero-shot, and how fast does word error rate fall as personal training audio is added? | Word error rate against minutes of training audio | |
| RQ3 | Which sensor design gives the lowest error per pound and per milliwatt? | Word error rate by sensor, same prompts | |
| RQ4 | Does it run on the edge fast enough for conversation? | Real-time factor and latency on jetson1 | |
| RQ5 | How private is it really? | Sound level and a listener's transcription at 0.5 m and 1 m | |

## Why the coupling material matters (first principles)

Sound crossing from one material to another keeps a fraction T = 4·Z₁·Z₂ / (Z₁ + Z₂)² of its intensity, where Z is acoustic impedance.

| From → to | Z₁ (Rayl) | Z₂ (Rayl) | T | Loss |
| --- | --- | --- | --- | --- |
| Soft tissue → air | ≈ 1.6 × 10⁶ | ≈ 415 | ≈ 0.001 | ≈ 30 dB |
| Soft tissue → silicone rubber | ≈ 1.6 × 10⁶ | ≈ 1.0 × 10⁶ | ≈ 0.94 | ≈ 0.3 dB |

This plane-wave estimate overstates the loss for a small sealed air cavity, which at low frequencies works as a pressure chamber rather than a free interface. That difference is why sensors S1 and S2 below are worth comparing rather than assuming.

## Sensors

| ID | Design | Parts | Notes |
| --- | --- | --- | --- |
| S1 | MEMS mic (INMP441) over a small sealed air cavity against the skin ("bell") | INMP441, TPU cup, silicone tape | I2S straight into the Pi 5. Quickest to build |
| S2 | MEMS mic potted in soft silicone ("embedded") | INMP441, silicone cast in a printed PETG mould | Closest to the original NAM design |
| S3 | Piezo disc contact pickup (optional) | 15 mm piezo disc, high-impedance preamp | Cheapest; needs an analogue front end |
| S4 | Accelerometer (optional) | LSM6DSO32 at 6.66 kHz output rate (≈ 3.3 kHz bandwidth) | Telephone-band only; noise floor may be too high for murmur |

Rig v0: INMP441 on the Pi 5's I2S pins (GPIO 18 clock, 19 frame, 20 data in), L/R pin to ground, 3.3 V. Driver overlay for a generic I2S MEMS mic on Pi 5: check the current Raspberry Pi OS overlay list before wiring. Capture at 16 kHz, 32-bit, keep one channel.

Placement: skin just below the mastoid, behind the ear. Hold with a soft band or medical silicone tape. Record the placement in every session's metadata.

## Gate (by 2027-01-31)

Proceed to the dataset only if, with S1 or S2, sitting still in a quiet room:

1. A second listener who has not seen the text writes down at least **70 %** of the words in 20 murmured sentences.
2. Speech frames are at least **10 dB** above the sensor's noise floor.
3. A person 1 m away cannot repeat the sentence.

These are starting thresholds; adjust them once after the first recordings and log the change in `DECISIONS.md`. If the gate fails, fall back to quiet voiced speech through a throat or jaw contact sensor (decision D-005).

## Data protocol

- **Prompts:** CC0 sentences from the Mozilla Common Voice text corpus (check the licence of the exact file used), plus about 200 assistant commands I write myself.
- **Session** = one placement of the sensor. Log: sensor ID, placement, band tension, posture, activity, room, time.
- **Conditions per prompt:** murmur (sensor), whisper (sensor + air mic), normal voice (sensor + air mic). This gives paired recordings for later work on converting murmur to audible speech.
- **Format:** 16 kHz FLAC plus a JSON sidecar per utterance.
- **Splits by session, never by utterance.** Placement changes between sessions; a random utterance split would leak placement into the test set and flatter the results.
- **Size:** v0 = 30 min of murmur; v1 = 2 h. At about 4 s per sentence, 2 h is about 1,800 sentences, or roughly 5 h of recording sessions.

## Models

1. **Baseline:** Whisper tiny, base and small, zero-shot, on held-out sessions. Report word and character error rate after text normalisation.
2. **Fine-tune:** LoRA (and full fine-tuning for tiny and base) at 5, 15, 30, 60 and 120 min of training audio. Augment with recorded body and room noise and gain changes.
3. **Deploy:** an INT8 build on jetson1. Report real-time factor and latency to the final word.

Compute: tiny and base can train slowly on a Jetson or the Mac; small with LoRA wants a GPU with roughly 16–24 GB. Check current cloud GPU prices before budgeting.

## Release

- Dataset card: single speaker, consent, read prompts only, known limits (placement sensitivity, seated only).
- Model card with the learning curve and failure cases.
- Preprint (arXiv eess.AS or cs.SD). First-time submitters may need an endorsement; arrange this early.
- A one-minute demo video: murmuring a request while a second person 1 m away hears nothing.

## Related work (from memory; verify every reference before citing)

- Nakajima, Kashioka, Shikano, Campbell (2003). Non-audible murmur recognition input interface using stethoscopic microphone attached to the skin. ICASSP.
- Toda, Shikano (2005). NAM-to-speech conversion with Gaussian mixture models. Interspeech.
- Denby et al. (2010). Silent speech interfaces. Speech Communication.
- Kapur, Kapur, Maes (2018). AlterEgo: a personalized wearable silent speech interface. IUI.

Search terms for the literature review: non-audible murmur, NAM microphone, silent speech interface, body-conducted speech recognition, bone-conducted speech fine-tuning, whisper-to-normal speech conversion.
