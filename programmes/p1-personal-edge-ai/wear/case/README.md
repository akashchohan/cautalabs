# Cauta necklace: printable parts

## The chosen design (2026-12-24): one pendant on the author's own silver chain

Decided by the author: a necklace, as little as possible to see, battery behind the screen, a thin wire along the chain to the back and up to one ear, and a pendant that comes off. Nothing is printed yet.

![Worn, from behind, and opened](necklace.png)

| File | What | Material |
| --- | --- | --- |
| `necklace_shell.stl` | Ring around the screen, with one half of the magnetic pins and two peg holes at the back of its top | PETG |
| `necklace_holder.stl` | Stays on the chain, hidden behind the top of the pendant: two pegs, the other half of the pins, a way through for the chain, the ear wire | PETG |
| `ear_pod.stl` | Bone pad and skin microphone, lies in the fold behind the ear. 8.5 mm thick, 35 high. A 1 mm clear wire, bent by hand over the ear, replaces the printed hook | TPU, skin colour |
| `necklace_plate.stl` | Screwed to the board's three posts. Keeps the battery off the chips and holds board and ring together | PETG |
| `necklace_back.stl` | Back for the author's 1100 mAh battery, clicks onto the plate | PETG |
| `necklace_slim_lid.stl` | Instead of plate and back: for a small battery | PETG |
| `nape_clip.stl` | Soft bead that holds the wire to the chain at the back of the neck | TPU |
| `button_caps.stl` | From the first version, unchanged | TPU |
| `necklace.py`, `necklace_picture.py` | All numbers and checks, and the picture. Python 3 with numpy, about 15 s | |

| | Author's battery | Small battery (602530) |
| --- | --- | --- |
| Cell | 30.5 x 44 x 9.4 mm (label), 1100 mAh | 26 x 34 x 6.5 mm at most, 400 to 500 mAh [N1] |
| Pendant, width x height x thickness | 51.9 x 57.9 x **23.6** mm, four corners stand out 2.3 behind the screen | 51.9 x 57.9 x **18.0** mm (the holder then stands out 4 mm behind) |
| Goal, 38 mA (estimate) | 24 h | 8 to 11 h |
| Bluetooth streaming all the time (estimate) | 7 to 11 h | 3 to 5 h |

The ring is the same for both, so the back can be changed later. The battery stands upright: lying across, the pendant would be about 2 mm thinner, but the battery would cover the board's antenna (the red part at the edge in [1], named an antenna by its look, not by a document).

**Wire.** Calculated with assumed body sizes: from the back of the neck to the ear it is 134 mm at rest and 196 mm with the head turned 70 degrees away. So that piece is a spiral with at least 80 mm to spare. Along a 500 mm chain it needs about 280 mm more, wound loosely around it. Four cores: two for the bone pad, two for the skin microphone. Choose a silver-grey or skin-coloured wire. A pull-apart plug at the nape clip, because a wire at the neck must let go.

**Taking it off.** Pull the pendant 5 mm away from the chest and it is free; the chain, holder and ear wire stay on. The pegs carry the weight, the magnets only stop it from sliding forward. If something catches the pendant, it lets go. In the pocket it still shows, buzzes and listens badly; replies then come from the iPhone, because the ear wire stays on the chain.

- The flat, sunken half of the pins belongs in the **pendant**, the half with the springs in the holder: only the pendant has power, and keys or coins in a pocket must not touch it.
- Only the four sound wires go over the pins. Never the battery.
- The two wires of the bone pad come from an amplifier that drives both: neither may touch ground or the silver chain. The amplifier stays off when Cauta does not speak.
- How strongly the magnets hold is not known. Test by shaking it over a bed first.

**Bluetooth for calls, music and Cauta (proposed 2026-12-24, waits for the author).** The author wants all three in the ear outside; the Cauta Ear stays in the office.

