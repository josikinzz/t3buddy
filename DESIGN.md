---
name: Local Machine Widgets
description: Private native macOS desktop widgets for local AI workstation control.
colors:
  panel-material: "#F4F4F7CC"
  row-rest: "#0000000E"
  row-active: "#34C75924"
  accent-loaded: "#34C759"
  accent-destructive: "#FF3B30"
  text-primary: "#1D1D1F"
  text-secondary: "#6E6E73"
  provider-claude: "#D97757"
typography:
  title:
    fontFamily: "SF Pro, -apple-system, BlinkMacSystemFont, system-ui, sans-serif"
    fontSize: "16px"
    fontWeight: 600
    lineHeight: 1.2
    letterSpacing: "normal"
  body:
    fontFamily: "SF Pro, -apple-system, BlinkMacSystemFont, system-ui, sans-serif"
    fontSize: "12px"
    fontWeight: 400
    lineHeight: 1.3
    letterSpacing: "normal"
  label:
    fontFamily: "SF Pro, -apple-system, BlinkMacSystemFont, system-ui, sans-serif"
    fontSize: "10px"
    fontWeight: 500
    lineHeight: 1.25
    letterSpacing: "normal"
  token-total:
    fontFamily: "SF Pro, -apple-system, BlinkMacSystemFont, system-ui, sans-serif"
    fontSize: "44px"
    fontWeight: 600
    lineHeight: 1
    letterSpacing: "normal"
    fontVariantNumeric: "tabular-nums"
rounded:
  row: "8px"
  panel: "14px"
  indicator: "999px"
spacing:
  panel-padding: "12px"
  section-gap: "8px"
  row-gap: "6px"
  row-x: "9px"
  row-y: "6px"
components:
  panel:
    backgroundColor: "{colors.panel-material}"
    rounded: "{rounded.panel}"
    padding: "{spacing.panel-padding}"
    width: "332px"
    height: "natural"
  model-row:
    backgroundColor: "{colors.row-rest}"
    textColor: "{colors.text-primary}"
    typography: "{typography.body}"
    rounded: "{rounded.row}"
    padding: "6px 9px"
  model-row-active:
    backgroundColor: "{colors.row-active}"
    textColor: "{colors.text-primary}"
    typography: "{typography.body}"
    rounded: "{rounded.row}"
    padding: "6px 9px"
  button-standard:
    textColor: "{colors.text-primary}"
    typography: "{typography.label}"
    rounded: "{rounded.row}"
  button-destructive:
    textColor: "{colors.accent-destructive}"
    typography: "{typography.label}"
    rounded: "{rounded.row}"
---

# Design System: Local Machine Widgets

## 1. Overview

**North star: the desktop instrument.** Small, quiet, glanceable instruments that belong on the
Mac desktop. A private utility, so it looks like macOS, not a product.

- State first: the loaded model, memory use, the hungriest apps, what can be done.
- Native SwiftUI controls and materials; familiar macOS behaviour before distinctive styling.
- Tight density sized for a desktop panel. Short labels, direct status text, no promotional copy.
- Colour only for real state (loaded, warning, destructive).
- Two exceptions, both asked for by the owner: one display-size numeral (Tokens) and the desk pet.

## 2. Colors

SwiftUI semantic colours and materials are the source of truth; the hex values above are preview
swatches only.

- **Loaded green:** the loaded model only (indicator, row wash). Never decoration.
- **Destructive red:** only for actions that terminate something, and the control names its target.
- **Panel:** `.regularMaterial`. **Rows:** primary at 5.5% at rest, green at 14% when loaded, red
  at 10% while a process is being terminated.
- **Text:** system primary and secondary label colours.
- **Process colours:** the Process Memory card gives each listed app a system colour (a dot on its
  row, its segment of the memory bar); memory used by everything else is gray.

### Provider colours

Every card that draws a provider (usage bars, the token graph and legend) takes it from
`ProviderPalette` (`Sources/LocalModelWidgetPanel/ProviderPalette.swift`); no card hard-codes one.

