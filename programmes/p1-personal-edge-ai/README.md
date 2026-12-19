# Programme 1 · Personal edge AI

A private assistant that runs on hardware I own: it listens across the room, answers in a natural voice, remembers, sees through a camera, and acts on my screens. A wearable and a ring extend it outside the room. The cloud is used only for hard, open-ended tasks, and only with permission.

## System

```
Room endpoint                                   Wear endpoint (P1.3)
Flex XVF3800 mic array ─USB─┐                   murmur sensor + bone-conduction pad
Edifier MR4 ◄─ USB DAC ─────┤                   ESP32-S3 in a neckband ─ Wi-Fi/BLE ─┐
                            ▼                                                        │
                Raspberry Pi 5 + Hailo-8  ◄──────────────────────────────────────────┘
                wake word, speaker check, audio I/O, camera, screens, coordination
                            │  gigabit LAN / Tailscale
              ┌─────────────┴─────────────┐
          jetson1                      jetson2
          streaming speech-to-text     language model + memory (retrieval) + speech synthesis
```

Both endpoints feed one pipeline (decision D-006).

## Projects

| Code | Folder | Status |
| --- | --- | --- |
| P1.1 | [home](home/) | Waiting for the mic array and monitors |
| P1.2 | [murmur](murmur/) | Starting, flagship |
| P1.3 | [wear](wear/) | After the murmur gate |
| P1.4 | [ring](ring/) | Later |

## Safety rules for the assistant

- Runs under its own user account, never with the owner's main passwords.
- Anything that sends, deletes, buys or posts needs a spoken or on-screen yes.
- Every action is logged.
- Text the assistant reads (web pages, email, documents) is treated as information, never as instructions.
