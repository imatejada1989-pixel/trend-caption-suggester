# Security invariants (trend caption suggester)

These are the rules the TLA+ sketch (`flow.tla`), the Mermaid statechart (`flow.mmd`), the side-effect lint (`lint_side_effects.py`) and the tests all encode.

1. **No publish, schedule, or delete.** The suggester has no action that posts to Instagram, TikTok, YouTube, X, or any other network, and no scheduling-tool create, edit or delete call. Suggestions end in a local file and a human-review state.

2. **No scheduling-tool writes.** The suggester does not import or call any scheduling or social media management tool. Applying a suggestion to a scheduled post is a separate, human step.

3. **No live trend scan.** A `--live` flag stops before any network call, sign-up or spend. The suggester only reads local JSON files.

4. **No secrets in captions.** Captions, titles and hashtags must not contain tokens, `$file:` references, local machine paths, or analytics keys. `caption_guard` runs on every suggested text and never writes a log.

5. **Caption rules still apply.** Clip numbers, sequence numbers, timestamps, empty captions, file references, and hashtag-cap and YouTube-title shape rules are enforced. A violating draft is held in the `blocked` list, not emitted as ready.

6. **Rate limits stay with the human.** The suggester does not schedule posts or count them against platform posting caps.

7. **No network access.** The project modules import no HTTP, socket or subprocess libraries, which `lint_side_effects.py` checks.

8. **Same source idea, varied captions.** Suggestions propose per-channel caption and series variants for the same trend. They never post or attach media.

9. **Human approval is required.** Every suggestion is marked `needs_approval: true`.
