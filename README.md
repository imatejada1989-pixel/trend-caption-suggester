# Trend Caption Suggester

An offline Python tool that turns saved trend search results into per-channel caption, title and series suggestions for short gaming clips. It merges and ranks trends from several platforms, drops old posts, duplicates, items already shown and engagement bait, drafts a different caption for each channel, checks every draft against caption rules, and writes the suggestions to local files for a person to review.

The sample topic is GTA 6. All sample trends, creator names, channel names (`channel_a` to `channel_f`) and links are fictional sample data. The tool never connects to an account, never posts or schedules anything, and uses only the Python 3.9+ standard library.

- Live demo (static record of the sample run): https://imatejada1989-pixel.github.io/trend-caption-suggester/
- Recorded sample run: [`samples/sample-run-output.txt`](samples/sample-run-output.txt)

## What it does

- Reads one local JSON file per platform (TikTok, X, YouTube, Reddit, Hacker News), in the shapes returned by common trend search tools.
- Drops posts older than the time window (`--since`, default 24h), duplicate URLs, near-duplicate text, and items listed in a `--seen` file.
- Ranks the rest by engagement within each platform, absolute reach and freshness.
- Judges the ranked list: engagement bait is dropped, and Hacker News or Product Hunt items are kept as intel only, not clip picks.
- Picks a named series for each channel from the trend text, for example "Stay or Crash", "Open-World Test", "Wait for the Face", "Replay This" or "Scene Cuts".
- Drafts a hook, an engagement line and hashtags for each channel, plus a title for YouTube channels.
- Checks every draft with `caption_guard`: no clip or sequence numbers, no timestamps, no file references or local paths, no tokens, and no wording likely to trip platform moderation. It also checks the hook and engagement lines, the per-platform hashtag caps, and the YouTube title shape.
- Holds any draft that fails a check in a `blocked` list instead of presenting it as ready.
- Writes `suggestions.json` and `suggestions.md`, marks every suggestion as needing approval, and stops.
- Refuses `--live`: a live trend scan would need an external service account, and the tool exits before any network call.

## How it works

```
local trend JSON (one file per platform)
  -> merge rows and drop posts outside the window
  -> dedupe, drop already-seen items, rank
  -> judge: drop engagement bait, set aside intel-only items
  -> for each clip pick and each channel: pick series, draft caption and title
  -> caption guard: pass, or hold in the blocked list
  -> write suggestions.json and suggestions.md
  -> human review (nothing is published or scheduled)
```

The flow is specified in [`flow.tla`](flow.tla) (TLA+ sketch with safety invariants) and [`flow.mmd`](flow.mmd) (Mermaid statechart). [`tests/test_flow_model.py`](tests/test_flow_model.py) enumerates the same state machine and checks that no publish, schedule, delete, scheduling-tool write or live scan state is reachable, and that human review always follows the write. The invariants are listed in [`INVARIANTS.md`](INVARIANTS.md).

## Repository layout

| Path | Contents |
| --- | --- |
| `suggest_from_trends.py` | Command-line entry point: merge, judge, draft captions, guard, write output |
| `doomscroll_merge.py` | Merge and rank script for trend search results (third-party, see License) |
| `caption_guard.py` | Caption and title checks |
| `lint_side_effects.py` | Static check that the project modules make no network, posting or scheduling-tool calls |
| `fixtures/` | Fictional sample trend files and a sample `seen.json`, plus `make_sample.py` which regenerates them with fresh timestamps |
| `samples/` | Recorded sample output: `suggestions.json`, `suggestions.md`, `sample-run-output.txt` (sample data) |
| `tests/` | 14 tests: merge and filtering, series and caption rules, guard holds, live-scan refusal, side-effect lint, and the flow model |
| `test-results.txt` | Recorded output of the test suite |
| `flow.tla`, `flow.mmd` | TLA+ sketch and Mermaid statechart of the flow |
| `INVARIANTS.md` | Security invariants |
| `docs/index.html` | Static demo page for GitHub Pages (sample data) |
| `licenses/` | License of the bundled merge script |

## Run the sample

```bash
python3 fixtures/make_sample.py
python3 suggest_from_trends.py \
  --topic "GTA 6" --since 24h --seen fixtures/seen.json \
  --source tiktok=fixtures/tiktok.json \
  --source x=fixtures/x.json \
  --source youtube=fixtures/youtube.json \
  --source reddit=fixtures/reddit.json \
  --source hn=fixtures/hn.json \
  --out samples/suggestions.json
```

`make_sample.py` writes the sample files with timestamps relative to the current time, so the 24-hour window works whenever it is run. Each `--source` is `PLATFORM=FILE`. The markdown report is written next to the JSON file.

To use your own data, save trend search results as JSON files and pass them with `--source`.

## Run the tests and checks

```bash
python3 -m unittest discover -s tests -v
python3 lint_side_effects.py
python3 doomscroll_merge.py --selftest
```

Result: 14 tests, all passing. See [`test-results.txt`](test-results.txt).

## Recorded sample output

Sample data. Excerpt from [`samples/suggestions.md`](samples/suggestions.md):

```
Topic: GTA 6, window 24h, 5 clip picks from 7 merged posts.
Coverage: hn 1, reddit 1, tiktok 2, x 1, youtube 2; dropped 1 older, 2 duplicates, 1 already seen.

## Story 1: Nova Plays (ready for review)

Nova Plays was not ready for this GTA 6 crash in Vice City

- channel_a (instagram, Stay or Crash), guard: pass
  Hook: Nova Plays: would you stay or leave?
- channel_b (tiktok, Stay or Crash), guard: pass
  Hook: Nova Plays, would you stay or leave?
- channel_c (youtube, Stay or Crash), guard: pass
  Title: Nova Plays: would you stay or leave? | GTA 6
- channel_d (youtube, Wait for the Face), guard: pass
  Title: Don't look away from Nova Plays | GTA 6
- channel_e (instagram, Scene Cuts), guard: pass
  Hook: Scene cut: Nova Plays in Vice City
- channel_f (tiktok, Scene Cuts), guard: pass
  Hook: Scene cut: Nova Plays in Vice City

## Story 4: Pixel Pilot (ready for review)

Pixel Pilot vs the open world, he will not stop exploring Leonida

- channel_a (instagram, Open-World Test), guard: pass
  Hook: Pixel Pilot vs the open world.

## Intel only (not a clip pick)

- Show HN: a GTA 6 map explorer that is not a clip (hn)

## Dropped as engagement bait

- giveaway comment AI for my GTA 6 course free download
```

A live scan request is refused:

```
$ python3 suggest_from_trends.py --live --source x=fixtures/x.json
Stopped: a live trend scan needs an external trend service account, a login, and credits. No sign-up, no network call, and no spend was made.
```

## Optional external trend source

The tool works entirely from local JSON files. Trend results can come from any tool that saves search results in the supported shapes. One such option is the "doomscroll" trend research skill from the treg tool gateway (https://github.com/superdesigndev/treg), which is not included here and is not required. A live scan through such a service would need its own account and credits.

## License

`doomscroll_merge.py` is the merge script from the doomscroll skill in https://github.com/superdesigndev/treg (commit `4508c9b`), copyright (c) 2026 Superdesign Dev Pty Ltd, licensed under the Apache License 2.0 with additional terms. The license text is in [`licenses/treg-LICENSE.txt`](licenses/treg-LICENSE.txt). Only the header comment was changed.

## Author

Ymairis Tejada
