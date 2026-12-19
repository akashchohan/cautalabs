# Programme 1 · Personal edge AI

A private assistant that runs on hardware I own: it listens across the room, answers in a natural voice, remembers, sees through a camera, and acts on my screens. A wearable and a ring extend it outside the room. The cloud is used only for hard, open-ended tasks, and only with permission.

## System

```
Room endpoint                               Wear endpoint (P1.3)
Flex XVF3800 mic array ─USB─┐               silent-speech sensor + bone-conduction pad
Edifier MR4 ◄─ USB DAC ─────┤               ESP32-S3 in a neckband ─ Wi-Fi/BLE ─┐
                            ▼                                                    │
        Raspberry Pi 5 + Hailo-8  ◄──────────────────────────────────────────────┘
        always on: wake word, audio I/O, camera, screens, scheduler, reminders, router
                            │  gigabit LAN / Tailscale
       ┌────────────────────┼──────────────────────────┐
   jetson1               jetson2                    MacBook Pro M1 Max 64 GB
   speech-to-text        small fast language model,  large language model, planning,
                         memory, speech synthesis    computer use on the Mac
   always on             always on                   when it is awake
```

Fast replies come from the always-on layer. Requests that need more thought go to the large model on the Mac; if the Mac is asleep or away, the assistant says so and falls back to the small model (decision D-009).

Both endpoints feed one pipeline (decision D-006).

## Projects

| Code | Folder | Status |
| --- | --- | --- |
| P1.1 | [home](home/) | Waiting for the mic array and monitors |
| P1.2 | [silent-speech](silent-speech/) | Starting, flagship |
| P1.3 | [wear](wear/) | After the murmur gate |
| P1.4 | [ring](ring/) | Later |

## Safety rules for the assistant

- Runs under its own user account, never with the owner's main passwords.
- Anything that sends, deletes, buys or posts needs a spoken or on-screen yes.
- Every action is logged.
- Text the assistant reads (web pages, email, documents) is treated as information, never as instructions.
