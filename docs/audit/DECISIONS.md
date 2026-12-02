# Audit decisions

Final judgement on the nine lanes in this folder, 2026-10-20, branch `chore/agent-friendly` from `0fa5ef6`.
Priority: agent-friendliness first (one AGENTS.md, one fast verify command, a code map, dead code gone,
behavior tests), then real bugs, then perf. Canon in `docs/pet-status-spec.md`, `DESIGN.md` and the
roadmap is fixed: orbits, `?`/`!` marks, eggs, seeds, glints, moods, nod, queue seeds, ring tuck,
rounded favicons, the Grok Bot usage card, `!` owned by the thread's bot.

A REJECT is a judgement for this run, not a claim the lane was wrong, unless the reason says so.
"Follow-up" marks a real issue left for its own change.

## Findings

### docs-agents

| # | Verdict | Reason |
|---|---|---|
| P1.1 stale required reading | ACCEPT | AGENTS gets a reading order with the status spec as canon; README and DESIGN lines that describe held questions and outage swallows are corrected. |
| P1.2 wrong connection architecture | ACCEPT | README connection and troubleshooting text follows the real route: `server-runtime.json` discovery, sidecar, loopback SSE, app relay. |
| P1.3 README gives `!` to the owner | ACCEPT | One line; contradicts the standing rule at spec:509-511. |
| P2.1 no map of the feed code | ACCEPT | AGENTS gets one code map; README links to it instead of keeping a second one. |
| P2.2 plan reads as a shipped interface | ACCEPT | Status banner on the spec naming `FeedSchema.swift` as the wire contract; the helper now rejects unknown flags such as `--replay` (FS8). |
| P2.3 run/install can show an old bundle | ACCEPT | Docs say to package before judging a change; the packaged-check also requires the helper and page (BI2). |
| P2.4 verify coverage unclear | ACCEPT | AGENTS says what each verify mode covers and what stays manual (screenshots, soak). |

### tests-ci

| # | Verdict | Reason |
|---|---|---|
| 1 page adapter never executed | ACCEPT in part | Node behavior tests drive the real `feed.js`, `motion.js` and `effects.js` in the verify command. The WKWebView smoke replay is rejected for now: it needs a GUI host harness the check target cannot reach (see SA3). |
| 2 restart drill outside verify | ACCEPT | `scripts/verify.sh --full` builds, then runs the drill against the just-built helper. `--full` is the merge gate. |
| 3 no CI | REJECT | Cannot be verified without pushing, and a workflow file lands in the public tree; the owner decides that. |
| 4 motion lint is spelling-bound | ACCEPT | The clock-times-rate rule also catches `cos`; a Node test checks `Phase` stays continuous through a rate change at six hours of uptime. |
| 5 `?`/`!` test reads source text | ACCEPT | Replace with a Node test that drives `createOrbit` and reads `asks()[].kind`, if a small DOM stub runs it; otherwise keep the old check and say so. |
| 6 fragmented caches, no focused rerun | ACCEPT | One `scripts/verify.sh` with an overridable scratch path, per-stage timings and a check-name filter. `check_widget.sh` is removed and its callers are migrated. |

### build-install

| # | Verdict | Reason |
|---|---|---|
| packaging deletes the live bundle first | REJECT | Real but rare, and fixing it needs a packaging and launch drill this run may not do (no install, no `outputs/`). Follow-up. |
| run/install reuse stale or partial bundles | ACCEPT | The packaged predicate also requires the helper and `Pet/index.html`; README says to package before judging a change. Freshness tracking is not added. |
| privacy scan skips paths and binaries | ACCEPT in part | Added and renamed paths go through the same term scan. A reviewed media manifest is rejected as heavier than the risk. |
| intermediate commits hide private text | ACCEPT | `--check` scans each new commit's diff, not only the net one. |
| LaunchAgent replace has no recovery | REJECT | Needs a launchctl drill; installing is out of bounds for this run. Follow-up. |
| check never validates the release artifact | REJECT | Needs a packaging gate in an isolated output folder; follow-up with the packaging fix. |

