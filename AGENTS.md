# Agents working in this repo

A macOS dashboard plus T3boii, a 3D desk pet that shows T3 Code's threads as orbs. The helper
`t3boii-feed` reads T3 over MCP and serves a feed; the app relays it to the pet's WKWebView page
(`Resources/Pet/*.js`). `CLAUDE.md` links here.

## Read first

1. `docs/pet-status-spec.md`: the owner's canon and the `!` approval rule. Canon wins over any other text.
2. `DESIGN.md` before any visible change; it is the latest word on look and motion. `PRODUCT.md`
   says what the app is for.
3. `docs/decisions.md`: settled decisions and known follow-ups.

There is no desktop environment (weather, island, background) until the owner writes its decisions.
The feed's wire contract is `Sources/ModelWidgetCore/Feed/FeedSchema.swift`.

## Verify

| Command | Runs |
|---|---|
| `scripts/verify.sh` | plist lint, this file's map, publish-scan drill, `swift build`, Swift checks, Node pet tests (~10 s) |
| `scripts/verify.sh NAME` | only checks and tests whose name contains NAME (any case); fails if none match |
| `scripts/verify.sh --full` | the above plus the T3 restart drill against a fake T3 (~2 min). Must be green before a merge. |
| `python3 -I scripts/pet_stills.py capture DIR [--pet KIND]` | deterministic stills of every scene (headless Chrome, software WebGL), each with its state JSON (~4 min a pet) |
| `python3 -I scripts/pet_stills.py compare [--states-only] BEFORE AFTER` | fails unless every PNG is byte-identical and every state matches; `--states-only` checks states only, for a deliberate repaint |

Nothing here covers the rendered page in the app, the WKWebView host, packaging or the LaunchAgent:
check a visible change with a screenshot, after running `scripts/package_app.sh` (`run_widget.sh` reuses
the old bundle).

**T3boii must not change by accident.** Before touching `pet.js`, `orbit.js`, `effects.js`, `jelly.js` or
`bodies/`, capture stills; after, capture and `compare`. Two captures of one tree are identical, so any
difference is your change. The reference stills of the latest deliberate change are in
`.scratch/goldens/<pet>/` (git-ignored), with a README naming the tree and Chrome; a different Chrome
draws a few pixels differently, so recapture the reference before blaming a change.

## Map

The feed, in the order data flows:

| Step | File | Owns |
|---|---|---|
| Read T3 | `Sources/ModelWidgetCore/T3ThreadSource.swift`, `T3MCP.swift`, `Feed/T3ServerIdentity.swift` | MCP calls, OAuth token, thread → orb, restart detection |
| Read Grok Bot | `GrokRosterReader.swift` | Grok Bot agents as orbs |
| Poll | `Feed/FeedEngine.swift`, `Feed/CallBucket.swift` | cadence, per-source deadline, 3 calls/s cap |
| Reconcile | `Feed/FeedWorld.swift` | authoritative state, lifecycle events, "unknown is not finished" |
| Wire shape | `Feed/FeedSchema.swift`, `OrbitSnapshot.swift`, `Feed/FeedFlags.swift` | state and event JSON, feature flags |
| Serve | `Feed/FeedServer.swift`, `Feed/FeedDiscovery.swift`, `Sources/T3boiiFeed/main.swift` | loopback SSE, `feed.json`, helper options |
| Relay | `Sources/LocalModelWidget/FeedSupervisor.swift`, `FeedClient.swift`, `Feed/FeedStream.swift` | running the helper, fallback polling, 100 ms batches |
| Host | `Sources/LocalModelWidget/PetLayer.swift`, `Sources/LocalModelWidgetPanel/PetLayerGeometry.swift`, `PetSettings.swift` | pet window, click-through, JS bridge, pet kind and tint |
| Page | `Resources/Pet/feed.js` | events and state → orbit updates; swallow only on `finished` |
| | `orbit.js` | orbs, rings, marks, eggs, labels, hit regions |
| | `effects.js` | lit 3D effects: glints, marks, seeds, rings |
| | `jelly.js` | jelly shading over each body's lit materials |
| | `pet.js`, `mood.js`, `motion.js`, `sounds.js`, `demo.js` | shared brain (one pose a frame), frame loop, moods, motion primitives, sound, demo |
| | `bodies/index.js`, `bodies/t3boii.js`, `bodies/shoggoth.js` | each pet's model, anchors, and how it turns the pose into motion |
| | `bodies/t3boii-rig.js`, `bodies/t3boii-collision.js` | T3boii's correctives, shrug, arms kept out of his ball, fingers and toes; the build's collision table |
| | `bodies/shoggoth-face.js`, `bodies/shoggoth-eyes.js` | the shoggoth's state → eyes and mask table; its eye shader |
| | `still.js`, `scripts/pet_stills.py` | `?still=<scene>&pet=<kind>`: deterministic scenes, captured headless |
| Assets | `scripts/strip_shoggoth_glb.py`, `scripts/draw_shoggoth_eyes.py` | `shoggoth.glb` from the owner's export (git-ignored, `.scratch/`), and its eye textures |
| | `scripts/build_t3boii.py`, `scripts/t3boii_build/` | `T3-rigged.glb`, rebuilt and rigged headless in Blender from the original (git-ignored, `.scratch/t3boii-source/`); `collision_table.py` writes `bodies/t3boii-collision.js` |

Cards: `Sources/ModelWidgetCore` reads, `Sources/LocalModelWidgetPanel` lays out, `Sources/LocalModelWidget`
shows (`*Runtime.swift` polls, `*View.swift` draws). Checks: `Tests/ModelWidgetChecks` (one file per area,
registered in `main.swift`) and `Tests/Pet`.

## Publish

`scripts/publish.sh` (`--dry-run` to preview) is the only way anything reaches GitHub. It squashes
`main`'s tree onto `origin/main` as one noreply commit after a privacy scan.

## Rules

When the owner corrects you, fix it and add the rule here. A repeat of a rule nothing enforces gets
enforced in the same change. Drop a rule once its mistake can't happen.

| Rule | Enforced by |
|---|---|
| History is private. Publish only with `scripts/publish.sh`; never push `main` or force-push `origin`. | `.githooks/pre-push` runs `publish.sh --check` (needs `git config core.hooksPath .githooks`). |
| Demo and test data use generic names (`demo-app`, `docs-site`, `/Users/tester`), never the owner's projects, paths, emails or hostnames. | The publish scan. |
| Shakes, shivers and purrs use `tremble(t, rate)` from `motion.js`. | `PetMotionChecks`; `Tests/Pet/motion.test.mjs`. |
| A sway whose pace changes keeps its own phase advanced by `dt`, never `Math.sin(t * TAU / (…))`. | `PetMotionChecks`. |
| Orbit laps and orb breaths with changing rates advance a `Phase` by `dt`, never `speed * t`; no CSS keyframes on `[data-pace]`. | `PetMotionChecks`; `Tests/Pet/motion.test.mjs`. |
| Everything that comes out of T3boii is 3D and lit like him: no flat stickers, speech bubbles or tooltips. | Judgment; screenshot it. |
| Unknown is not finished: an orb is swallowed only when T3 says its thread ended, never on outage, slowness, restart or a refused token. A restart's cancellations fade. | `FeedWorldChecks`; `verify.sh --full`; `Tests/Pet/feed.test.mjs`. |
| A `!` approval belongs to the thread's own bot. Only spending, publishing, sending, or destructive or irreversible actions go to the owner. | Judgment; `docs/pet-status-spec.md`, "Who answers". |
| Do exactly what was asked. A demo uses only animations that already exist. | Judgment. |
