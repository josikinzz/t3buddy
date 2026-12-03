<img src="Resources/favicon.svg" alt="" width="56" height="56">

# t3buddy

A macOS desktop companion for [T3 Code](https://github.com/pingdotgg/t3code): **T3boii**, a 3D desk pet who wears your running agents as orbs, plus a set of quiet dashboard cards for local models, subscription usage, memory and tokens.

<p align="center">
  <img src="docs/t3boii.png" alt="T3boii with his agents orbiting him as glowing orbs" width="420">
  <img src="docs/shoggoth.png" alt="The shoggoth, the alternative pet, with the same orbs" width="420">
</p>

## The pet

Each active T3 Code thread is an orb on a halo around him, showing its project's icon and its provider's logo (Claude, Codex, Cursor, Grok, Kimi, OpenCode, Pi, Antigravity).

- **Starts and finishes.** New threads glow out of the T3 on his forehead, and finished ones are swallowed. When all of them are done, he dances.
- **Activity.** A short trail says what each thread is doing ("running swift build", "thinking…"). Subagents circle their parent as moons.
- **Waiting.** A thread with a question becomes a lit amber `?` beside his head, and an approval becomes `!`. Click the orb to open the thread in T3 Code.
- **Trouble.** A failed thread's orb cracks and turns red. When a provider hits a usage limit, he cries and that provider's orbs crumble under its logo.
- **Life.** You can pet, drag, shake and spin him. He fidgets, yawns and falls asleep when nothing is running, and he honours Reduce Motion. His sound effects are soft and wordless, and you can turn them off.
- **Pet** in the Subscription Usage card's gear menu swaps him for the shoggoth, a many-eyed blob in a smiley mask that does all of the same things its own way.

Grok Bot agents show up as orbs too when that app is installed.

## The cards

One transparent window sits at desktop level, on every Space. You can drag the cards to reorder them, and each card has a gear menu.

| Card | Shows |
|---|---|
| Local Models | The model loaded in Bonsai, Magnitude or Ollama, with an Unload button |
| Subscription Usage | 5-hour, weekly and monthly quota for the Claude, Codex and Kimi accounts on this Mac, and Grok Bot's last weekly reading |
| Process Memory | Unified memory pressure and the heaviest processes, each with Force Quit |
| Tokens | Today's total, plus a 7-day per-provider graph from local Claude Code, Codex and Kimi logs |

**Idle hide:** after 10 minutes with no input (you can change this or turn it off), the app hides other apps so the desktop reads as a dashboard. It skips this while a video or call holds the display awake.

## Requirements

- macOS 14 or later, and Swift 5.9 or later (Xcode 15 or the Command Line Tools)
- A T3 Code server on this Mac, installed through its normal runtime (`~/.t3/runtime`)
- Node, for the pet tests in `scripts/verify.sh`

## Quick start

```bash
scripts/verify.sh               # build, Swift checks, pet tests (~10 s); --full adds the T3 restart drill
scripts/package_app.sh          # release build to "outputs/Local Model Widget.app"
scripts/run_widget.sh           # open it
scripts/install_launch_agent.sh # start at login (uninstall_launch_agent.sh undoes it)
```

`run_widget.sh` reuses an existing bundle, so run `package_app.sh` again after changing the source. The app has no Dock icon. To quit it, use a card's gear menu.

**Demo:** with the app running, `scripts/demo.sh` plays a 44-second scripted show for screen recordings. `scripts/demo.sh limit [provider]` fakes a usage limit.

## How it connects to T3 Code

```
T3 Code MCP server ──(read-only, ≤3 calls/s)──▶ t3boii-feed ──(loopback SSE)──▶ app ──▶ pet page (WKWebView)
```

- **Read-only.** The bundled helper, `t3boii-feed`, polls T3 Code's MCP server using only read tools: every 2 s while threads are active and every 5 s when idle. It finds the server through `~/.t3/userdata/server-runtime.json` and follows it across restarts.
- **Sign-in.** The token comes from T3's MCP OAuth (PKCE) with an `orchestration:read` pairing code minted by the `t3` CLI, so no browser is needed. It is stored at mode 0600 in `~/Library/Application Support/LocalModelWidget/`.
- **Unknown is not finished.** While T3 can't be read, the orbit keeps what it last saw and greys slightly. An orb is swallowed only when T3 says its thread ended.
- **Local only.** The pet page makes no network requests. Orb clicks open only loopback URLs.

## Troubleshooting

When the connection works, `t3-mcp-token.json` exists and a new T3 thread appears as an orb within a few seconds. Problems are logged, never shown in the UI. Look for lines starting `T3boii:` in `/tmp/local-model-widget.err.log` (LaunchAgent) or in `log show --last 10m --predicate 'process == "LocalModelWidget"'`.

| Log line | Fix |
|---|---|
| `T3 not reachable` | Start T3 Code. `curl -X POST <origin>/mcp` should return `401`. |
| `the feed helper is gone` | Run `scripts/package_app.sh` again; the helper's own lines start with `t3boii-feed:`. |
| `connect failed (noCLI)` | No executable `t3` was found under `~/.t3/runtime/versions/`. Install T3 Code's runtime. |
| `connect failed (pairingFailed…)` | Run `t3 auth pairing create --scope orchestration:read --ttl 2m --json` by hand and read its error. |
| `rejected the MCP token` | Nothing to do: it reconnects. **Connect T3** in the Subscription Usage gear menu does it now. |

## Layout

```
Sources/ModelWidgetCore/        data sources and pure logic; Feed/ is the T3 feed
Sources/LocalModelWidgetPanel/  card layout
Sources/LocalModelWidget/       the app: cards, pet window, feed relay
Sources/T3boiiFeed/             the t3boii-feed helper
Resources/Pet/                  the pet page: three.js scene, bodies, sounds
Tests/                          Swift checks and Node pet tests
scripts/                        verify, package, install, demo, stills, model builds, publish
docs/                           pet canon and status spec, decisions
```

Contributors and agents should start with [AGENTS.md](AGENTS.md). [DESIGN.md](DESIGN.md) covers how things look and move.

## Licence

The code is [MIT](LICENSE). The third-party assets keep their own terms:

- three.js (vendored in `Resources/Pet/vendor/three`): MIT
- T3boii (`Resources/Pet/T3-rigged.glb`): designed by [@maria_rcks](https://x.com/maria_rcks), modelled with Meshy, and animated by Sol 6.1 and Opus 5.5
- The shoggoth (`Resources/Pet/shoggoth.glb`): supplied by the owner. Its author and terms are unconfirmed.
- Provider logos (`Resources/Pet/badges`): their owners' marks, used only to identify each provider. Sources are in [SOURCES.md](Resources/Pet/badges/SOURCES.md).
- Sound effects (`Resources/Pet/sfx`): generated with ElevenLabs
