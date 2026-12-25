# CautaLabs

## Evolution is slow. We're not waiting.

**CautaLabs builds new human abilities, and tests whether people can really learn them.**

A bat hunts by echo. A bird finds north. Most people can do neither, and evolution will not change that in a lifetime. But the brain is good at learning new signals, so a sensor, a way to feel it, and practice may be enough for an ability that nobody was born with. We build these one at a time and measure whether they become natural.

| Direction | The question |
| --- | --- |
| **Sense** | Can we feel what our bodies cannot? |
| **Act** | Can we do things without hands or voice? |
| **Remember** | Can we keep and find more than one head can hold? |

CautaLabs is an independent research lab run by one person, [Akash Chohan](https://www.akashchohan.com/). It is not a company. Code is Apache-2.0; writing, figures and datasets are CC BY 4.0 unless a folder says otherwise.

## Where things stand

| | What it is | Status |
| --- | --- | --- |
| **[Cauta](https://github.com/akashchohan/Cauta)** | The lab's own AI and main tool, with ears, eyes, a voice and its own memory. Claude or Gemini can be swapped behind it | Early beta. Works every day for its author; nobody else has set it up yet |
| **[New senses](programmes/p4-new-senses/)** | Experiment 1: feel where a sound comes from, and find out whether that becomes natural | Planned, next |
| **[Twin](https://github.com/akashchohan/Twin)** | A small tool made along the way: two accounts of the same Mac app at the same time | Public beta. Free and open source |

The full vision and the promises to people who take part are in [VISION.md](VISION.md). Tests and results are in [BENCHMARKS.md](BENCHMARKS.md).

## Cauta, the lab's assistant

Cauta's core runs on a Raspberry Pi 5. It listens and speaks, keeps its own memory, looks through a camera that it can turn, sets reminders, and controls a Mac. Speech recognition and the voice run locally. The thinking is done by Claude or Gemini in the cloud, so parts of its memory are sent to them when they answer.

**Where it is going:** sensors make far more data than a person can feel. Cauta is being built as the layer between the signal and the body: it decides what matters now, turns it into one simple feeling, sound or picture, and changes that as the person learns. This part does not exist yet.

It is written with the help of AI coding tools. What works and what does not: [its own page](https://github.com/akashchohan/Cauta).

## Research programmes

| # | Programme | Question | Status |
| --- | --- | --- | --- |
| 1 | [Personal edge AI](programmes/p1-personal-edge-ai/) | Can an assistant whose memory, voice and control stay on hardware I own listen, remember, see and act well enough to use every day? | Active |
| 2 | [Heterogeneous orchestration](programmes/p2-hetero-orchestration/) | Which model should run on which processor (CPU, NPU, GPU) to minimise latency and energy? | Parked |
| 3 | [New compute substrates](programmes/p3-new-substrates/) | Quantum sensing, neuromorphic computing, DNA storage | Reading only |
| 4 | [New senses](programmes/p4-new-senses/) | Can a person learn a new sense, and faster when an AI adapts the signal? | **Next** |

### Programme 1 projects

| Code | Project | What it should produce | Status |
| --- | --- | --- | --- |
| P1.1 | [home](programmes/p1-personal-edge-ai/home/) – desk voice assistant | A voice loop with every stage timed, and word error rate measured against distance | Voice working through the agent; measurements to come |
| P1.2 | [silent-speech](programmes/p1-personal-edge-ai/silent-speech/) – commands nobody can hear | A skin-contact sensor, an open dataset, a fine-tuned speech model, a preprint. Murmur first, then muscle signals (EMG) | Starting: first recordings next |
| P1.3 | [wear](programmes/p1-personal-edge-ai/wear/) – behind-the-ear wearable | Hidden audio out and silent-speech in, linked to the home system | After the P1.2 sensor gate |
| P1.4 | [ring](programmes/p1-personal-edge-ai/ring/) – control ring | Press to wake, double press to stop, hold to mute | Later |
| P1.5 | [agent](programmes/p1-personal-edge-ai/agent/) – action layer, now [Cauta](https://github.com/akashchohan/Cauta) | Commands carried out on the Mac; local vs cloud vs router measured | **Working, early** |

## Layout

```
cautalabs/
├── README.md          this page
├── VISION.md          the vision, the promises and the release list
├── BENCHMARKS.md      how the tools are tested against others, and the results
├── projects.json      every project with its status; the website and portfolio read it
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
