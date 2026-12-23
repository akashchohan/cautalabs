# CautaLabs

Independent research by Akash Chohan on private, on-device AI that extends what a person can do.

CautaLabs is a personal research programme. It is not a company and has no products, customers or sales. Code is Apache-2.0; writing, figures and datasets are CC BY 4.0 unless a folder says otherwise.

## Programmes

| # | Programme | Question | Status |
| --- | --- | --- | --- |
| 1 | [Personal edge AI](programmes/p1-personal-edge-ai/) | Can an assistant whose memory, voice and control stay on hardware I own listen, remember, see and act well enough to use every day? | Active |
| 2 | [Heterogeneous orchestration](programmes/p2-hetero-orchestration/) | Which model should run on which processor (CPU, NPU, GPU) to minimise latency and energy? | Parked |
| 3 | [New compute substrates](programmes/p3-new-substrates/) | Quantum sensing, neuromorphic computing, DNA storage | Reading only |

## Working now: Cauta

[Cauta](programmes/p1-personal-edge-ai/agent/) is a personal assistant whose core runs on a Raspberry Pi 5. It listens and speaks, keeps its own memory, looks through a camera that it can turn, sets reminders, and controls a Mac. Speech recognition and the voice run locally. The thinking is done by Claude or Gemini in the cloud, and the model can be swapped without losing the memory. It is an early personal build, written with the help of AI coding tools. What works and what does not: [progress notes](programmes/p1-personal-edge-ai/agent/docs/PROGRESS.md).

## Programme 1 projects

| Code | Project | What it should produce | Status |
| --- | --- | --- | --- |
| P1.1 | [home](programmes/p1-personal-edge-ai/home/) – desk voice assistant | A voice loop with every stage timed, and word error rate measured against distance | Voice working through the agent; measurements to come |
| P1.2 | [silent-speech](programmes/p1-personal-edge-ai/silent-speech/) – commands nobody can hear | A skin-contact sensor, an open dataset, a fine-tuned speech model, a preprint. Murmur first, then muscle signals (EMG) | Starting: first recordings next |
| P1.3 | [wear](programmes/p1-personal-edge-ai/wear/) – behind-the-ear wearable | Hidden audio out and silent-speech in, linked to the home system | After the P1.2 sensor gate |
| P1.4 | [ring](programmes/p1-personal-edge-ai/ring/) – control ring | Press to wake, double press to stop, hold to mute | Later |
| P1.5 | [agent](programmes/p1-personal-edge-ai/agent/) – action layer | Commands carried out on the Mac; local vs cloud vs router measured | **Working, early** |

## Layout

```
cautalabs/
├── README.md          this page
├── DECISIONS.md       every design decision, with the reason and when to revisit it
├── ROADMAP.md         milestones to mid-2027
├── programmes/        one folder per programme, one subfolder per project
├── shared/            code used by more than one project (audio endpoints, timing, evaluation)
├── hardware/          rig descriptions, wiring, CAD (STEP for editing, 3MF for printing)
├── notes/             lab notebook: dated entries, including failed experiments
└── site/              cautalabs.com (static, deployed by GitHub Actions)
```

## Rules for results

1. A number in a README links to the script and the raw log that produced it.
2. Predictions are written down before an experiment runs, then compared with what happened.
3. Failed and negative results go in `notes/` as well.
4. Datasets and model weights stay out of git. Datasets go to Hugging Face with a dataset card; weights go to Hugging Face or release assets.
5. No personal data in this repository. Recordings released publicly are read prompts only.

## Earlier work

- [modular-odmr-silicon-carbide](https://github.com/akashchohan/modular-odmr-silicon-carbide): low-cost room-temperature ODMR on silicon carbide
- [edge-ai-hardware-benchmark](https://github.com/akashchohan/edge-ai-hardware-benchmark): inference benchmarks on Jetson and Raspberry Pi
- [cautalabs-food-model](https://github.com/akashchohan/cautalabs-food-model): multimodal food quality sensing prototype
