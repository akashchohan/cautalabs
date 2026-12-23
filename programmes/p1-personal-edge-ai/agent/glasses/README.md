# Cauta on the Even Realities G2 and R1

The app itself is `core/web/glasses/`; the Pi serves it at `/glasses/app/index.html`. This folder only holds what the Even Hub needs.

| File | What it does |
|---|---|
| `app.js` | screens, ring, menu, talking |
| `keep.js` | keeps a long talk on the phone and sends it when there is a network |
| `way.js` | follows a way without a network |
| `draw.js` | the ring with depth, clock, arrow, map |
| `pretend.js` | pretend glasses: open `/glasses/app/index.html?pretend` in any browser. Enter = press, arrows = turn, Escape = twice, M = hold |

## Onto the glasses

1. `glasses/get-sdk.sh`, then `./deploy.sh`.
2. Quick look: `npx @evenrealities/evenhub-cli qr --url http://<your Pi>:8420/glasses/app/index.html`, and scan it in the Even app.
3. Worn all day: `glasses/pack.sh https://<your Pi>`, then `npx @evenrealities/evenhub-cli login`, `create`, `upload dist/cauta.ehpk`, and add yourself as a tester. The packed app has its own files, so it can start without a network.

## What iOS does

An app on the glasses is a web page inside the Even app. iOS may pause it while the phone is locked: then a talk shows "Paused" and goes on when you open the Even app. For a long meeting with a locked phone, record with Cauta's own iPhone app instead: it may listen in the background.
