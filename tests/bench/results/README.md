# Raw benchmark results

Results behind [`docs/benchmarks.md`](../../../docs/benchmarks.md). Judge: Claude Opus 4.5 through
Martian's pipeline (see [`../README.md`](../README.md)).

| File | What's in it |
|---|---|
| `martian/sukkal_reviews.json` | Sukkal's review of each of Martian's 50 PRs, as `sukkal post all` would post it, with cost and time |
| `martian/sukkal_candidates.json` | The problems Martian's extract step took from those reviews |
| `martian/evaluations_same_judge.json` | Our judge's verdicts per PR for Claude Code, Sukkal, and the variants of section 3: `sukkal-raw` (every runner candidate), `sukkal-original` (the first run's verifier verdicts, judged again), `sukkal-old-clean` and `sukkal-new-clean` (the old and new verifier replayed on clean prompts) |
| `martian/funnel.json` | Per PR: runner candidates, verifier calls (and how many carried the session's own notes), kept, dropped, saved |
| `martian/found_then_lost.json` | The 18 golden problems the runners found and the saved review lost, with the stage and the verifier's reason |
| `sandbox/benchmark_data.json` | The 20 sandbox PRs: golden problems and both tools' reviews |
| `sandbox/candidates.json`, `sandbox/evaluations.json` | Extracted problems and verdicts for both tools, and for the verifier replays (`sukkal-old-clean`, `sukkal-new-clean`) |
| `sandbox/runs.json` | Time, cost and turns of every run |
