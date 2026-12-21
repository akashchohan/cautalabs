# P1.3 wear · behind-the-ear wearable

Goal: hear and talk to the assistant anywhere, with nothing visible from the front and the ear canal left open to the world. Input is the silent-speech sensor from P1.2; output is described below.

## Output options

| Option | How it works | Visible | Ear canal | Heard by others | Speech quality | Power | Production example |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Bone conduction on the mastoid | Vibrates the skull; reaches the inner ear directly | Small pad behind the ear | Open | Low to medium (the pad also radiates some sound) | Good for speech; weak bass and treble | Higher; needs steady pressure on the skin | Bone-conduction headphones, bone-anchored hearing aids |
| Receiver in the canal | Tiny balanced-armature speaker in the canal on a thin wire | Almost invisible | Partly blocked (an open dome reduces this) | Very low | Best | Lowest | Behind-the-ear hearing aids |
| Open-ear air speaker | Small speaker aimed at the canal from outside | Visible | Open | Highest | Good | Medium | Open-ear earbuds, audio glasses |

**v0: bone conduction.** It keeps the canal open and the transducer is on hand.

**v0 build (first day):** the original ESP32 DevKit as a Bluetooth audio receiver (A2DP sink) → I2S → MAX98357A → bone-conduction transducer. A phone pairs with it like headphones, so any app's voice (including Claude's voice mode) plays through the pad. Use the original ESP32, not the ESP32-S3: the S3 has Bluetooth Low Energy only and cannot receive classic Bluetooth audio. Start at the lowest amplifier gain. Input stays on the phone's microphone until the silent-speech sensor exists.

## Experiment: same side or opposite side

Bone-conducted sound reaches both inner ears. Attenuation across the skull is small at speech frequencies (audiology texts give roughly 0–10 dB, more at high frequencies). Measure word recognition on a fixed word list at a fixed level with the pad on the same side as the listening ear and on the opposite side. If the opposite side works, the listening ear stays completely free.

## Can it really be hidden? Energy first

| Item | Rough figure (measure it) |
| --- | --- |
| ESP32-S3 streaming over Wi-Fi | 0.3–0.5 W average |
| 8 h day at 0.4 W | ≈ 3.2 Wh |
| Small lithium-polymer cells | ≈ 150–250 Wh per litre |
| Cell volume needed | ≈ 13–21 mL |
| A behind-the-ear hearing aid, whole device | ≈ 2 mL, running on a few milliwatts |

An all-day Wi-Fi device does not fit behind an ear. So v0 puts the battery and the ESP32-S3 in a neckband at the back of the neck, and only the bone-conduction pad and the silent-speech sensor sit behind the ear, on thin silicone wire. v1 tries Bluetooth Low Energy to a phone, which needs far less power, to shrink the electronics.

## The echo problem

The output pad and the silent-speech sensor both sit on the skull, so the sensor hears the output loudly.

- v0: half duplex. The sensor is muted while the assistant speaks; a tap or the ring interrupts it.
- v1: echo cancellation using the playback signal as the reference. The path through tissue is short and close to linear at low drive. Measure echo return loss enhancement.

## Materials

TPU for anything touching skin, PETG for housings, silicone cast in printed PETG moulds for sensor coupling. No PLA on wearables.