| Provider | Colour |
|---|---|
| Claude | `#d97757` (T3's tint for its mark), everywhere |
| Codex | system blue |
| Kimi | system teal |
| Others | system gray |

A usage bar at 95% or more turns orange whatever the provider.

## 3. Typography

SF Pro through the system font stack everywhere. No display fonts, hero sizes or fluid headings.

| Role | Weight, size | Use |
|---|---|---|
| Title | 600, 16px | card title only |
| Body | 400 to 600, 12px | model and app names, primary row content |
| Secondary | 400 to 500, 11px | summaries, messages, empty states |
| Label | 400 to 600, 10px | metadata, sizes, percentages, status; numbers use monospaced digits |
| Token total | 600, 44px, monospaced digits | today's total on the Tokens card only |

**The one display-size numeral.** Asked for by the owner: a card may show one display-size numeral
when it must read from across the room. Today only the Tokens card does. It is the system font
(`.system(size: 44, weight: .semibold)`, no rounded or custom design) with monospaced digits, and
it is a number, never words.

## 4. Elevation

- One soft shadow per card: black at 22%, 9pt radius, 3pt down. The dashboard window has none.
- Nothing inside a card casts a shadow. Emphasis comes from state, spacing or a tonal row.

## 5. Components

### Panel

- Each card sits in one transparent, desktop-level dashboard window: a masonry grid of 332pt
  columns, at most three (3 × 332 + 2 × 16 gaps = 1028, inside 24pt margins on the 1080pt
  portrait screen).
- 14px corners, `.regularMaterial`, 12px padding, natural height. No card scrolls: Process Memory
  lists at most 12 apps, and the window grows to fit.
- Drag a card onto another to take its slot; the order persists. A card that grows pushes only the
  cards below it. At launch the grid repacks until every card has loaded, so columns stay even.
- Desktop-pinned by default. Desktop/Float is one mode for the whole dashboard; every card's menu
  shows and sets it.

### Header and utility menu

- The card title (16px semibold) and a compact gear menu, nothing else.
- The menu holds secondary controls: the Desktop/Float mode, Refresh now where a card has it, Quit,
  and the last-updated status as a disabled item. Local Models adds Model Benchmarks; Subscription
  Usage adds Hide apps when idle and the pet settings (T3boii sounds, Pet, Shoggoth tint).
- Unload and Force Quit are never menu items; they stay visible on their rows.

### Loaded model row (Local Models)

- One row: the loaded model and its host, or `No model loaded`. Installed models are not listed.
  No memory meter on this card.
- 8px corners, 6 × 9 padding. Filled green check when loaded, empty circle otherwise.
- Model name 12px semibold, middle-truncated; host 10px secondary.
- A small standard Unload button at the trailing edge only while a model is loaded, disabled while
  work is in progress. Its label names model and host: "Unload llama3 from Ollama".

### Process Memory

- **Meter:** a memory-chip icon (title kept for accessibility), a 10px medium secondary summary
  with monospaced digits, and an 8pt capsule bar split into each listed app's share in its colour,
  then everything else in gray.
- **Rows:** highest memory first. Same shape and padding as the model row. Colour dot, app name
  12px semibold, memory and percent at 10px with monospaced digits. PID and path go in the tooltip.
- **Force Quit:** a visible red `xmark.circle` on every row; its tooltip and accessibility label
  name the app ("Force Quit Xcode"). While an app is being terminated the icon becomes a small
  spinner and repeat clicks are disabled.

### Dashboard card: Tokens

Token usage over the last 7 days per provider.

- **Total:** today's fresh input plus output in the Token total style, then a 12px secondary
  `today`.
- **Graph:** fresh input plus output stacked by provider in provider colours; cache reads in their
  own small chart, so a big cache read never flattens the graph.
- **Legend:** provider dot, name and today's total at 10px.

### Desk Pet (T3boii)

A pet, not a widget, and the one place decorative motion is allowed (`Resources/Pet/`: brain
`pet.js`, body `bodies/t3boii.js`).

**Look**

- **Frame:** free-floating, no box, material or window edge. Clicks pass through except on him and
  his orbs.
- **Art style:** everything that comes out of him is 3D and lit like him (glossy hearts, bevelled
  Zs, glassy drool, spiral wind tubes, psychic rings, god rays). No flat stickers, speech bubbles or
  tooltips.
- **Lighting:** jelly (`jelly.js`): warm wrapping key from the upper left, cool lilac sky, light
  through thin edges and back from a violet rim, a small wet glint. Dark ink (T3 logo, pupils,
  inside of the mouth) stays black, unlit. His own glows (violet T3, white eyes, mouth light, blush)
  show over the jelly. Effects use the scene's studio lights, which share jelly's key and rim.

**Orbit**

- **Rings:** each agent is an orb on near-circular rings hugging his body, all in view. The rings
  lean back: lower half in front of his legs, upper half behind his head, so an orb over the top
  tucks a third of its height behind it; near-side orbs grow and brighten a touch. A ring in use is
  a faint veil of two weaving strands, motes and sparks.
- **Orbs:** small shaded spheres. A favicon sits in a clear glass bubble (an opaque square one gets
  rounded corners); a monogram is a solid ball. The provider logo (Claude `#d97757`) sits small and
  shadowed on the lower part, over the full-size icon; an opaque logo (Grok Bot's) is cut to a
  circle, a Grok Bot photo avatar ringed in its colour. No orb shows a count.
- **Satellites:** subagents circle their thread as dark glossy spheres wearing only their logo; a
  task delegated through T3 is one satellite.
- **Lifetime:** one orb per thread. New turns, messages, state changes and a missed poll never
  respawn it; it stays while its satellites work after its own turn ends; stirring after a lull
  it glows briefly. Swallowed only when T3 says the thread finished; one no longer listed fades in
  place. While T3 can't be read nothing spawns or is swallowed and the orbit desaturates a little.
- **Activity:** an orb breathes faster and deeper as its timeline grows: 3.4 s idle, never quicker
  than 0.95 s or more than 5% bigger, brightening at the crest when flat out. A ring laps up to
  1.6× faster with its orbs' activity (satellites 1.5×); a busier orb presses up to a quarter slot
  ahead, never passing. Changes ease over seconds. A thread quiet for minutes drifts out and dims.
- **Trails:** its newest activity ("reading pet.js", "thinking…", the start of a reply) as glowing
  words along the path the orb just flew, legible at the orb, fading to the tail, always left to
  right; shorter and fainter for satellites. Hovering lights the trail and draws his eye; waiting
  trails are amber, failed red.

**Thread events**

- **Messages:** a glint, a glass bead a fifth of an orb across with a tail of motes (warm white
  from the owner, cool cyan from anything else), flies from behind him to the orb in under a
  second; the orb gulps it with a squash, a colour flash and a faint 3D ring, and his eyes flick to
  it. At most three in flight; one gulp per orb per 0.6 s, a second message riding with the first,
  which grows and leaves two rings.
- **Queued messages** (flag `queue`, on by default): up to three warm glass teardrop seeds circle
  the orb on a looser lap than its moons, in the moons' gaps when moons are out. More than three
  makes the last bigger, never a number. A seed stays until its message's glint is gulped; a
  cancelled one shrinks and fades.
- **Needs you:** the thread leaves the halo for a place beside his head, its orb the dot of a
  chunky amber glass `?` (`!` for an approval) standing a clear gap above it, swaying and glowing
  slowly (wider after a minute, never quicker). Places run in asking order on an arc just outside
  his outermost ring, alternating sides, six to an arc then a further arc; with room on one side
  only, all go there, three to an arc. Each shows at least about a second, then the hook retracts
  and the orb rejoins the halo. He nods once toward a new question. "needs you" in amber stands
  level beside the mark, away from him where the screen allows, over everything. Clicking the orb
  opens the thread.
- **Provider change:** the badge turns edge-on, swaps logo and turns back with an overshoot while a
  rim of the new colour flashes (Claude `#d97757`, Codex `#0a84ff`, Kimi `#40c8e0`, Antigravity
  `#ff6fb1`, OpenCode `#c9ced6`, Grok `#f5f5f7`, others `#8e8e93`). A model change on the same
  provider only flashes, at half strength.
- **Pull requests** (not shown yet; the feed does not read them): a thin lit band 1.2 orbs across,
  tilted like the rings: silver with a running light while checks run, green on pass, red with a
  gap and slow glow on fail; fades on close or merge. See `docs/t3boii-pr-ring.png`.
- **Scheduled tasks** (flag `seeds`, on by default; `t3boii.debug.seeds()` shows samples): up to
  eight enabled tasks as glossy teardrops in provider colours on a halo over his head, lapping every
  40 s, brightening over the five minutes before a run. A run drops the seed into his T3, which
  flares, and it regrows; a task bound to an orb on screen sends it a glint instead. A failed last
  run shows a hairline crack. See `docs/t3boii-seeds.png`.
- **Snoozed:** the orb becomes a frosted egg at his feet, in a row with the soonest to wake in the
  middle, at most six. It breathes slowly, rocks more and more in its last minute and hops every
  six seconds in its last twenty. Waking, it cracks into two tumbling half-shells and the orb flies
  home; finished while snoozed, it hatches and is swallowed. See `docs/t3boii-eggs.png`.
- **Failure:** he flinches; the orb cracks into red glass with a chip bitten out, jolts, and sinks
  to the worry zone beside his lower body (alternating sides, four to a row), shivering and
  sputtering ember chips. He frowns at it until it is seen (hovered a moment, clicked, or settled in
  T3), then it greys and fades; unseen, it outlives its thread by up to ten minutes. If the thread
  runs again first, a violet beam from his T3 seals it and it flies home clear. See
  `docs/t3boii-worry.png`.
- **Limits:** a provider refusing work for a rate or usage limit makes him cry: tears well, run
  down his cheeks leaving a streak and drip; he sobs, droops, pouts and slumps, then stays glum with
  the odd tear. The spell ends within about a minute, sooner if the limit clears; one cry per limit.
  Each refused thread's orb darkens under a big copy of the provider's logo and is eaten away
  behind a violet ember rim, chips falling, logo last, satellites with it. It stays gone unless the
  thread works again.

**Him**

- **Spawn and swallow:** a new agent lights his forehead T3 like violet neon, three psychic ripples
  lift off, and the orb kindles there and swings into its slot. A finished one is sucked in: lips
  in an O, spirals of air, a gulp, a lopsided grin. When the last goes, a short dance with a spin.
- **Idle:** a blank stare; now and then he looks around, stretches or hops, and every half-minute
  or so glances at one of his threads.
- **Workload:** many threads make him blink more, dart his eyes between orbs, breathe faster and
  float a little lower.
- **Power:** threads and subagents count alike; more of them float him higher and swell him
  rounder. Eyes glow from 5 and are white from 15. At 20, the most he holds, his mouth opens and
  light pours from a warm glare deep inside, god rays across his face.
- **Mood** (`mood.js`), blended, each held a few seconds (`docs/t3boii-moods.png`): dozy after 8 s
  idle (heavy lids, slow breath, head down); focused with three or more threads or one working hard
  (lids up, small frown, leaning in); satisfied for 5 to 10 s after a meal (squint, smile,
  settle-bounce, without erasing a worry); fretful while a failure is unseen or a question has
  waited 20 s (frown, quick breaths and blinks, arms in, trembling mouth, checking often).
- **Sleep:** alone with no agents for about 75 s (half that late at night) he yawns and nods off:
  lids shut, head down, slow breaths, Zs, later drool. The mouse near, a pet or a new agent wakes
  him with a start and a stretch.
- **Time of day:** late at night a little dimmer, drowsier and slower; brighter in the morning.
- **Gaze:** the mouse while it moves; otherwise his orbs, the one he is talking about, a failure or
  a question.
- **Eyes and lids:** lids wrap over his eyes and his eyes turn less as lids lower, so no pose shows
  an eye through a lid; blinks close fully. Eye glow lands only on bare eye; mouth light comes from
  the dark inside, never the lips.
- **Hands and feet:** idle hands hang half curled, fingers stirring; they splay in a stretch, spin,
  start or with power, pulse with the dance, and curl when glum, asleep, petted or fretful (thumb
  fidgeting). Held, they flop. Stretching he rises on spread toes; petted, toes curl; fretful, a big
  toe taps. Arms move from a shoulder that shrugs above level and never pass into his ball (they
  turn out along it); the skin where arm meets ball creases softly.
- **Touch:** stroking or clicking pets him (squint, smile, blush, lean in; hearts after a second of
  stroking). Dragging carries him, shaking flops his limbs, shaking hard spins him into a daze of
  circling stars.
- **Sounds** (`sounds.js`): non-verbal, deep, soft and roomy; never words or shrill. Interaction
  sounds (purr, heart bloop, click thud, pick-up whoomp, drop, shake wub, spin whoosh, dizzy drone,
  orb hum, waking murmur) always play. His own animations (spawn swell, suck and gulp, fail thunk,
  question hum, dance groove, yawn, snore, drip, stretch, sobs) play only while the mouse is on him
  or an orb, at most two at once, fading when it leaves. Each has its own cooldown, never overlaps
  itself, and varies a little in level and only downward in pitch. Clips are low-passed below about
  3 kHz with a reverb tail. **T3boii sounds** in the Subscription Usage gear menu mutes them.
- **Frame rate:** 30 fps at rest, 60 for flights, petting and dragging; paused when covered or the
  screen sleeps.
- **Reduce Motion:** flights become fades and rings stand still. Orbs step brighter instead of
  swelling; a glint is a flash and a 3% pulse; marks fade in whole, glow only, no nod; badges swap
  in place with a faint flash; eggs stay still, rims glowing amber in their last minute; failed
  orbs fade into place and only dim; the seed halo stands still. No flopping, sparks, wind, hearts,
  Zs, drool, fidgets, spins or unprompted glances; the mouth light holds; the dance is a small sway.
  Crying is a sad face with tears that well and fade; a dying orb only darkens and fades.
- **Demo:** `scripts/demo.sh` (Darwin notification `local.codex.LocalModelWidget.demo`) plays a
  ~44 s show for recordings from existing behaviour only: asleep, woken, spawns with trails,
  swallows, a question, a failure retried, a build to 20+, a Codex limit, swallows in waves, the
  dance. `scripts/demo.sh limit [provider]` (`window.t3boii.debug.limit(provider)`) fakes a 9 s
  limit on the real orbit. The demo uses the owner's projects and icons (`DemoProjects`), ignores
  real snapshots and the mouse, plays animation sounds regardless of the mouse, and holds off
  fidgets; `window.t3boii.demo(false)` stops it. Petting and shaking are recorded by hand.

### Desk Pet (Shoggoth)

The second pet, picked with **Pet** in the Subscription Usage gear menu (T3boii is the default):
the owner's model of a grey faceted blob with a dozen tentacles covered in pixel-art eyes, wearing
a yellow "UwU" mask over a flower of eight eyes. Same brain, same triggers as T3boii; only how it
shows them is its own (`bodies/shoggoth.js`). No bones: all motion deforms its lit materials.

- **As T3boii:** frame, art style, frame rate, sounds, demo, workload, time of day, trails, glints,
  queued seeds, moons, flips, PR rings, breaths. A quarter shorter on screen, being much wider. With
  Reduce Motion its tentacles barely wriggle and never tremble.
- **Lighting:** jelly. The skin goes translucent violet-grey at thin tentacle edges and underneath;
  the glint is a wet streak sliding smoothly across facets, never one facet lit white. Pixel eyes,
  eye-flower and the mask's black ink keep the scene's lights; the yellow mask is jelly.
- **Mask:** a visor hinged at the top. Whenever T3boii's mouth would open (swallow, yawn, gasp,
  shake) it flips up, half open enough to show the flower. The flower's irises take the **Shoggoth
  tint** (gear menu; red default, six presets or any colour), live.
- **Forehead:** the head above the mask. A new agent lights it violet, ripples lift off, every eye
  flashes violet, and the orb kindles there; scheduled seeds drop into it; the mending beam leaves
  from it.
- **Swallow:** mask up, the flower sucks in the wind and the orb, mask down, a gulp ripples back
  through its head. The lopsided grin is a lopsided head tilt; the dance adds tentacles waving in
  turn.
- **Places:** rings hug its round middle (top tucked a third of an orb behind its head, bottom
  across its lower tentacles); marks beside its head, failed orbs beside its lower body, eggs at its
  underside, scheduled seeds over its head.
- **Moods:** dozy, tentacles sag; focused, quicker wriggle; satisfied, settle-bounce; fretful,
  tentacles drawn in, tips trembling. Eyes and mask follow the Face table.
- **Nod and gaze:** it dips and tilts toward a new question. Its head turns to whatever T3boii
  would look at and every iris slides toward it in whole texels, less as lids lower; dizzy, they
  roll.
- **Eyes:** pixel art (`scripts/draw_shoggoth_eyes.py`): ink almond with fold lines, shaded white,
  grey ringed iris, slit pupil, glint; 64 texels an eye on the body, 128 on the flower, sampled
  nearest. Eye and iris are separate layers; the shader (`bodies/shoggoth-eyes.js`) places the
  iris, then real lids (grey skin, dark crease, black lash line) meeting on a seam the face bends.
  All eyes blink and droop together, worked on the drawn mip level's texel grid so small eyes
  still close whole. Power whitens only bare eye, brightest in the middle, pupil and iris showing
  until 15 agents.
- **Power:** floats and swells, tentacles lift and spread; eyes glow from 5, white from 15; at 20
  the mask lifts and light pours from the flower.
- **Failure:** tentacles recoil, head jolts, then it frowns at the orb, head dipped toward it.
- **Limits:** it darkens and droops, sobs shudder through its tentacles, and its front eyes weep
  dark glassy ooze down its skin; glum, it stays dim with the odd drop.
- **Sleep:** eyes shut, head and tentacles droop, slow breaths, Zs; later drool from under the
  mask's lower edge. It wakes with a start and stretches its tentacles.
- **Touch:** petted, it squints, flushes pink, leans in, hearts pop. Shaken, tentacles swing on
  springs; shaken hard, it spins with them flung out, then is dizzy with stars.
- **From Blender:** the flower follows its node graph (`docs/shoggoth-shader-nodes.png`): nearest
  sampling, irises (HSL lightness 0.15 to 0.37) times the tint, the RGB curve as min(1, x / 0.25),
  alpha cut at 0.5, textures clipped outside their image. One change: only iris-layer texels take
  the tint, so blended mips never speckle outlines. The body's eyes are untinted.

#### Face

One table (`bodies/shoggoth-face.js`) gives each state its eyes and what the two U's of the
"UwU" become. The w never changes. Each U is redrawn every frame as a lit black stroke with the
font's weight, and emotes blend point by point along it. Rows are laid over Idle in order, each by
how much its state holds now, so a later row wins and nothing snaps. Lids close at least as far as
the row says; the brain's blinks still close them fully.

| State | When | Eyes | Mask U's |
|---|---|---|---|
| Idle | otherwise | open | the font's U |
| Dozy | the dozy mood | lids heavy and flat, partly down | a half-shut eye under a flat lid line |
| Focused | the focused mood | lids up, a little flat | narrowed under brows sloping toward the middle |
| Power | 5 agents and over, full at 15 | open, iris a touch larger | wide round O's, lit |
| Fretful | the fretful mood | open, iris small | small round eyes under worried brows, trembling (`tremble`) |
| Satisfied | after a meal, the lopsided grin, the dance | a happy squint, seam bent up like ^ | ^ ^ arcs |
| Petted | stroked or clicked | a deeper happy squint | ^ ^ arcs |
| Sleep | asleep | shut, seam a closed smile | shallow closed-eye curves |
| Crying | a limit, and glum after | half shut, seam bent down | TwT: shut eyes, each with a stream to a drop, trembling a little |
| Surprised | a new agent, waking with a start, a flinch | wide, iris small | small o's |
| Dizzy | spun round, and dizzy after | open, irises rolling | spirals |

At 20 agents the mask lifts, so the power O's show only from 5 to 19.

## 6. Do's and Don'ts

**Do**

- Keep native SwiftUI materials, system type and macOS control behaviour.
- Keep it compact, glanceable and quiet, with short practical labels.
- Use green only for the loaded model and red only for destructive actions that name their target.
- Order process rows by memory, highest first.
- Make state readable without colour alone: active, pending, disabled and error states need text or
  control state too.

**Don't**

- Make it feel like a web app squeezed into a Mac panel.
- Use flashy gradients, hero type, gamer or terminal themes, decorative illustrations, heavy
  branding or novelty controls.
- Add marketing copy, onboarding tours, feature explainers or pricing-style layouts.
- Add shadows inside cards, gradient text, side-stripe accents or decorative motion (the desk pet
  is the one exception).
- Replace native controls with custom ones unless the system control cannot express the state.
- Hide Force Quit behind an unlabeled icon, a swipe or any ambiguous destructive affordance.
