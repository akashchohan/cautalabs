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

1. `glasses/get-sdk.sh`, then `./deploy.sh`. If another project of yours has Even's kit, give its folder and nothing is downloaded: `glasses/get-sdk.sh ~/other-app/node_modules/@evenrealities`. `evenhub` below is `npx @evenrealities/evenhub-cli`, or `node <that folder>/evenhub-cli/main.js`.
2. Quick look: `evenhub qr --url http://<your Pi>:8420/glasses/app/index.html` (the Pi's Tailscale number; its name may not work on the phone), and scan it in the Even app.
3. Worn all day: `glasses/pack.sh http://<your Pi>:8420`, then `evenhub login`, and once `evenhub create dist/cauta.ehpk --package-id org.cautalabs.cauta --name Cauta --tagline "Your own assistant, on your glasses" --icon glasses/icon.png`. Later: a higher `version` in `app.json`, pack, `evenhub upload dist/cauta.ehpk --package-id org.cautalabs.cauta`. Add yourself as a tester. The packed app has its own files, so it can start without a network.

## What iOS does

An app on the glasses is a web page inside the Even app. iOS may pause it while the phone is locked: then a talk shows "Paused" and goes on when you open the Even app. For a long meeting with a locked phone, record with Cauta's own iPhone app instead: it may listen in the background.
