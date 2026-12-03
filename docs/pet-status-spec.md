# T3boii: canon and status behaviour

What T3boii shows about T3 Code's threads, and the owner's decisions behind it. The canon below
wins over any other text. For visible detail (sizes, colours, timing), `DESIGN.md` is the later
word. The wire contract is `Sources/ModelWidgetCore/Feed/FeedSchema.swift`; `AGENTS.md` maps the
code.

## Canon

The owner's decisions:

- **No environment.** No weather, island or background. The work goes into T3boii himself.
- **No T3 patches.** He stands alone from T3 Code. A **sidecar** (`t3boii-feed`) polls T3, diffs
  what it sees into events and serves a live feed. A native T3 event stream can replace the polling
  later without changing the feed.
- **No beams between threads**, because the sender of a message is unknown.
- A thread **starts** out of the psychic T3 on his forehead.
- A thread that **finishes** is sucked into his mouth.
- **Settled is never shown**, and there is no belly glow.
- Orb behaviour:
  - an orb's orbit speed and pulse follow its activity, capped;
  - a message flies in as a glint from **behind him**, and the orb gulps it;
  - queued messages are small glass seeds circling the orb;
  - a pending question floats as a question mark; he does not hold it;
  - a failed thread floats as a cracked, sputtering shape;
  - a snoozed thread is an egg at his feet that hatches;
  - subagents are moons;
  - a provider change flips the logo;
  - a PR gets a ring.
- His **mood** is one of: dozy, focused, satisfied, fretful.
- **Halo seeds** for scheduled tasks are a flagged prototype.

## Who answers (standing rule)

A `!` approval belongs to the thread's own bot, which decides it itself and does not wait on the
owner. Only spending, publishing, sending, or destructive or irreversible actions go to the owner.
The `!` shows the bot deciding; it is not a request to the owner.

## Unknown is not finished

An orb is swallowed only on positive evidence that its thread ended: T3 listing it with an ending
status (`completed`, `interrupted`, ...). Never because T3 was unreachable, slow, restarted or
refused the token.

| What the feed sees | What happens |
|---|---|
| T3 lists the thread as ended | `finished`: he swallows it |
| A source can't be read this poll | Nothing. Its orbs stay as they were |
| A thread missing from 2 good readings without an ending | `vanished`: it fades where it is |
| T3 restarted, or the token changed | The next good reading is taken silently (a resync). Orbs it no longer lists fade |
| A feed still warming up (first reads) | Nothing until its reading is whole |
| A Grok Bot agent missing from a good roster read | Finished (`quiet`): the roster lists every agent |

Enforced by `FeedWorldChecks`, `scripts/verify.sh --full` (the T3 restart drill) and
`Tests/Pet/feed.test.mjs`. Code: `Feed/FeedWorld.swift`, `Resources/Pet/feed.js`.

**Feed health** (`source` in the state): `live` within 10 s of a good T3 poll, `lagging` to 20 s,
then `stale`. While stale, orbs stop breathing and desaturate a little; nothing spawns or is
swallowed, because no reading arrives to say so. There is no separate offline or unauthorized
state.

## The feed, briefly

- The sidecar polls every 2 s while there are orbs, 5 s without, backing off to 4, 8 and 15 s
  while T3 can't be read. T3 tool calls are capped at 3 a second (a bucket of 10).
- A thread's activity is how fast its timeline grows: items a minute, smoothed over about 12 s,
  scaled so 30 a minute reads as 1, in steps of 0.05.
- State is truth; events only choose how a change is animated. A missed event costs a plain
  fade, never a wrong scene.
- Flags: `queue` and `seeds`, both on by default (`Feed/FeedFlags.swift`).
- The app relays the feed to the page in 100 ms batches. The page never touches the network.

## Status behaviour

Every rate that can change advances a phase by `dt`; shakes use `tremble()`. Reduce Motion turns
flights into fades, stills the rings and drops bobbing and shivering throughout.

### Start: out of his forehead

- The T3 on his forehead lights, three psychic ripples lift off it, and the orb kindles in its
  glow (0.3 s) and floats out to its ring slot (1.6 s in all). His eyes follow it.
- A thread that returns after a lull keeps its orb, which glows briefly. It is never a second orb.

### Finish: swallowed

- A tug (0.3 s), then a short spiral into his open mouth on a rush of wind (1.3 s), then a gulp.
  Several at once queue 0.22 s apart.
- After a gulp he is **satisfied** for a while. The last orb gone sets off his all-done dance.
- An egg whose thread finishes hatches first; a question mark's hook retracts first.

### Working: speed and pulse follow activity

- Orbs ride rings round his body; ring 0 laps in 22 s, outer rings slower. More orbs fill more,
  wider rings; nothing hides behind a count.
- A ring laps up to 1.6× faster with the mean activity of its orbs. A busy orb presses ahead
  within its slot by up to a quarter slot, never past its neighbours.
- Each orb breathes: period 3.4 s idle down to 0.95 s flat out, swelling 1.2% to 5%, and up to
  12% brighter at the crest past activity 0.6.
- A thread quiet for 3 minutes drifts out from its ring and dims, fully by 10 minutes.
- What a thread is doing trails behind its orb as faint glowing words (44 characters at most).

### Message: a glint from behind him

- A bright bead with a tail of motes comes round from behind his body to the orb (0.85 s), which
  gulps it: a squash along the glint's way, an overshoot, a springy return, a flash and a faint
  ring. His eyes flick to it.
- Colour: warm white (`#FFF1D0`) from the owner, cool cyan (`#7FDBFF`) from anything else (a
  delegating parent, an MCP caller, a bot), which T3 does not tell apart.
