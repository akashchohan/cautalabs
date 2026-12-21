# hardware

## Programme 1 rig

| Item | Role |
| --- | --- |
| MacBook Pro M1 Max, 64 GB, 32-core GPU | Large language model, computer use, development, small training runs (MLX) |
| RTX 4090 desktop (borrowed, when idle) | Training and fine-tuning |
| Philips Evnia 49" (Mac) | Own work |
| HP 1080p (Mac) | Agent workspace: its browser, logs, approval prompts |
| MSI 1080p (Pi) | Assistant's face: status, replies, graphs, reminders |
| Raspberry Pi 5 8 GB + AI HAT+ (Hailo-8) | Coordinator: wake word, audio I/O, camera, screens |
| 2 × Jetson Orin Nano Super 8 GB (JetPack 6.2, MAXN SUPER) | jetson1: speech-to-text. jetson2: language model, memory, speech synthesis |
| reSpeaker Flex XVF3800, linear 4-mic | Room capture: beamforming, echo cancellation, direction of arrival |
| UGREEN USB DAC + Edifier MR4 | Full-band speech output |
| EMEET PIXY PTZ webcam | Vision, turns towards the speaker |
| Gigabit switch, 256 GB USB SSD, Tailscale | Network and storage |
| ESP32-S3 boards, INMP441 mics, MAX98357A amps, bone-conduction transducer, Pi Zero 2 W, LiPo cells | Wearable and murmur sensor |
| Bambu Lab A1 | PETG housings, TPU skin contact |

## Conventions

- One folder per part: `hardware/<project>-<part>/` with `README.md` (what it is, wiring, photos), `*.step` (editable CAD) and `*.3mf` (print-ready, with settings).
- Wiring as a table: from pin → to pin → signal → notes.
- Every print records material, nozzle, layer height and infill in its README.
