# Roadmap

Dates are targets. Each milestone names the evidence that shows it is done.

| By | Milestone | Evidence |
| --- | --- | --- |
| 2026-12-31 | Repository and cautalabs.com live | Site loads over HTTPS |
| 2027-01-10 | Murmur rig v0 records on the Pi 5 | First 20 murmured sentences, waveform and spectrogram in `notes/` |
| 2027-01-31 | **Murmur gate** | Listening test and signal-to-noise numbers against the thresholds in the murmur README |
| 2027-01-31 | Home voice loop v1 on the mic array | End-to-end and per-stage latency for 50 spoken turns |
| 2027-02-28 | Command set v0 (about 100 commands) and murmur dataset v0 (own voice, read prompts) | Whisper baseline: command accuracy and word error rate, zero-shot, per model size |
| 2027-03-31 | Murmur fine-tune results | Learning curve against minutes of training audio, tested on unseen sessions; command accuracy with babble at 60, 70 and 80 dB SPL |
| 2027-03-31 | Home voice loop v2: full-band speech out, echo cancellation, barge-in | Barge-in success rate, echo return loss |
| 2027-04-30 | Release: dataset, model, preprint, demo video | Hugging Face dataset and model cards, preprint link |
| 2027-06-30 | Wear v0: behind-the-ear output and murmur input, relayed to home | Latency and battery life measured |
| 2027-09-30 | Silent speech stage 2: surface EMG on silently mouthed commands | Command accuracy on the same command set, compared with murmur |