- The board's ESP32-S3 has Bluetooth LE only, so it cannot be a headset for the iPhone [N3]. An app cannot help: Apple gives no way to take the sound of a call that the app does not carry itself [N4].
- So a small, finished Bluetooth headset module goes in beside the battery, not a DevKit. Candidate: a CSR8645 module, listed by one seller as 17 x 9 x 3 mm, with calls, music and microphone inputs. It fits on its edge with 0.1 mm to spare in the model (checked in `necklace.py`). One manual gives 3.3 to 4.2 V and at most 30 mA. The chip is an older one ("not recommended for new designs"). It does not fit the slim battery version.
- The iPhone then sees a normal headset. The Cauta app already allows Bluetooth output for its voice (`Sound.swift`), so no way back over Bluetooth LE has to be built. The ESP32-S3 stays for screen, touch, buttons and vibration, and can show and control the music through Apple's own Bluetooth LE service, which has been done on an ESP32-S3 [N5].
- Open: whether the module is loud enough for the bone pad without a small amplifier, whether two radios this close disturb each other, how music sounds through bone (weak bass), the author's microphone in calls.
- Test first, without buying: the DevKit on the desk as a Bluetooth headset with the bone pad (`../README.md`, v0 build).

**Not solved.** The skin microphone has its place in the ear pod, but no electronics yet: it needs a small amplifier, and there is no proof yet that a sensor on such a long wire is quiet enough. The two normal microphones sit in the pendant. The bone pad needs some pressure behind the ear, and a hook gives little. The G2 glasses use the same place over the ear.

### Building it with the 1100 mAh battery

1. **The plug does not fit.** The battery has a JST-PH plug (2.0 mm), the board an MX1.25 socket [N2]. Never cut both battery wires at once, never force it. The author has a converter. If its MX1.25 plug, pushed in, ends at most 12.4 mm behind the front of the glass, it fits as it is. If it is higher, either the battery sits higher too (about 25 mm instead of 23.6 for a plug of 14 mm: raise `SEAT`), or the converter's wires are soldered to the BAT pins. The JST-PH pair has its place beside the battery.
2. **Plus and minus.** Wire colours are not a rule. Find + and - printed beside BAT on the board, measure the battery's plug with a meter, and compare, before the first connection.
3. Check that the battery has a protection circuit (a small strip under the yellow tape). Without one, do not use it.
4. Board into the ring from the screen side, plate from behind, three countersunk M2 x 5 screws. Battery onto the plate with one strip of thin tape, not squeezed. Motor on its edge into the slot at the side. Click the back on.
5. Holder: press the pins in, solder the ear wire, cover the joints, thread the chain. Measure with a meter that no contact touches the chain. Not worn while charging.

Measure first: thickness of the chain and of the small ring at its end (must pass 4.8 x 4.2 mm, the clasp need not), one half of the magnetic pins (assumed 15 x 5 x 4.5), the bone pad, the plug pair (assumed 5.8 x 13.5 x 6), the motor (assumed 10 x 3), the wire (assumed 1.6). Weight, estimated: about 60 g. Check that the chain and its clasp are strong enough.

[N1] Datasheet LP602530T: https://cdn.hackaday.io/files/1910878175466208/DataSheet-LP602530T-500W.pdf
[N2] https://www.waveshare.com/product/esp32-s3-touch-amoled-1.75.htm
[N3] https://docs.espressif.com/projects/esp-adf/en/latest/solution-center/bluetooth-audio.html
[N4] https://developer.apple.com/forums/thread/841340
[N5] https://learn.adafruit.com/esp32-s3-ble-ios-media-controller

---

## Earlier versions of the same day, not chosen

Pendant with a separate neck piece, and two bands for the microphones. Kept for the numbers and for trying single parts.

![The parts](overview.png)

## Files

| File | What | Material |
| --- | --- | --- |
| `pendant_shell.stl` | Ring around the screen, with cord holes, USB-C, two button holes, two groups of microphone holes | PETG |
| `pendant_lid.stl` | Thin back lid with the pocket for the vibration motor | PETG |
| `button_caps.stl` | Two loose caps for PWR and BOOT | TPU |
| `back_cover.stl` | Neck piece, outer half, with the two cord loops | PETG |
| `back_base.stl` | Neck piece, skin side, soft, snaps into the cover | TPU |
| `ear_holder.stl` | First holder, everything behind one ear. The neckband below replaces it. Keep it for a quick try | TPU |
| `pendant_lid_one_piece.stl` | Option: high lid with a battery behind the board, no neck piece | PETG |
| `make.py` | All shapes and all numbers. `python3 make.py` builds and checks everything (Python 3 and numpy, about 15 s) | |
| `neckband.py` | The neckband: its parts, its numbers and the movement check. Files are listed in its section below | |
| `picture.py`, `neckband_picture.py`, `draw.py` | Draw `overview.png` and `neckband.png` (macOS, because of `sips`) | |

