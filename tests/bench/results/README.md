# Raw benchmark results

Results behind [`docs/benchmarks.md`](../../../docs/benchmarks.md). Judge: Claude Opus 4.5 through
Martian's pipeline (see [`../README.md`](../README.md)).

| File | What's in it |
|---|---|
| `martian/sukkal_reviews.json` | Sukkal's review of each of Martian's 50 PRs, as `sukkal post all` would post it, with cost and time |
| `martian/sukkal_candidates.json` | The problems Martian's extract step took from those reviews |
| `martian/evaluations_same_judge.json` | Our judge's verdicts for Sukkal and for Claude Code, per PR |
| `sandbox/benchmark_data.json` | The 20 sandbox PRs: golden problems and both tools' reviews |
| `sandbox/candidates.json`, `sandbox/evaluations.json` | Extracted problems and verdicts for both tools |
| `sandbox/runs.json` | Time, cost and turns of every run |