- At most 3 in flight; an orb gulps at most once every 0.6 s; extras fold into one larger glint.
- Messages that arrived while the page loaded are not replayed.

### Queued messages: seeds round the orb (flag `queue`)

- Up to 3 small glass seeds circle the orb on its first moon ring, between any moons. More than 3
  makes the last one bigger; there is no numeral.
- A message taken off the queue keeps its seed until its glint lands; then the orb draws the
  front seed in. A message cancelled from the queue drops its seed.

### Question or approval: a floating mark

- The orb leaves its ring for the ask arc beside his head and shrinks into the dot of a lit, amber
  glass `?` (a question) or `!` (an approval), its hook growing up out of the dot (0.9 s). He never
  holds it. Clicking the dot opens the thread.
- Slots alternate right and left of his head, oldest ask first, 6 to an arc, with a further arc of
  smaller dots beyond that.
- The mark bobs (2.4 s) and sways (3.1 s) on fixed periods; its glow pulses over 2 s, widening
  after a minute of waiting. No rate ever quickens.
- A mark stays at least 1.2 s once formed. Answered, the hook pulls back into the dot (0.35 s) and
  the orb returns to its ring.
- He nods and glances at each new mark; while fretful, back at the oldest every 4 to 7 s.
- Questions and approvals are told apart by T3's pending requests: questions are counted, the rest
  are approvals. The `!` follows "Who answers" above.

### Failure: cracked and sputtering in the worry zone

- The orb cracks and reddens, jolts on its ring (0.6 s), then flies to the worry zone below and
  beside him (30° to 60° below his middle, alternating sides, 4 to a row), chipped and at 0.85
  scale.
- It shivers faintly and, every 1.6 to 3.2 s, sputters 3 to 6 ember chips with a flicker. He
  flinches and frowns, and it feeds **fretful**.
- **Seen** when hovered for 0.6 s, clicked, or settled or archived in T3: it greys, sinks and fades
  over 20 s. An unseen failure outlives its thread for up to 10 minutes.
- **Retry:** the same thread running again mends in place: a thin beam from his forehead T3, the
  red draining as it seals (1.5 s), then it flies home. Never a second orb.
- A failure caused by a provider's rate or usage limit is a limit instead (below).

### Snoozed: an egg at his feet

- The orb descends and becomes a frosted egg in a row at his feet: up to 6, soonest to wake in the
  middle. It breathes very slowly (6 s, 1%).
- In the last minute before waking it rocks, growing to 6°; in the last 20 s it hops every 6 s.
- On waking it cracks (0.3 s), splits into two 3D half-shells that tumble away (0.6 s), and the orb
  pops out to wherever its thread now belongs, or is swallowed if it finished.

### Subagents: moons

- A thread's subagents circle its orb on their own small rings at half size, wearing only their
  provider's logo. They rise out of the parent and fly back into it when done.
- Moon rings lap up to 1.5× faster with activity. A parent stays while any moon circles it.

### Moods

Blended on springs, never stepped, each held a minimum time once entered (`mood.js`):

| Mood | When | Look |
|---|---|---|
| Dozy | Nothing active for 8 s | Heavy lids, slow breath, head down; sleep follows at 75 s (sooner at night) |
| Focused | 3+ active, or 1+ working hard | Lids up, a concentration frown, leaning in, quicker breath |
| Satisfied | Just swallowed one (5 s, +2 s per further gulp, 10 s at most) | Contented squint and smile, a settle-bounce |
| Fretful | An unseen failure, or a question waiting 20 s | Frown (deeper with severity), quick shallow breath, quick blinks, arms in, a faint mouth tremble |
| Neutral | Otherwise | The default look |

Fretful outranks the rest; a meal still shows through it, keeping 30% of the fret. Limits
(crying), handling (petting, dragging, spinning) and the all-done dance override the mood's body
while his face still blends.

### Provider or model change

- A new provider: the badge flips edge-on (0.18 s), swaps, and flips back (0.24 s), with a rim
  flash in the new provider's colour (0.6 s).
- A new model alone: just the flash, at half strength (0.4 s).

### PR ring (not fed)

The page draws a thin lit band round an orb with a pull request: silver with a light running round
while checks run, green on pass, red and broken on fail, fading out when there is none. **The feed
does not read pull requests yet**, so the ring never shows on live data; `pr` is not a known flag.

### Halo seeds: scheduled tasks (prototype, flag `seeds`)

- Each enabled scheduled task is a glossy teardrop in its provider's colour on a small halo over
  his head, turning on a fixed 40 s lap.
- It glows as its run nears, over the last 5 minutes. A failed last run shows a hairline crack.
- When it runs, the seed drops into his forehead T3, which flares; a task bound to a thread with an
  orb out sends a glint to that orb instead.
- The owner judges this prototype.

### Limits

A provider refusing a thread for a rate or usage limit makes its orb darken under a big copy of
the provider's logo and dissolve where it is (2.7 s). He cries, then stays glum while the limit
lasts, for 60 s at most. A limit he has already cried over never sets him off again.

### Performance

He renders at 30 fps at rest and 60 fps during flights, glints, hatches, handling and other
motion. Effects are lit 3D meshes in his scene, created as needed and disposed after.

## Not built

From the original plan, still open:

- A coalesced forehead flare and a 6-orb cap for many simultaneous starts; an anticipation beat
  before a start.
- Swallowing large batches in waves with at most 4 orbs in flight.
- Question marks creeping closer to his face after 5 minutes.
- A parent gulping a returning moon, and a parent swell as a moon rises.
- PR reading in the feed (the ring is drawn, never fed).
- `offline` and `unauthorized` feed states, with orbs dimming.
- A `?perf` overlay and a measured frame budget.