All STL files together: 8.0 MB, each below 1 MB. Each one is already turned the way it should lie on the printer.

## How small, and what sets the limit

All sizes in mm. "Before" is the first draft of the same day.

| Part | Before | Now | What sets the limit |
| --- | --- | --- | --- |
| Pendant, width | 53.0 | 51.9 | Glass, 48.96, plus 0.25 gap and 1.2 wall on each side |
| Pendant, height with the cord crest | 58.7 | 56.5 | Two 3 mm cord holes outside the round wall |
| Pendant, thickness with glass | 15.8 | 13.2 | The 8-pin socket on the board, 12.4 high |
| Neck piece, length without loops | 108.0 | 60.6 | Battery, 52 plus 2 for its protection circuit |
| Neck piece, length with loops | 120.6 | 71.2 | The same |
| Neck piece, height | 43.2 | 40.8 | Battery, 34.5 |
| Neck piece, thickness in the middle | 13.8 with pad | 9.2 | Battery 6.3, plus 0.7 to swell, plus floor 1.2 and cover 1.0 |
| Ear holder, thickness | 9.0 | 8.5 | Transducer, 7.9 |
| Ear holder, height with hook | 48.5 | 46.3 | Transducer and microphone below each other |
| Plastic, neck piece | 31.5 cm³ | 9.6 cm³ | |

What was given up for this:

- **No speaker in the pendant**, and no sound holes. Replies go to the bone transducer, and the motor calls for attention. With the 30 x 20 speaker the pendant would be about 15 mm thick.
- **No plug on the battery socket.** The battery wires are soldered to the two pins of the BAT socket. With a plug, set `PLUGGED = True`: about 15.1 mm thick.
- **No space for the second small board** (XIAO size) in the neck piece. It is only needed for the murmur sensor (step N6) and would make the piece about 22 mm longer.
- **No screws and no separate skin pad** in the neck piece. The soft base is the pad.

Wall thickness for a 0.4 mm nozzle: 1.2 for side walls (three lines), 1.0 for flat faces (six layers of 0.16). Thinner on purpose: 0.6 over the 8-pin socket, printed flat on the bed, and about 0.9 around the lid screws and at the snap groove of the neck cover.

Taking the 8-pin socket off the board would save only 0.3, because the SPK and BAT sockets are 11.7 high.

## Can one piece hold everything?

Yes, but not for a whole day. Estimates, not measured. Capacity: 0.085 to 0.095 mAh per mm³, close to the 603450 cell. Current: the numbers in `../PENDANT.md`, with 82 % of the capacity usable.

| Version | Cell needed (T x W x L, largest size) | Capacity | Thickness | Goal, 38 mA | Bluetooth streaming, 85 to 125 mA |
| --- | --- | --- | --- | --- | --- |
| Pendant and neck piece | 6.3 x 34.5 x 52 | 1100 mAh | 13.2 and 9.2 | 24 h | 7 to 11 h |
| One piece, high lid (STL is here) | 5.0 x 29 x 32 | 390 to 440 mAh | 19.1 | 8 to 9 h | 3 to 4 h |
| One piece, normal lid without motor | 3.3 x 27 x 27 | about 200 mAh | 13.2 | 4 h | 1 to 2 h |
| One piece with 1100 mAh | about 12.5 x 29 x 32 | 1100 mAh | about 27 | 24 h | 7 to 11 h |

The high lid fits the same ring. Its screws are longer (M2 x 12). The motor has no pocket there. The cell must have a protection circuit, and the circuit must fit inside the stated size.

## Dimensions and sources

