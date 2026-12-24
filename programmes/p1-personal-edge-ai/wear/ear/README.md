# Cauta Ear

A reSpeaker Flex XVF3800 (linear, four microphones) with a XIAO ESP32S3, as a Bluetooth microphone for the Cauta iPhone app. The XVF3800 takes out noise and echo, the XIAO packs the sound (IMA ADPCM, 16 kHz, 8 KB a second) and sends it over Bluetooth LE. No Wi-Fi password is on the board.

Only a phone paired with six digits can hear it. The digits appear on the USB line, new for every connection. The XIAO's orange light is on while it listens.

## First time

1. Power off. Push the flat cable of the microphones in, contacts towards the metal side, and close the latch. Sound holes face you. Press the small antenna onto the round gold socket of the XIAO until it clicks: without it the signal is about -85 even on the same desk, and the phone loses the board every few seconds.
2. USB-C of the **XIAO** (the small module, not the one next to RST) to the Mac.
3. `./flash.sh` builds the program and puts it on the board.
4. `python3 try_board.py` records 3 seconds and says in words whether clock, level and microphones are right.
5. `python3 try_board.py watch`, then in the app: Settings > Your devices > Listen through the Cauta Ear. Type the six digits on the iPhone.

On the Mac's cable, Cauta for the Mac listens through it too, by itself. After that any USB power works, also a power bank. The board has no battery connector that we know of.

## If something is wrong

| It says | Do |
| --- | --- |
| No board found | Another cable (many only charge). Or hold B, press R, let go of B |
| No sound clock | The XVF3800 has its USB program. Seeed's I2S program for the linear array goes on with `dfu-util` through the USB-C next to RST; see the wiki of the reSpeaker Flex. Not needed if the board came with the XIAO |
| Silence | The flat cable |
| Connected, then “Looking for it”, again and again | `python3 try_board.py watch` shows `signal=` and `Dropped: reason`. 0x08 again and again: the antenna is missing or loose. The signal is measured only now and then, so look at the drops first |
| The iPhone refuses to pair | Forget "Cauta Ear" in iOS Settings > Bluetooth, hold BOOT on the XIAO for 3 seconds, pair again |

## Orders (USB line or Bluetooth)

`S` start, `X` stop, `W1`/`W0` save while waiting, `Cl` `Cr` `Ca` left, right or automatic side, `G0`–`G5` louder in doublings, `L0`–`L5` lights of the array, `R` record 3 seconds (USB only).

`test/try.sh` sends speech through the packing and the app's unpacking on the Mac, without a board.
Pins and the control protocol: Seeed's wiki and `respeaker/reSpeaker_Flex`, read on 2026-12-23. Which side of the stereo line carries the voice, and whether the clock runs at 16,000 or 48,000, differs between sources, so the program finds both out itself.
