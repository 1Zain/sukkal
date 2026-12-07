# Benchmarks

Two benchmarks, both scored by the same independent judge: the pipeline of
[Martian's Code Review Bench](https://github.com/withmartian/code-review-benchmark) (MIT), with
Claude Opus 4.5 as the judge (the default on Martian's dashboard). Results are in
[`docs/benchmarks.md`](../../docs/benchmarks.md); the raw outputs are in `results/`.

| File | What it does |
|---|---|
| `martian.py` | Sukkal on Martian's offline set: 50 real PRs from Sentry, Grafana, Cal.com, Discourse and Keycloak with 173 human-written golden comments |
| `sandbox.py` | Sukkal and Anthropic's official `code-review` plugin side by side on 20 sandbox PRs (16 with planted problems, 4 clean) |
| `sandbox_golden.json` | Plain-language golden comments for the sandbox's planted problems, in Martian's format |
| `claude_judge.py` | Runs a step of Martian's pipeline with its LLM calls sent through `claude -p` instead of an API key |
| `funnel.py` | Where a review's candidates went (runners → verifier → saved), rebuilt from Claude Code's transcripts, for runs made before reviews saved their `dropped` list |

## How the judge runs

Martian's pipeline calls an OpenAI-compatible API. `claude_judge.py` swaps only that client: every
call becomes `claude -p` on the same model, with Martian's own system message as the whole system
prompt, no tools, no settings and no saved session. The prompts, the steps and the scoring are
Martian's, unchanged. One difference: `claude -p` has no temperature setting (Martian uses 0).

To check the swap, the official `claude-code` reviews already in Martian's data were judged again
this way and compared with Martian's published judgments (see `docs/benchmarks.md`).

## Reproduce

Needs Claude Code, the GitHub CLI and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/withmartian/code-review-benchmark
cd code-review-benchmark/offline && uv sync
OFFLINE=$PWD
```

**Martian's offline set**

```bash
# Sukkal reviews the 50 PRs (read-only, nothing posted), then adds them to Martian's data as "sukkal"
python3 tests/bench/martian.py review --data $OFFLINE/results/benchmark_data.json --out /tmp/sukkal-bench
python3 tests/bench/martian.py export --data $OFFLINE/results/benchmark_data.json --out /tmp/sukkal-bench
python3 tests/bench/martian.py inject --data $OFFLINE/results/benchmark_data.json --out /tmp/sukkal-bench

# Martian's steps 2, 2.5 and 3 for the new tool, then the dashboard's Core F2 table
cd $OFFLINE
export MARTIAN_API_KEY=unused MARTIAN_MODEL=anthropic/claude-opus-4-5-20251101 CLAUDE_JUDGE_CONCURRENCY=20
J=/path/to/sukkal/tests/bench/claude_judge.py
uv run python $J code_review_benchmark.step2_extract_comments --tool sukkal
uv run python $J code_review_benchmark.step2_5_dedup_candidates --tool sukkal
uv run python $J code_review_benchmark.step3_judge_comments --tool sukkal
uv run python -m analysis.score_profiles --model anthropic_claude-opus-4-5-20251101 --profile core --beta 2
```

The table above mixes Sukkal (our judge) with Martian's published judgments of the other tools. For
the same-judge comparison, judge `claude-code` again into its own file, add Sukkal's judgments to it
and score that:

```bash
uv run python $J code_review_benchmark.step3_judge_comments --tool claude-code --force \
  --evaluations-file /tmp/claude-code.json
mkdir -p same/anthropic_claude-opus-4-5-20251101
python3 -c "import json; m='results/anthropic_claude-opus-4-5-20251101/evaluations.json'; c=json.load(open('/tmp/claude-code.json')); s=json.load(open(m)); [c.setdefault(u, {}).update(sukkal=t['sukkal']) for u, t in s.items() if 'sukkal' in t]; json.dump(c, open('same/anthropic_claude-opus-4-5-20251101/evaluations.json', 'w'))"
uv run python -m analysis.score_profiles --results-dir same --model anthropic_claude-opus-4-5-20251101 --profile core --beta 2
```

**Found, then lost?** Judge every candidate the check runners found, before the dedupe and the
verifier, as the tool `sukkal-raw`, next to `sukkal`. A golden problem `sukkal-raw` finds and `sukkal`
doesn't was found and then dropped.

```bash
python3 tests/bench/martian.py export --raw --data $OFFLINE/results/benchmark_data.json --out /tmp/sukkal-bench
python3 tests/bench/martian.py inject --raw --data $OFFLINE/results/benchmark_data.json --out /tmp/sukkal-bench
# runs before the `dropped` list (0.3.0-rc.3): rebuild it from the transcripts instead
#   python3 tests/bench/funnel.py rebuild --out /tmp/sukkal-bench
#   python3 tests/bench/funnel.py inject --data $OFFLINE/results/benchmark_data.json --out /tmp/sukkal-bench
cd $OFFLINE
for step in step2_extract_comments step2_5_dedup_candidates step3_judge_comments; do
  uv run python $J code_review_benchmark.$step --tool sukkal-raw
done
```

**Sandbox, side by side**

Needs the sandbox repo from `tests/e2e/build_sandbox.py` (it writes `tests/e2e/results/manifest.json`,
which names the repo and its local clone).

```bash
python3 tests/bench/sandbox.py run sukkal --out /tmp/sandbench
python3 tests/bench/sandbox.py run code-review --out /tmp/sandbench
python3 tests/bench/sandbox.py build --out /tmp/sandbench     # → /tmp/sandbench/bench/results/benchmark_data.json

# Martian's steps run from the folder that holds results/, so link its package there
cd /tmp/sandbench/bench
ln -s $OFFLINE/code_review_benchmark . && ln -s $OFFLINE/analysis .
for step in step2_extract_comments step2_5_dedup_candidates step3_judge_comments; do
  uv run --project $OFFLINE python $J code_review_benchmark.$step
done
uv run --project $OFFLINE python -m analysis.score_profiles --model anthropic_claude-opus-4-5-20251101 --profile core --beta 2
cd - && python3 tests/bench/sandbox.py report --out /tmp/sandbench   # time, cost, comments on clean PRs
```

`score_profiles` takes golden categories from a `golden_comments/` folder next to `results/` or in
the current folder, else from `benchmark_data.json`. Run it from the sandbox's `bench/` folder (as
above), not from `$OFFLINE`, or it reads Martian's goldens.

`code-review` stops on a PR that Claude has already commented on. Run it on PRs with no Sukkal
comment, or count that PR as not reviewed (B3 in our run).