| What | mm | Source |
| --- | --- | --- |
| Glass, diameter | 48.96 | published [1] |
| Back of the glass edge / back of the board / end of the brass posts, from the front | 1.10 / 6.90 / 10.40 | published [1] |
| Circuit board, diameter | 46.00 | published [1] |
| Posts, M2, 3.5 high | (0, 20.5) (±13.75, -14.7) | published [1] |
| USB-C, how far it sticks out from the centre | 23.80 | published [1] |
| PWR and BOOT | 34° above and below the middle | published [1] |
| USB-C, height of its middle | 8.4 | read from drawing [1] |
| Buttons: tip from the centre, height of the middle | 23.0, 7.8 | read from drawing [1] |
| SPK and BAT sockets, top | 11.7 | read from drawing [1] |
| 8-pin socket, top | 12.4 | read from drawing [1] |
| Microphones, direction from the centre | 30° and -36° | read from drawing [1] |
| Battery 603450, 1100 mAh | 6.3 x 34.5 x 52 | published for one cell [2]. Others: 5.8 x 34 x 47 [3]. **Yours: assumed** |
| Bone transducer | 14 x 21.5 x 7.9 | published for Adafruit 1674 [4]. **Yours: assumed** |
| Contact microphone | 10 across, 3 thick | **assumed** |
| Vibration motor | 10 across, 3 thick | **assumed** |
| USB-C plug, plastic body | 12.0 x 6.4 | **assumed** |
| Curve of the neck, radius | 100 | **assumed** |

"Read from drawing" means measured in the picture, with an error of about 0.3.

1. Drawing on https://www.waveshare.com/product/esp32-s3-touch-amoled-1.75.htm (https://www.waveshare.com/img/devkit/ESP32-S3-Touch-AMOLED-1.75/ESP32-S3-Touch-AMOLED-1.75-details-size.jpg)
2. https://www.eemb.com/product-252 (a cell without protection circuit)
3. https://www.electrokit.com/en/batteri-lipo-1100mah (protected cell, no longer sold)
4. https://www.adafruit.com/product/1674, drawing https://cdn-shop.adafruit.com/datasheets/boneconductordim.jpg

Waveshare also has a 3D file of the board, linked on its wiki page: https://www.waveshare.com/wiki/ESP32-S3-Touch-AMOLED-1.75. It was not downloaded and not compared.

## Measure with a caliper before printing

Change the number in the first block of `make.py`, then run it again.

| Measure | Name in `make.py` |
| --- | --- |
| Battery: length, width, thickness, and what sticks out at the wire end | `BAT`, `BAT_TAIL` |
| Vibration motor: length, width, thickness with tape, corner radius. For a round motor the corner is half the width. If it sits on a small board, measure the board | `MOTOR`, `MOTOR_CORNER` |
| Transducer: width, length, thickness | `BONE` |
| Contact microphone: diameter, thickness | `MIC` |
| Board: from the glass to the top of the 8-pin socket, and to the top of the BAT socket | `HEADER_TOP`, `CONN_TOP` |
| Board: middle of the USB-C port and of the buttons, from the glass | `USB_Z`, `BTN_Z` |
| Your USB-C plug: plastic body | `USB_PLUG` |
| Curve of the neck and of the top of the ear, for example with a bent wire on paper | `NAPE_R`, `HOOK_R` |

`make.py` prints the smallest distance between each bought part and the print. Below 0 means that they collide.

## Printing

Nozzle 0.4, layers 0.16. Dry the TPU first.

| Part | How it lies | Supports |
| --- | --- | --- |
| Ring | Screen side up, on its flat back edge | None |
| Both lids | Outer face on the bed | None |
| Button caps | On the wide flange | None |
| Neck cover | On its long edge | Tree supports, 5 mm brim |
| Neck base | On its long edge | Tree supports, 5 mm brim |
| Ear holder | Outer face on the bed, pocket up | None |

Four or more walls, so that the thin parts are solid. Print the ring first and try the board in it, before the rest.

## Assembly

1. Put the microSD card in now. The case has no opening for it.
2. Put the two button caps into the ring from the inside.
3. Put a thin foam ring (0.5 mm) on the ledge. Put the board in from the screen side, USB-C first.
4. Tape the motor into its pocket. It must touch the lid, or it is not felt. Drive it through a transistor or its own module, not straight from a pin of the ESP32.
5. Pull the battery wire through the hole at the top. Solder it to the BAT pins. Check plus and minus on the board, then check again with a meter.
6. Close the lid with three countersunk M2 x 5 screws, by hand and gently. They pull on the glued screen.
7. Neck piece: cover the wire bay with tape, lay the battery flat on the soft base, wires out at an upper corner, press the cover on until it clicks.
8. Ear holder: wire first, then press the transducer and the microphone in. The transducer stands 0.4 mm proud.
9. Tie the cord to the pendant and to both loops. Put the clasp on the side without the wire.

