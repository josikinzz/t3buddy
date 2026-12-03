# Decisions

Judgements that still bind anyone changing the code. Canon (`docs/pet-status-spec.md`,
`DESIGN.md`) wins over this file; this file says why the code is the way it is.

## Feed and T3 connection

- The wire contract is `Sources/ModelWidgetCore/Feed/FeedSchema.swift`; the spec's examples are
  illustrations, because the plan and the shipped protocol drifted apart.
- Unknown is not finished. A subagent moon ends only on the spec's terminal statuses; any other
  status fades, never swallows.
- A poll cancelled by the source deadline keeps its resync owed and publishes nothing, so a T3
  restart's cancellations can never swallow an orb.
- Every SSE reconnect gets the current state, and pings count as hearing the helper, so a quiet
  stream is not marked stale.
- Unknown feed flags are refused by the helper and logged by the app, so a misspelling cannot
  silently change behaviour. `pr` is not a known flag until something reads pull requests; add it
  to `FeedFlags.known` then.
- The recent-threads list is capped rather than probing every thread, to stay inside the call
  budget; a finish it misses fades, which canon allows.

## App and host

- The pet page loads even if the offline content-rule list fails to compile (logged), because
  failing closed would blank the pet over a static rule list. Revisit with a retry if it ever fails.
- Keychain migration deletes the old item only after the new file reads back the same bytes.
- Installed-model enumeration stays: Magnitude needs loaded-model sizes.

## Pet page and motion

- One function applies a snapshot, live or replayed at startup, so seeds and staleness survive a
  reload.
- Under Reduce Motion, CSS animations follow the same flag as JS, and the failure jolt is off. The
  seed drop stays: canon promises only a still halo.
- Rate-changing motion advances a `Phase` by `dt`, and shakes go through `tremble`; both are linted
  (see AGENTS.md). A sine of an hours-old clock buzzes when its pace changes.
- Frame-loop and canvas performance (idle wakes, per-frame allocations, three full-viewport
  canvases) is left until it is measured; the full-desktop phase reshapes those surfaces anyway.

## Look (jelly)

- Jelly is the shipped look for both pets (`jelly.js`), its maths only; the other prototype looks
  were not kept.
- The shoggoth's glint uses smoothed normals; diffuse keeps its flat facets, which a faceted glint
  lit white.
- Dark ink takes no glint or scatter, so T3boii's T3 logo stays black; the `lit` still fails if it
  lightens.
- The shoggoth's eyes, eye-flower and mask ink keep the scene's lights: the eyes are drawn pixel
  art and the U strokes need a glint along their ridge.
- At power 15 and over the shoggoth's eyes glow white across, as DESIGN.md says; below full power
  pupils and irises show. Changing that is the owner's call.

## T3boii's model and rig

- The model is rebuilt headless in Blender by `scripts/build_t3boii.py` from the original export,
  which stays out of git. Fix the model in the build, never by editing the GLB; each fix carries a
  gate that fails the build if it returns.
- No shoulder clamp: arms go where the animation points them, and a self-collision solve turns an
  arm out of his ball by the least it can. A hard shake can throw an arm high; it still stays out.
- His eyes pivot on their true centres; the glow, lids, light sprites and tear tracks keep the old
  spheres (`LIT_EYES`), because they were tuned there.
- The mouth light comes only from the hollow, never his lips.
- Forward and back arm correctives are keyed at the angles the arm actually reaches after the
  collision solve, and handed over from the raise keys by heading, so weights stay continuous.
- The armpit still folds under upper-arm twist and above about 100° tilted ahead or behind. Those
  counts are ratchets (caps that can only fall), not targets; keying them needs a two-dimensional
  key grid, which was tried and did not converge.
- His back hole is filled in his own skin (`fill.py`); the separate patch is gone. Eye sockets are
  lined; feet and ankles conform to the original's shape, with the shin fade applied once.
- The elbow keeps its hinge. The rest push spreads down the arm and the elbow hand-over runs from
  0.85 of the upper arm to 0.65 down the forearm, which removes the notch without raising the
  armpit counts.

## Stills baselines

- No golden PNGs are committed. The reference is the stills of the latest deliberate change, kept
  in `.scratch/goldens/<pet>/` (git-ignored) with a README naming the tree and Chrome.
- Jelly re-baselined both pets' pixels with every state file unchanged. Each T3boii rebuild step
  re-baselined him alone; the shoggoth stayed byte-identical through all of them.
- `pet_stills.py compare` fails on an empty set, a missing PNG or state, or any byte difference.

## Tooling and publishing

- `scripts/verify.sh` is the one check command; `--full` adds the T3 restart drill and is the merge
  gate. An unmatched name filter fails rather than passing on zero checks.
- `scripts/publish.sh` scans each new commit's diff, including added and renamed paths, not only
  the net change; a reviewed media manifest was judged heavier than the risk.

## Known follow-ups

- No CI. A workflow lands in the public tree and cannot be tested without pushing; the owner
  decides.
- `scripts/package_app.sh` deletes the live bundle before building the new one, and nothing checks
  the packaged artifact beyond its required files.
- `scripts/install_launch_agent.sh` boots the old agent out before bootstrapping the new one, with
  no recovery if that fails.
- The app host (`Sources/LocalModelWidget`) is outside the check target, and nothing drives the
  WKWebView page end to end.
- The in-app fallback poller and the helper keep separate call budgets.
- No runtime performance evidence; build it with the full-desktop phase.