### dead-code

| # | Verdict | Reason |
|---|---|---|
| 1 Local Models samples unused memory | ACCEPT | No consumer, a refresh cost, and a sampler error can overwrite model status. Process Memory keeps the sampler. |
| 2 model picker activation chain | ACCEPT | No caller in the app; no package outside this repo depends on these libraries (searched `~/Projects/*/Package.swift`). Remove activation and its tests; keep loaded-model detection, unload and host normalization. |
| 3 two update triggers per runtime | REJECT | Timing-sensitive UI, no measured cost; removing one needs on-screen verification of busy states. |

### types-boundaries

| # | Verdict | Reason |
|---|---|---|
| 1 relay bypasses version gate | REJECT | Helper and app ship in one bundle; no observed skew. A typed SSE ingress is a redesign without a failing case. |
| 2 spec describes another protocol | ACCEPT | Same fix as DA P2.2: banner plus pointer to the Swift schema. |
| 3 unknown subagent status counts as finished | ACCEPT | Breaks "unknown is not finished". A moon ends only on the spec's terminal statuses (spec:146); anything else fades. |
| 4 orb types admit contradictions | REJECT | Type redesign across producers with no observed bad payload. |
| 5 bridge constants have no owner | REJECT | Values agree today; a fix needs config injection or another source-text check (the pattern TC5 removes). |
| 6 misspelled flags pass silently | ACCEPT | `FeedFlags` reports unknown names; the helper refuses them and the app logs them. |

### swift-app

| # | Verdict | Reason |
|---|---|---|
| P1 Keychain migration deletes before durable save | ACCEPT | Small: delete the old item only after the file write succeeds and reads back. |
| P1 content rules fail open | REJECT | Failing closed blanks the pet when a static rule list fails to compile; the page loads only bundled files. Revisit with a retry. |
| P2 app host outside the check target | REJECT | Target restructuring; follow-up once the desktop phase settles the host. |
| P2 installer accepts an incomplete package | ACCEPT | Same fix as BI2. |
| P2 Connect T3 shows no result | REJECT | A UI feature and product call, not cleanup. |
| P2 subscription timers leak on restart | ACCEPT | Invalidate before scheduling, like the three peer runtimes. |

### feed-sidecar

| # | Verdict | Reason |
|---|---|---|
| 1 discovery cannot publish first file | REJECT | False: `FileManager.replaceItemAt` installs a missing destination on macOS (measured, `/tmp/t3audit/rep/r.swift`). |
| 2 discarded poll consumes resync | ACCEPT | A cancelled read keeps its resync owed and returns nothing. A restart's cancellations must never swallow. |
| 3 quiet streams go stale | ACCEPT | Pings count as hearing the helper; the in-app fallback relies on its own world's staleness once it has read T3. |
| 4 reconnect can miss state changes | ACCEPT | Every reconnect gets the current state; the relay already drops an unchanged one. |
| 5 fallback and helper share no budget | REJECT | Cross-process ownership is a design project; follow-up. |
| 6 recent-list limit loses finishes | REJECT | Per-thread probes spend the 3/s budget; the miss fades, which is canon-safe. Follow-up. |
| 7 session retry skips bucket and count | ACCEPT | The retry waits for the bucket and is counted like any call. |
| 8 `--replay` silently runs live | ACCEPT | Unknown flags are refused before any source is built. |

### pet-web

| # | Verdict | Reason |
|---|---|---|
| 1 cancelled glints keep their flight slot | ACCEPT | Three vanished targets stop every later glint. Effects report an ended flight either way; only an arrival gulps. |
| 2 startup replay skips seeds and staleness | ACCEPT | One function applies a snapshot, live or buffered. |
| 3 Reduce Motion misses CSS | ACCEPT in part | CSS animations follow the same reduced flag as JS. The seed drop stays as it is: canon promises only a still halo. |
| 4 no executable web check | ACCEPT in part | Same as TC1: Node tests in verify; the full page runner is a follow-up. |
| 5 seed crack material leaks | ACCEPT | Dispose it with the seed; shared geometry stays. |
| 6 stale comments steer agents back | ACCEPT | Fix the `orbit.js` header and the `pet.js` holding comment; spec banner covers the plan. |

