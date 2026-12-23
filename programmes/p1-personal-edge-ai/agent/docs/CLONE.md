# The clone: a model that knows its owner

Goal: Cauta speaks with the owner's voice, knows their habits and way of deciding, later shows their face, and can take over small things such as answering a call. Four parts, each useful by itself.

| Part | What is collected | Where | State |
| --- | --- | --- | --- |
| **Knowing** | facts, projects, habits, what each day was about | Pi: `memory/`, table `seen`; copy in Google Drive, folder `Cauta` | Collecting since 2026-12-23 |
| **Style** | the owner's own sentences: what they said to Cauta, with the sound | Pi: table `commands`, `recordings/words.jsonl` | Collecting since 2026-12-22 |
| **Voice** | 2 minutes of good recordings, five feelings | Mac only | Works; new recordings with `VOICE-RECORDING.md` |
| **Face** | pictures at the desk, later 2 minutes of video | Mac only | Not started |

## Knowing the owner

1. **Now:** every evening Cauta updates "What I've learned about your days" from the diary and the week before. The memory goes along with every new conversation, so each model knows the owner at once.
2. **From about 4 weeks of data:** a page "How you decide": what they choose quickly, what they put off, when they work best, what helps when they are stuck. Each line names the days it comes from, and the owner can correct it. It describes behaviour; it makes no diagnosis.
3. **From about 3 months or 5,000 own sentences:** fine-tune a small open model on the Mac (LoRA with MLX) on the owner's style. It drafts replies as they would write them. Facts stay in the memory, not in the model, because facts change and must be possible to delete.

Test before believing it: hide 20 real decisions or replies, let the model guess them, and compare with a model that knows only the memory page. Keep the trained one only if it wins.

## Faces of friends

1. The owner takes a picture and says who it is. Kept: the name and a face print (numbers), on their own devices.
2. When the live camera is open, a small model at home compares faces and gives the *name* to Cauta. Cloud models get the name, never the face print.
3. Only people who were added, and who agreed, are recognised. Everybody else is "someone". "Forget Mina" removes picture and print.
4. Needs a download (a face model of about 40 MB, licence to be checked) and the author's yes.

## The owner's face

1. A switch in Settings, off at first. While it is on, the webcam takes one picture every 30 minutes when the owner sits there (checked against their own face print), and drops pictures with anyone else in them.
2. Kept on the Mac, never in the cloud or git. A small light on the page shows when the camera is on.
3. After some weeks: 2 minutes of video in good light, reading aloud. Then try an open talking-head model on the Mac. Choose it when it is needed; they change every few months.

## Answering calls for the owner

1. It says in its first sentence that it is the owner's AI assistant. Always, also with their voice.
2. It takes messages and answers from a list the owner allowed. No promises, no payments, no private facts about the owner or others.
3. Afterwards the owner gets a summary, and the reminders that follow from it.
4. An iPhone does not let apps answer normal calls. It needs a phone number from a provider that a program can answer, with call forwarding from the iPhone when the owner does not pick up.

## Rules for all of it

- The owner can see, correct and delete everything, and switch each part off.
- Voice and face leave the house only as finished speech or a finished picture, and only when the owner uses them.
- Nothing of other people is collected without their yes.
