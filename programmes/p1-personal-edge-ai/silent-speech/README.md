# P1.2 silent speech · commands nobody can hear

## Goal

Give my assistant commands without anyone around hearing that I said anything, in a quiet room or a loud one, and have them carried out. The sensor sits on my skin, so it also hears only me.

## The ladder

| Stage | What I do | What the sensor picks up | Heard by others | Sensor | When |
| --- | --- | --- | --- | --- | --- |
| 1 · Murmur | Speak with almost no breath and no voice | Vibration through the soft tissue behind the ear | Barely | Microphone coupled to the skin | Now |
| 2 · Silent mouthing | Move lips, tongue and jaw with no air | Muscle activity, no sound at all | No | Surface EMG on jaw, chin and neck | After the stage 1 release |
| 3 · Reduced articulation | Barely move | Weaker muscle activity | No | Surface EMG | Open research question |

Each stage keeps the same command set and the same evaluation, so the results line up.

## Main experiment: does the assistant's context help it understand murmur?

**Claim to test:** a recogniser trained on murmur and given the assistant's context carries out more silent commands correctly than general speech recognition, and makes fewer wrong actions.

Context means what the assistant already knows: the app in front, the last request, contact names, open reminders, time of day. If it cuts 100 likely commands to 10, the choice falls from 6.6 bits to 3.3 bits, so a weak signal has less work to do.

The same recordings go through every system:

| System | Trained on murmur | Command list | Live context |
| --- | --- | --- | --- |
| A. Whisper as published | No | No | No |
| B. A large cloud speech service | No | No | No |
| C. A or B, whichever is better, with the command list | No | Yes | No |
| D. Fine-tuned model | Yes | Yes | No |
| E. Fine-tuned model inside Cauta | Yes | Yes | Yes |

- D minus C shows what training adds. E minus D shows what context adds.
- The recognised text from each system also goes to the same assistants (Cauta and at least one other), so hearing and acting are judged separately.
- **Measure:** command carried out correctly, wrong action taken, "please repeat" rate, and time from the end of the murmur to the action. Test quiet and at 60, 70 and 80 dB SPL of babble.
- **Fair test:** same audio, same commands, unseen sessions, settings fixed before the test. Report where others win. Send only prompted test recordings to a cloud service.
- **Limit:** one speaker shows it works for one person. Add 3 to 5 volunteers, with consent, before claiming more.
- **When unsure:** Cauta shows or says its best guess and asks. It never guesses on sending, deleting or paying.

## Three properties that come from physics, not software

1. **Works in noise.** Airborne sound loses about 30 dB getting into tissue (the impedance table below), so a skin sensor is largely deaf to the room. This is why throat microphones are used in aircraft, on motorcycles and by the military. Test: play café babble from the MR4 at 60, 70 and 80 dB SPL and compare command accuracy with the room mic array.
2. **Hears only the wearer.** Another person's voice reaches the sensor through the air and takes the same 30 dB loss. Speaker verification comes from where the sensor is. It still needs on-body detection, so it never acts after being taken off.
3. **Private both ways.** Paired with bone-conduction output (P1.3), I murmur a command and the reply goes straight into my ear.

## Commands first, dictation later

Choosing one of 128 commands carries log₂ 128 = 7 bits. An open 10-word sentence carries roughly ten times that. On a weak, noisy signal a closed command set is far easier to get right, and the assistant can read the command back in my ear before acting. That is how production voice systems work: they map speech to intents and slots, and AlterEgo (MIT, 2018) also used a limited vocabulary.

- **Command set v0:** about 100 commands with slots ("remind me at {time} to {task}", "message {person} {text}", "next", "stop"), written in `commands.yaml`.
- **Main metric:** command accuracy (intent and slots both right) and false triggers per hour. Word error rate is reported too.
- **Safety:** anything that sends, deletes, buys or posts is read back and needs a yes (Programme 1 rules).

## Stage 2 and 3 notes (EMG, not started)

- Surface EMG is tens of microvolts to a few millivolts, with most energy between about 20 and 450 Hz: sample at 1 kHz or more through a biopotential front end (instrumentation amplifier with high common-mode rejection; ADS1299-class boards are common).
- **Electrical safety:** electrodes on the skin are only ever connected to battery-powered electronics. Never wire them to a mains-powered computer without a USB isolator or a wireless link.
- Electrodes on the face are visible; under the chin and on the neck are the places to try hiding them. Measure what that costs in accuracy.
- Work to read first: Gaddy and Klein (2020), digital voicing of silent speech from EMG, with an open dataset; the EMG speech recognition work of Schultz and Wand (KIT); Kapur et al. (2018), AlterEgo. Verify the references before citing them.

---

# Stage 1 · Murmur

Non-audible murmur (NAM) is speech articulated with very little breath and no vocal-fold vibration. Someone a metre away hears almost nothing, but the vibration still travels through the soft tissue of the head and neck. Nakajima and colleagues picked it up in 2003 with a "stethoscopic" microphone held on the skin just below the mastoid bone, behind the ear, and recognised it with a recogniser adapted to that signal.

Large pretrained speech models such as Whisper are trained on air-conducted speech, and as far as I know almost no body-conducted murmur is in their training data. Stage 1 asks whether a sensor costing under £10, plus a small amount of personal data, makes murmur a usable command input, and releases the data so others can check.

## Research questions

Write the prediction in the last column **before** running each experiment.

| # | Question | Measured by | My prediction |
| --- | --- | --- | --- |
| RQ1 | Does a low-cost sensor capture murmur well enough for a person to understand it? | Listening test, signal-to-noise ratio | |
| RQ2 | How badly does Whisper do zero-shot, and how fast does word error rate fall as personal training audio is added? | Word error rate against minutes of training audio | |
| RQ3 | Which sensor design gives the lowest error per pound and per milliwatt? | Word error rate by sensor, same prompts | |
| RQ4 | Does it run on the edge fast enough for conversation? | Real-time factor and latency on jetson1 | |
| RQ5 | How private is it really? | Sound level and a listener's transcription at 0.5 m and 1 m | |
| RQ6 | Does it keep working in a loud room, and how does it compare with the room mic array? | Command accuracy with babble at 60, 70 and 80 dB SPL | |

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

- **Prompts:** the command set (`commands.yaml`, each command several times with different slot values) plus CC0 sentences from the Mozilla Common Voice text corpus (check the licence of the exact file used).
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
- A one-minute demo video: murmuring a request in a noisy room while a second person 1 m away hears nothing, and the task gets done.

## Related work (from memory; verify every reference before citing)

- Nakajima, Kashioka, Shikano, Campbell (2003). Non-audible murmur recognition input interface using stethoscopic microphone attached to the skin. ICASSP.
- Toda, Shikano (2005). NAM-to-speech conversion with Gaussian mixture models. Interspeech.
- Denby et al. (2010). Silent speech interfaces. Speech Communication.
- Kapur, Kapur, Maes (2018). AlterEgo: a personalized wearable silent speech interface. IUI.

Search terms for the literature review: non-audible murmur, NAM microphone, silent speech interface, body-conducted speech recognition, bone-conducted speech fine-tuning, whisper-to-normal speech conversion.