### perf

| # | Verdict | Reason |
|---|---|---|
| P1 warm-up discards the first seed read | ACCEPT | The roadmap's slow-seeds gap: hold the read seeds until the first published reading. |
| P1 source deadline is cooperative | REJECT | Shipped sources cancel through URLSession and sleeps; the engine check covers a hanging source; startup latency is owner-approved. |
| P2 idle wakes at display rate | REJECT | Unmeasured; needs a benchmark before touching the frame loop. |
| P2 per-frame allocations | REJECT | Unmeasured; risk to every pose. |
| P2 three full-viewport canvases | REJECT | The full-desktop phase reshapes these surfaces; profile then. |
| P2 seed crack material | ACCEPT | Duplicate of PW5. |
| P2 no runtime perf evidence | REJECT | Worth building with the desktop phase, not in a cleanup. |

**Totals.** 55 findings: 36 accepted (4 of them in part), 19 rejected.

## Plan

Each step is its own commit, and `scripts/verify.sh` (or, until it exists, `check_widget.sh`) is
green after each.

1. This file.
2. Verify command: `scripts/verify.sh` replaces `check_widget.sh`, adds Node pet tests, per-stage
   timings, a check filter and `--full` with the restart drill (TC1, TC2, TC4, TC6).
3. Subtract: drop Local Models memory sampling and the activation chain (DC1, DC2).
4. Agent docs: AGENTS.md with reading order, code map and verify modes; README, DESIGN and spec
   corrections; stale pet comments (DA all, TB2, PW6).
5. Sidecar fixes, each with a check where the code has a seam: reconnect state, quiet stale,
   resync on cancel, terminal statuses, session retry, flags and CLI, seed warm-up (FS2-4, FS7-8,
   TB3, TB6, PF1).
6. Pet fixes with Node tests: glint release, seed crack, snapshot replay, Reduce Motion CSS,
   `?`/`!` behavior test (PW1-3, PW5, TC5).
7. App and scripts: Keychain migration, subscription timers, packaged predicate, publish scan
   (SA1, SA6, BI2, BI3, BI4).

## Outcome

All 36 accepted findings shipped as planned; `scripts/verify.sh --full` is green on the tip
(2 min 3 s: drill 106 s, the rest about 15 s). Departures from the plan, each a judgement call:

- `pr` is no longer an accepted feed flag name, because nothing reads pull requests yet; the helper
  refuses it and the app ignores it. Add it to `FeedFlags.known` when the PR reader lands.
- Under Reduce Motion the failure jolt (`crack-jolt`) is off too; `DESIGN.md` already promised no
  shiver there.
- Installed-model enumeration stays: Magnitude needs it for loaded-model sizes, and DC2 did not
  ask for it.
- The restart drill gained a restart whose first poll misses the 8 s deadline. With the FS2 fix
  removed, it swallows the cancelled thread and fails (checked by hand).
- `scripts/publish_check_drill.sh` drills the publish scan and runs in every verify.
- The audit lanes cited a private roadmap path, which `publish.sh` refused; scrubbed in review
  round 1 below.

## Review round 1

`review-1-code.md` and `review-1-ergonomics.md`. All five findings addressed; none dismissed.