## Safety

- LiPo: only a cell with a protection circuit. Colours of the wires differ between sellers, so check plus and minus every time. The wrong way round destroys the board and can start a fire.
- Never charge it while it is worn. Never leave it alone while charging.
- The battery must lie loose. 0.7 mm above it stays free. A swollen, bent or pierced cell goes to battery recycling.
- The cord must open under pull. The wire needs a plug that pulls apart as well, or it holds the neck when the clasp opens.
- Solder joints get heat shrink, and no joint lies under the battery.
- Stop if anything gets warm on the skin, or if the skin turns red.

## Neckband for the microphone and the bone pad

![The neckband](neckband.png)

**Two open bands, not one.** The good places for the sensors are on the head. The battery sits on the collar. When the head turns 70 degrees, the soft spot behind the ear moves 69 mm away from the collar, and at 15 degrees already 16 mm. No arm from the collar can stay on one spot. So the upper band hooks over both ears and turns with the head. The lower band carries the battery. A loose wire joins them.

| File | What | Print | Material |
| --- | --- | --- | --- |
| `head_band.stl` | Spring behind the head, 5 click positions with numbers | 1 | PETG |
| `side_frame.stl` | Hook over the ear, ring for the pad, 3 holes for the cup | 2, one of them mirrored in the slicer | PETG |
| `mic_cup.stl` | Soft cup for a round INMP441 board, with a small air space on the skin | 2 | TPU |
| `mic_cup_contact.stl` | Instead: cup for a 10 mm contact microphone | 0 to 2 | TPU |
| `bone_sleeve.stl` | Sleeve for the bone transducer | 1 | TPU |
| `blank_pad.stl` | Same outside, empty, for the other ear | 1 | TPU |
| `nape_saddle.stl` | Slides over the middle of the head band. Two soft bumps for the skin, a ridge for the finger | 1 | TPU |
| `neck_band.stl` | Neck piece with two open arms. Replaces `back_cover.stl`, uses the same `back_base.stl` | 1 | PETG |

| Size | Value |
| --- | --- |
| Head band | 3 x 6 mm thick, printed 128 x 80 mm, opens to 155 mm when worn |
| Side frame | 74 x 69 mm, 4 mm thin, 5.6 mm at the click part |
| Microphone cup | 17 mm wide, stands in 15 mm towards the skin |
| Neck band | 137 x 137 mm, arms 2.6 x 6.5 mm, 91 mm open in front |
| Weight on the head | about 20 g printed (slicer), plus 9.6 g transducer [7], plus microphone and wire |
| Weight of the neck band | about 12 g with its supports (slicer), plus base and battery |

### Which places, and why

| What | Place | Why | Kind of source |
| --- | --- | --- | --- |
| Skin microphone | Behind the ear lobe. The upper edge of the cup just covers the lower end of the bone (mastoid), the rest lies on the soft skin below | Best place found by trying. Vowels and consonants are in good balance there. At the jaw angle, consonants were hardly recognised. About 91 % with whisper that nobody hears, but from one speaker with 2,100 recordings [1] | Study, one speaker |
| Not beside the larynx | | Throat microphones sit there. It is good for voiced speech, but s, f, t and h get lost [2]. Murmur has no voice. It is also a tender place | Study with 60 speakers, plus own conclusion |
| Bone pad | In front of the ear, on the jaw joint (condyle) | Best of three places for hearing, words and music with 11 people. The lead over the bone behind the ear is small for words: 69.9 against 67.7 % [3] | Study |
| Pressure, bone pad | 0.8 N, like 80 g | Between 2.4 and 5.4 N the hearing threshold changed by 2 dB at most [4]. On bone, 100 g was as good as 500 g [5]. So more pressure only hurts | Studies, value is our choice |
| Pressure, microphone | 0.7 N, like 70 g | No measurement found for microphones. For sound sent into soft skin, 500 g was better than 100 g [5]. The cup must close, but it is worn for hours | **Own estimate**, test it |
| One or two microphones | Start with one, on the ear without the transducer | The transducer would shake a microphone next to it. The second cup keeps the band even and is ready for a second microphone | **Own estimate** |

