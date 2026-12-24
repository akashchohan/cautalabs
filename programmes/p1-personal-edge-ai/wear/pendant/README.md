# Cauta's pendant: the program

A Waveshare ESP32-S3-Touch-AMOLED-1.75 as Cauta's face. It shows, hears and speaks; the thinking is on the Pi.

![The screens](screens.jpg)

## Start

1. Double-click **`Start the pendant.command`** on the Mac, then plug the pendant in with a USB-C cable that carries data.
2. It keeps a copy of the factory program, puts Cauta on the board, tries every part and connects it. About 3 minutes the first time.

The Cauta Ear and any board without 16 MB are left alone. Another ESP32-S3 with 16 MB looks the same from outside: leave only the pendant plugged in.

To go back to the factory program: `esptool --port PORT write-flash 0 "$HOME/Library/Application Support/Cauta/pendant-as-it-came.bin"`.

## Use

| Do | What happens |
| --- | --- |
| Hold a finger on the screen, or the BOOT key | It listens until you let go |
| Swipe sideways | Clock, today, light, music, job, record, devices |
| Tap an answer, or swipe it away | Closes it. While Cauta speaks, a tap stops it |
| Drag on the light's circle, tap in the middle | Brightness, on and off |
| PWR key, short | Sleep and wake |

**Outside:** Cauta on the iPhone, Settings, “Use my pendant”, then type the six digits from the screen (once).
**Card:** FAT32 (cards of 32 GB and less usually are; larger ones: Disk Utility, “MS-DOS (FAT)”). Recordings are WAV files in `Cauta/`, 115 MB an hour. The card is never formatted by the pendant.
**Voice:** needs a loudspeaker in the SPK plug (MX1.25). Without one, answers are only shown.
**Battery:** check plus and minus with a meter before the first connection. It charges with at most 400 mA to 4.2 V.

## Files

| File | What |
| --- | --- |
| `pendant.ino` | Tasks: sound, card, cable, Bluetooth, screen |
| `board.h` | The chips, without other libraries |
| `face.h`, `paint.h` | Screens, fingers, drawing. Run on the Mac too |
| `letters.swift` → `letters.h` | The letters (Montserrat, `OFL.txt`) |
| `link.h`, `sound.h` | The line: text and sound. `sound.h` is the Ear's |
| `flash.sh`, `try_board.py` | Build, write, test |
| `test/` | `look.cpp` draws every screen, `pretend.cpp` is a pendant without a board, `pack.cpp` checks the packing |

## The chips

| Part | Address or pins |
| --- | --- |
| Screen CO5300, 466 x 466 | CS 12, clock 38, data 4 to 7, reset 39. The glass begins at column 6 |
| Touch CST9217 | 0x5A, INT 11, reset 40 |
| Bus | SDA 15, SCL 14 |
| Power AXP2101 | 0x34. The program never changes its voltage rails |
| Clock PCF85063 | 0x51 |
| Speaker ES8311, microphones ES7210 | 0x18, 0x40; MCLK 42, BCLK 9, WS 45, out 8, in 10, amplifier 46 |
| Card | clock 2, command 1, data 3, select 41 |
| Free on the header | 16, 17, 18 |

## State

2026-12-24: written before the board was connected. It builds. The same screens and the same line ran on the Mac against a practice Cauta with real speech recognition: words 0.5 s after the finger was lifted. Not yet seen on the board: picture, touch, sound, card, battery, Bluetooth, speed.
