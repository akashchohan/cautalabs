# Brief for cautalabs.com

Wording comes from `VISION.md`. Projects and their status come from `projects.json`. If this brief and `VISION.md` differ, `VISION.md` wins.

## The feeling
White, quiet, very large letters, and one living green shape. A visitor should *feel* the idea in five seconds, before reading about it.

- **Background:** white. Lots of empty space. One idea on each screen.
- **Letters:** one typeface, very large (the main line fills the width of the screen). Dark green-black `#071c14`.
- **Green:** Cauta's own colours, `#0fc79a` to `#33f29e` to `#a3f56a`, only for the living shape and for signals. These greens are too light for text on white: use `#0d3a2d` for links and small text.
- **No** cards in a grid, glass effects, stock pictures, purple gradients, icons in circles, or long paragraphs. At most 25 words on a screen, except the promises.

## One shape tells the story
Cauta's mark is the main character. It is drawn as SVG and stays with the visitor through the whole page. It changes form at each step and never jumps.

| Screen | What the visitor sees and does | Words |
| --- | --- | --- |
| 1. The line | The pointer (or finger) is a sound. Moving it left or right makes a soft green pulse on that edge of the screen, stronger the further it goes. That is Experiment 1, already in the hand | "Evolution is slow. We're not waiting." |
| 2. What we do | The pulse shrinks to a dot and waits | "CautaLabs builds new human abilities, and tests whether people can really learn them." |
| 3. Sense | Ripples arrive from one side and become a touch on one wrist of a simple line figure | "Feel what your body cannot." |
| 4. Act | A moving throat line becomes a word, with no sound waves around it | "Speak without a sound." |
| 5. Remember | Loose dots find each other and form one thread; the visitor can pull it | "Keep more than one head can hold." |
| 6. Cauta | Many thin signals enter from the left, one calm pulse leaves on the right. The visitor can add more signals; the output stays calm | "Cauta decides what matters." |
| 7. What could come | Three small drawings that answer to touch: food turning, a magnetic field, a friend's heartbeat | Each one has the label "Idea" |
| 8. In the workshop | Cauta, Cauta Ear, the pendant, Twin: one large line each with a small moving drawing and a status | From `projects.json` and [Cauta's page](https://github.com/akashchohan/Cauta) |
| 9. Experiment 1 | Its three parts, and an empty chart that says "No results yet" | From `programmes/p4-new-senses` |
| 10. Promises | Plain large list, no animation | From `VISION.md` |
| 11. Founder | "Built by Akash Chohan, founder." One real photo, one sentence, links to akashchohan.com and GitHub | |

## Being honest on the page
- Every item has one label: **Works today**, **Being tested**, **Planned** or **Idea**. Future drawings are always "Idea".
- The hero is a demonstration of the idea on a screen, and says so in small text.
- Never "first", "superhuman", "proven" or an invented number, quote, logo or user count.
- No health, career or personal information.

## How it is built
- Plain HTML, CSS and JavaScript in `site/`. No framework, no trackers, no cookies, no outside requests. Fonts are stored in the folder, with their licence.
- SVG and CSS first; canvas only if SVG is too slow. Animate only `transform` and `opacity`.
- Works with touch, keyboard and screen readers. With reduced motion switched on, every scene is a still picture that still makes sense.
- Everything can be read with JavaScript off.
- Sound is off. Any sound needs a press and is mono.
- First load under 300 KB without the photo. Smooth on a normal phone.

## Order of work
1. Three sketches of screen 1 only, really different from each other, as separate files in `sketches/` (not in git). The author chooses.
2. Screens 2 to 6. Look at them on a phone and on a large screen.
3. The rest.
4. Checks: phone, keyboard, reduced motion, JavaScript off, contrast, loading size, links.