How others keep their place: a throat microphone starts about an inch beside the middle of the neck and is moved until it sounds clearest (maker's instructions [6]). A maker of bone headphones says that weight near the ears holds better than a tighter band (maker's claim [8]). That is why the battery is not on the head band.

Sources. 3, 4, 5 and 9 were found through PubMed. Of 4, 5 and 9 only the summary was read.

1. Nakajima and others 2003, https://doi.org/10.21437/Eurospeech.2003-717
2. Throat microphone recordings, 60 speakers, https://arxiv.org/abs/2502.11478
3. Bone conduction at three places, https://doi.org/10.1177/23312165221130185
4. Pressure and comfort, 40 people, https://doi.org/10.3109/14992027.2011.568013
5. Bone against soft skin, https://doi.org/10.1159/000342823
6. https://www.davidclarkcompany.com/marine/docs/H9842TM-Throat-Mic-Instructions.pdf
7. https://www.adafruit.com/product/1674
8. https://shokz.com/blogs/news/bone-conduction-headphones-stability
9. Neck movement over five days, 10 people, https://doi.org/10.1097/BRS.0b013e31817e7019
10. SilentWear, new day against new examples, https://arxiv.org/abs/2603.02847

### Measure these six things

Change them in the first block of `neckband.py`, then run `python3 neckband.py`. Now they are guesses.

| Measure | Name | Now |
| --- | --- | --- |
| Width of the head just in front of the ears (calipers) | `HEAD_W` | 145 |
| Width between the two soft spots behind the ear lobes (calipers, no pressure) | `SPOT_W` | 120 |
| From the ear hole straight back, to just under the bony bump of the skull | `HEAD_BACK` | 90 |
| From the ear hole up to where the ear joins the head | `EAR_TOP` | 20 |
| From the ear hole to the soft spot: how far back, how far down | `SPOT` | 14 and 32 |
| Neck at the collar: width and depth | `NECK` | 125 and 130 |