| Finding | Verdict | Reason |
|---|---|---|
| blocker: private project names and paths in `docs/audit` | ADDRESSED | Lanes say "the owner's private roadmap" instead of its path; the HUD proposal's real project name (on `main` before this branch) is gone too. The publish scan of the tip now passes. |
| should-fix: token readback fails on fractional-second expiry | ADDRESSED | Confirmed red with a new check; the readback compares the bytes written, not decoded values. |
| should-fix: NAME is text in Swift, a regex in Node | ADDRESSED | Node gets NAME escaped and case-insensitive; `(` and upper case now work in both. A self-test of `verify.sh` was not added: the hand-checked cases are in the commit. |
| should-fix: an unmatched NAME passes | ADDRESSED | verify counts the Swift checks and Node tests that ran and fails at zero. |
| nit: lanes prescribe `check_widget.sh` | ADDRESSED | The three forward-looking lines name `verify.sh --full`; lines citing the old script as evidence stay as history. |

## Review: shoggoth pet

`review-shoggoth.md`, on `feat/shoggoth-pet`. All three findings addressed; none dismissed.

| Finding | Verdict | Reason |
|---|---|---|
| should-fix: ooze ignores the head and the body's deformation | ADDRESSED | Ooze points are stored at rest and moved each frame by a JS copy of the vertex shader's deformation; a new `weep` still checks the copy against the GPU (under 1 mm) with the head turned 18.8°, and capture fails if they disagree. A track whose first ray missed its eye is now skipped. |
| should-fix: the eye-flower never blinks or squints | ADDRESSED | One lid function serves both eye materials; the flower's 8 eyes close toward their spokes on the same lid state. A Node test reads the real texture from the GLB; a `blink` still shows it closed. |
| should-fix: `pet_stills.py compare` passes on missing or different evidence | ADDRESSED | It now fails on an empty set, a missing PNG or state, and any byte difference; checked on four hand-made cases. |
| owner ask: busy-state white blobs | ADDRESSED in part | Below full power the glow keeps pupils and irises showing. At 15 and over the eyes are still white across, as DESIGN.md says; changing that is the owner's call. |

T3boii's 11 stills stayed byte-identical through every fix (`compare` exit 0).

## Review: shoggoth eyes v2

`review-shoggoth-eyes.md`: one nit, ADDRESSED. `draw_shoggoth_eyes.py`'s header named the deleted
`shoggoth-eyeface.js` and promised 8x previews for both textures; it now names `shoggoth-eyes.js`
and says 8x for `eye`, 4x for `eyeface`.

## Jelly becomes the shipped look

2026-10-30, branch `feat/jelly-default` from `5cbf348`. The owner picked look #7, jelly, from the
lighting prototype on `proto/lighting`; only its maths ships (`Resources/Pet/jelly.js`), without the
`?look=` registry, the other eight looks, the ink pass or the matcaps. That branch keeps the
comparison for history.

| Decision | Reason |
|---|---|
| Both pets' pixels change on purpose; their behaviour does not | Stills of every scene before (`5cbf348`) and after (`797f786`, the tree this section ships with) pass `pet_stills.py compare --states-only`: the same 18 scenes, every state file identical (hit regions, anchors, orbs, mood, the shoggoth's `weep` evidence), and all 18 PNGs of each pet differ. |
| The after stills are the new reference | No golden PNGs are committed; the reference is whatever a change captures before it. Jelly's stills are kept in `.scratch/goldens/<pet>/` (git-ignored), with a README naming the commit, date and Chrome, for the next change to compare against. |
| The shoggoth's glint comes off smoothed normals | Its skin is flat-shaded, and the prototype's glint lit whole facets white. Diffuse still uses the facets. |
| Dark ink takes no glint or scatter | The prototype greyed T3boii's black T3 logo; the new `lit` still fails if the logo reads lighter than 31 (sRGB), against 28.3 before jelly. |
| The shoggoth's eyes, eye-flower and mask ink keep the scene's lights | The eyes are drawn pixel art, and the U strokes need a glint along their ridge. |

## T3boii rebuilt and re-rigged

2026-12-01, branch `feat/jelly-default` after `9908a81`. T3boii's model is rebuilt headless in
Blender (`scripts/build_t3boii.py`, `scripts/t3boii_build/`) from the original export, which stays
out of git at `.scratch/t3boii-source/T3-rigged.glb`: 79 named bones with fingers and toes, an
A-pose bind with `IdleRest` lowering the arms, arm and hip correctives, twist bones, a dark mouth
hollow, and lip shapes baked as morphs. The page side is `bodies/t3boii.js` and the new
`bodies/t3boii-rig.js`; `skinning.js` is gone.

