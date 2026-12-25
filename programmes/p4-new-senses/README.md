# Programme 4 · New senses

**Question:** can a person learn a new sense, and does it learn faster when an AI adapts the signal to them?

Status: planned. Nothing has been built or measured yet.

## What is known (read before building)

- **feelSpace belt** (Osnabrück): a belt that buzzes towards north, worn for weeks. Learning seems to go from effort to something more automatic. How this change happens over time is still poorly understood ([2026 preprint, not yet reviewed](https://doi.org/10.12688/f1000research.194397.1)).
- **Feeling where a sound is:** people learned to find sounds by vibration at the wrists, and got better after 30 minutes of training ([Southampton, 2020](https://eprints.soton.ac.uk/443003/2/s41598_020_70379_2.pdf)). Fingertips work too ([2024](https://pmc.ncbi.nlm.nih.gov/articles/PMC11126990)).
- **Neosensory** and others have sold wristbands that turn sound into touch.

So feeling a sound's direction is **not new**. What this programme asks about is the learning, and whether the signal should adapt.

## Experiment 1 · Feel where a sound is

**Idea:** the microphone board already knows the direction of a voice. Turn that into a touch on the left or right, stronger for further to the side.

| Part | First version |
| --- | --- |
| Sensor | reSpeaker Flex on a desk (front half circle only) |
| Feeling | Two small vibration motors, one on each wrist (to buy: two coin motors and a driver) |
| Layer | Fixed rule first. Cauta adapts it only in part B |

**Part A, two days: does it work at all?** Eyes closed, music playing, a voice from one of five places. 40 tries with the touch, 40 without, in mixed order. Point to the place. Measure: correct place, error in degrees, time.

**Part B, two weeks: does it become natural?** 20 minutes a day. Every third day, the same test while counting backwards in sevens. If it only works with full attention, it is a gadget. If it survives the counting, something was learned.

**Part C: does an adapting signal teach faster?** Two groups: the same signal for everybody, or one that Cauta changes from each person's mistakes. This needs volunteers and an ethics check first.

**Written down before the start:** expected result, number of tries, and what would count as a failure.

**Safety:** low strength, a stop button, breaks, never in traffic, healthy skin only. Volunteers agree in writing. Results without names.

## Later, if Experiment 1 teaches us something
- Feel that food is going bad, from the [food sensing prototype](https://github.com/akashchohan/cautalabs-food-model)
- Feel magnetic fields
- Feel something that is not in the world around you: a friend's heartbeat, or the load of a computer