Also measure the microphone board (`BOARD`; 14 x 2.2 is from one shop, https://www.open-electronics.org/?p=46708). `BONE`, `MIC` and the battery come from `make.py`. Tried by program with a smaller and a larger set of sizes: all parts still close. For the largest one, two files go slightly above 1 MB. If position 5 is too tight, stop at 4.

### Print and put together

- `neck_band`: on its long edge as it lies, tree supports, 5 mm brim. `mic_cup`: opening down, tree supports, brim. All others: no supports.
- The bands lie flat, so the layers run along the spring. Do not turn them.
1. Slide the board into the cup from the side. The side with the sound hole goes to the skin. Close the slot and the edge with a little silicone, but keep the hole free.
2. Pull the cup pin through the middle hole of the frame until it clicks.
3. Press the transducer into its sleeve, and the sleeve into the ring from the skin side.
4. Slide the saddle over the band. Push both ends of the band into the side frames, to position 3.
5. Tie the wires along the band with thread. They leave down through the saddle.
6. The wire to the neck needs 75 mm more than the straight way. It must have a plug that pulls apart.

The pendant is optional. Its cord goes into the two open eyes in front. Without the pendant, leave them empty. With the pendant, band and cord do close around the neck, so the cord needs its clasp that opens under pull. The eyes are meant to let the cord go too, but this is not tested.

### Put it on the same way every day

1. Look straight ahead. Hook both ears first, then let the band close.
2. Slide the saddle up from the neck until it stops under the bony bump. Its two bumps lie left and right of the middle.
3. Feel the ridge with one finger. It must be in the middle of the head.
4. Both sides must show the same number. The number that counts is the one just behind the side frame. 5 is the shortest.
5. Find the spot once: put a finger behind the ear lobe, feel the end of the bone, go just below it. The upper edge of the cup belongs there. If not, use the upper or lower hole of the frame (5 mm apart).
6. Open and close the mouth. The bone pad should feel the jaw joint move, but not hurt.
7. Write down: click number left and right, hole, date. For example `L3 R3 middle`.

By calculation, 3 mm higher or lower at the back moves the cup 1.9 mm and the bone pad 1.0 mm.

### Calibration plan

Training stays small if the first day already contains several wearings. In a study with muscle sensors on the neck, a new day gave 59 %. About 10 minutes of new examples raised it from 58 to 72 % [10]. That was 4 people and another kind of sensor, so the times below are our estimate.

| When | What | Time |
| --- | --- | --- |
| Once: find the hole | Murmur 5 sentences in each of the 3 holes. Keep the one with the most sound above the noise (goal in `../../silent-speech/`: 10 dB) | 5 min |
| First day | The 20 commands of step N6, 5 times each. **Take the band off, put it on again, repeat. Three wearings in all** | 3 x 8 min |
| Every day | The 5 test sentences below, compared with the known text | 1 min |
| If fewer than 7 of 10 words are right | First seat the band again. If it is still bad, the 20 commands twice | 3 min |
| If it is still bad | The 20 commands 5 times | 8 min |

Mix the order of the commands. In half of the first day, turn the head a little left and right. Keep one whole wearing for the test only, never for training.

Test sentences, with many s, f, t, k and sh sounds:

1. Set a short timer for sixty seconds.
2. Fetch the first six files.
3. Take a picture of this page.
4. Should I check the back door?
5. Stop, that is quite enough for today.

### Head-turn check

Calculated with a plain head on a neck with two joints (`python3 neckband.py`), with the guessed sizes. Distances in mm. People move the neck by less than 15 degrees most of the time [9].

| Movement | Head band to neck | Head band to neck band | Jaw to neck band | Wire longer by | An arm from the collar would slip by (microphone, bone pad) |
| --- | --- | --- | --- | --- | --- |
| Rest | 23 | 72 | 55 | 0 | 0, 0 |
| Turn 15 | 23 | 71 | 53 | -5 | 16, 19 |
| Turn 70, left or right | 23 | 73 | 49 | 26 or 61 | 69, 84 |
| Nod 50 | 23 | 105 | 19 | 71 | 37, 68 |
| Look up 45 | 10 | 11 | 70 | -49 | 31, 63 |
| Look up 60 | 2 | **0, touches the battery** | 68 | -51 | 41, 84 |
| Turn 50 and look up 30 | 19 | 35 | 57 | -15 | 34, 41 |

Turning, nodding and tilting are free. Looking up is free to about 45 degrees. At 60 the head band meets the neck piece. The sensors move with the skull, so in this model they do not slip. Real skin slides a little over the bone. The model cannot show that.

Also calculated, with an assumed stiffness for printed PETG: the head band is stretched 0.8 % when worn and 1.1 % when pulled wide. PETG gets tired under steady load, so the pressure will drop with time. The cup tilts by itself up to about 15 degrees. If the head is 10 mm wider than measured, the force changes by 0.13 N.

### Safety of the neckband

- Nothing presses on the throat. The neck band is open in front and comes off with a pull, by calculation 0.4 N at each end.
- If the skin stays red for more than some minutes, or the jaw joint hurts, take it off and lower `F_PAD` or `F_MIC`. Start with 30 minutes, not a whole day.
- Do not wear it for sport or sleep. Do not wear it while it charges.
- The battery stays in its closed case at the back. The case protects it from pressure, not from a fall. Replace a dented cell.
- The wire must unplug before it pulls on the head. Test this by hand.
- Start with a low volume at the bone pad. Open ears do not protect hearing.

### Neckband: not checked

- **Together with the G2 glasses.** Their arms lie over the ears, where the side frames hook on. Print one side frame first and wear it with the glasses for an hour. If it presses, the frame must go under the arm of the glasses or the sensors must hang on that arm.

Nothing is printed or worn. Open: all body sizes, the real pressure, how long the spring keeps it, the click, the hold over hair and glasses, the sound of the cup against the skin, noise from the wire, how much the bone pad disturbs the microphone, and whether training really gets shorter. The engraved numbers are 2.6 mm high, close to what a 0.4 nozzle can do.

Glasses share the place on top of the ear with the hook. Try this first with a print of one side frame.

Optional, not needed: a second INMP441 board for the other cup, 49 SEK, https://www.electrokit.com/en/mems-microphone-breakout-i2s-inmp441 (price read 2026-12-24).

## Checked, and not checked

Checked by program: every STL is watertight, every edge has exactly two triangles, normals point outwards, thickness of the walls, distance to every bought part. Bambu Studio 2.9.2 loads all necklace files as manifold. It slices all files, the neckband too, for the A1 without errors.

Not checked: a real print, the fit of a real board, the click of the neck piece, how strongly the motor is felt, sound of the microphones through their holes, heat, comfort.