| Decision | Reason |
|---|---|
| T3boii's stills re-baseline on purpose; the shoggoth's do not | Stills of every scene before (the old model with the new `reach`, `hug`, `hands` and `mouth` scenes landed first, which it ignores) and after: the shoggoth passes plain `compare` (23 scenes, every PNG byte-identical, every state the same). T3boii's 23 PNGs all differ. Across his state files `geometry` and `mood` are identical, the forehead anchor moves at most 0.23 px, `lit` is `ok` with the mouth hollow drawn as jelly and the logo ink unchanged, and `reach`, `hug`, `hands` and `mouth` evidence is `ok`. |
| His hit bands move a few pixels | Same band count; up to 4 px across and 9 px wide. Stage 2 modelled new arms, hands and feet (`limbs.py`), so his rest silhouette differs from the old one there by up to 2 cm (fingertips 0.9 to 1.8 cm higher, the upper arm's outer side up to 11 mm in); his ball and face are the original vertex for vertex. The bands are measured from every second vertex, which on the old model alone moves them by up to 7 px. |
| Orb places move by at most 1 px in four scenes | Spawns and swallows aim at his forehead and mouth anchors, which moved by a fraction of a pixel and round differently. |
| No shoulder clamp | His arms go where the animation points them. The clavicle shrugs above level, and a self-collision solve (the one QA ran, ported from `qa.json`'s `self_collision`) turns an arm out of his ball by the least it can, so no pose puts an arm in his body. |
| His eyes pivot on their true centres; the glow keeps its old spheres | The new eye bones sit at each eyeball's centre, so the eyes turn true. The eye glow, the bare-eye mask, the lids' wrap, the light sprites and the tear tracks were tuned to the old bones, about 6 cm further forward; `LIT_EYES` keeps those spheres, carried by the new bones. |
| The mouth light comes only from the hollow | As the contract and DESIGN.md say ("never his lips"). The old heuristic lit the dark ink of his lip line, so in power his whole lower lip went white; now the light shows through the opening, with the glare and god rays as before. |
| Hands ease into their mood | `pet.js` steps some signals (dizzy is 1 the moment a spin ends), and the thumb doubles its curl, so a hand that followed at once popped by 0.43 rad in a frame. Curl and spread follow through a critically damped spring (24 rad/s). |
| His ragdoll can now fling an arm high | The spring limits are unchanged; with the clamp gone, a hard shake can throw an arm to about 150° or back to -57°, inside the solve's guarantee that it stays out of his ball. |

## T3boii's imperfections fixed

2026-12-01, same branch, after "T3boii rebuilt and re-rigged". The owner's list: pale specks in the
mouth, shards on the raised shoulder, folds at the flexed hip, the arm swung back, the other folds
QA found, and uneven overhead reach. Each is fixed in the build (`scripts/t3boii_build/`) and has a
gate that fails the build if it comes back (`.scratch/t3boii-rebuild/RIG_CONTRACT.md` §6.1, G7–G13).

| Decision | Reason |
|---|---|
| T3boii's stills re-baseline again; the shoggoth's do not | Stills before (Stage 3) and after: the shoggoth passes plain `compare` (23 scenes, every PNG byte-identical, every state the same). T3boii's 23 PNGs differ: in 20 only his mouth (the lip line smoothed, no pale specks), in dance, shake, hug and reach also his shoulders. Every state file is the same but `hug`, `reach` and `mouth` evidence, all `ok`: new corrective keys, fewer flipped shoulder triangles (reach 102/137 to 70/64), and a darker mouth inside (`mouthInk` 9.5 to 6.6). Hit regions, forehead, geometry, mood and orbs are identical in every scene. |
| His hit bands stay where Stage 3 put them | Against the old model they are up to 5 px across and 10 px wide off, more than the contract's 2 and 3 px. They are his rest silhouette, which Stage 2's modelled arms, hands and feet changed by up to 2 cm; bringing them back would mean reshaping the rest limbs. This change moves no band. |
| The forward and back correctives are keyed where his arm reaches | The collision solver swings a forward arm out of his ball, so asked 90° ahead it reaches 65-69° of forward angle; keys placed at asked angles played at half weight beside a neighbour still half on, and the crease folded. Each forward and back key is now baked by searching for the angle that lands the arm on it, forward keys over the elevation (it keeps rising where the forward angle stops), at 25, 45, 64 and 83°, back keys at 0.3, 0.6 and 0.95 rad. Eleven arm keys a side where there were eight; the body has 32 morph targets. |
| Raise keys and forward keys split by heading | Both were on at once: a forward arm took the side-raise shape on top of its own. Now how far an arm turns from his side toward his front or back hands it from the raise keys to the forward or back ones, smoothly, and back again past straight ahead, so the weights are continuous all the way round. |
| Two ratchets, not targets | The armpit still folds where no key reaches: upper-arm twist (the cross-body and elbow-bent stress poses, 31 and 12 triangles seen) and an arm raised past 100° and tilted 20-60° ahead or behind (16 of 42 cells of the app's own arm offsets fold, 609 triangles seen in all). The gates hold those counts so they cannot grow. Keying them needs a two-dimensional set of keys over elevation and heading: a contract change of its own. |

## T3boii's back, eyes and feet

2026-12-02, same branch, after "T3boii's imperfections fixed". The owner's list for this round was
longer; they then narrowed it to "nothing visible at real desktop size in any behaviour he
actually does". In: the holes in his back, the dent and the waist at his ankles, and a dead
function. Out: a new shoulder rig (below), the armpit and mouth-corner slivers, and a broad sweep
of every pose. Each fix is in the build and gated (`.scratch/t3boii-rebuild/RIG_CONTRACT.md` §6.1
and §6.5).

| Decision | Reason |
|---|---|
| His back is closed in his own skin | The original model left a hole in his back and covered it with a separate untextured patch (`Repaired_back_skin`, 12 triangles, four folded back over the others), which showed slivers of his inside from behind. `scripts/t3boii_build/fill.py` fills the hole in `Material_0` with triangles the size of their neighbours, textured from the ring's own atlas island; the patch is gone, so the body has three materials. Gates: no open loop the build cannot prove covered, no non-manifold edge, no weld split, and no back-facing pixel from twelve sides or close up where the hole and its pleats were (the original shows 12 to 19 from behind and 740 close up). |
| Each eye socket is lined | The gap round each eyeball opened onto the inside of his head. A lining runs from the rim to 3 mm inside the eyeball's innermost point, so however far the eye turns, its shell crosses the lining first. |
| His feet and ankles are the original's shape | The modelled foot left a dent at the front of the ankle and a waist round it, up to 14 mm off the original. The build conforms the foot's top, instep and ankle onto the original's skin (the toes keep their own shape), fully below 16 cm and fading into the modelled shin by 30 cm. The first version applied that fade in every round of the conform, which compounded into a step: a band round his shin, plain in the idle still. The fade is now applied once, and a gate (`shin_fade_bend`) fails the build if the shin's outline bends more than 0.5 mm beyond what the original or the modelled leg does (0.35 now; the banded mesh measured 4.4). Posed, the instep dips no more than at rest, and the ankle keeps at least 93 % of its rest area (96.8 %). |
| The shoulder stays Stage 4's | A grid of corrective keys over every arm direction was tried for the folds the ratchets hold. Its refinement did not converge (the failing blends grew as it sampled more, and the last run hit its time limit), so it was taken out, as agreed beforehand. The twelve arm keys a side and Stage 4's caps (31 and 609) stand. |
| A triangle counts as seen only if a second ray beside the first also escapes | The ratchet's "seen from outside" test cast one ray per direction. One that runs exactly along a shared edge or vertex slips out of a closed mesh, and the back fill's new vertices moved two cells' rays onto such edges: 612 seen against a cap of 609, with every fold and overlap the same as Stage 4's. A second ray 0.03 mm across must escape too (`RAY_SLIP_CHECK`); the app's arm offsets now count 604, under the unchanged cap. |
| His hit bands move up to 3 px | From the feet and ankles' new shape. Kept, as before: the bands are his rest silhouette. |
| T3boii's stills re-baseline; the shoggoth's do not | Stills before (Stage 4) and after: the shoggoth passes plain `compare`. All 23 of T3boii's PNGs differ, at the ankles and feet (1 100 to 2 600 pixels by more than 8/255), and in `power` and `swallow` also in the face effects that follow the orbs. State files differ only by the forehead (at most 0.015 px), hit bands (at most 3 px), orbs (at most 1 px), `hands` and `hug` evidence by rounding, and `lit` and `mouth` evidence without `Repaired_back_skin` (`mouthInk` 6.6 to 6.4); all evidence is `ok`. |
| `untangle.py` loses its unused optimiser | No step called it. |

## The notch on T3boii's arms

2026-12-02, after "T3boii's back, eyes and feet". The owner saw a step on each arm's outer edge near
the elbow, with his arms up and out (about 30-45° from his sides) and in the dance. The noodle-limbs
experiment (`exp/noodle-limbs`, not merged; the owner kept the hinged elbow) found two causes. Both
are fixed here inside the hinge rig, in `scripts/t3boii_build/build.py`.

| Decision | Reason |
|---|---|
| ArmDown's rest push spreads down the arm (`REST_BAND_U` 0.55 to 1.5, `REST_SPREAD` 60) | At rest the push presses the hanging arm onto his ball. It used to end abruptly at the elbow (0.85 to 1.0 of the upper arm, 30 rounds), leaving a crease across the arm that showed whenever ArmDown was partly on. The noodle's 150 rounds, and 100, spread the push onto the armpit, where QA sees it from behind (`shoulder_sagittal_visible` 1 against 0 at `back0.20`, and `app_reach_visible_sum` 611 to 618 against 609). With 60 rounds every gate passes (`app_reach_visible_sum` 602). |
| The elbow hands over from 0.85 of the upper arm to 0.65 past the elbow (`ELBOW_BLEND_U`) | The skin used to switch from the upper arm to the forearm within ±0.15 of an upper arm's length round the elbow. The dance bends the forearm sideways, and that folded into the step the owner saw: with the forearm's bend taken out, the step went away, and with the correctives off it stayed. A hand-over centred on the elbow and ±0.5 wide smooths the fold but reaches up to the armpit, where QA's elbow-bent stress pose Q6b goes from 31 to 42 visible triangles against a cap of 31. Starting at 0.85 as before and running further down the forearm keeps Q6b at 31. The forearm is fully the forearm's at about half its length, well before the wrist blend. |
| A still of the A-pose (`aout`) | Both arms at 0.8 rad out with the elbow bent 0.25, where the owner saw the notch. Like `side`, `wave` and `flex` (taken from the experiment's first commit), it is not in `pet_stills.py`'s default list. Its `armpits` evidence goes from 22 and 24 flipped triangles to 0 and 1. In `wave` and `flex` (elbow bent 1.7 and 2 rad) the worst stretch falls by four to five times (17.5 to 4.0, 25.6 to 6.3) but more triangles flip (103 to 122; 93 to 158), on the inside of the bend, where the wider hand-over now folds; the stills show no fold from the front. |
| T3boii's stills re-baseline; the shoggoth's do not | Against the Stage 5 goldens the shoggoth passes plain `compare`. All 23 of T3boii's PNGs differ, by 26 to 4 600 pixels, at his elbows and upper arms. Every state file is the same except the `hug` and `reach` evidence: the rest band covers more triangles, and in `hug` fewer of them flip (91/93 to 37/50). |
