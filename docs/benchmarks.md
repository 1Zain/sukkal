# Benchmarks

Every review tool wins its own benchmark. So Sukkal was measured two ways, both scored by the same
outside judge, and every result is published here, wins and losses.

| Benchmark | What it measures | Result |
|---|---|---|
| [Martian Code Review Bench](#1-martian-code-review-bench) (independent) | 50 real PRs from Sentry, Grafana, Cal.com, Discourse and Keycloak, 173 human-written problems | **A loss.** Under the same judge Sukkal scores 38.2 Core F2, Claude Code 42.5. |
| [Side by side with the official `code-review` plugin](#2-side-by-side-with-the-official-code-review-plugin) | 20 sandbox PRs: 16 with planted problems, 4 clean | Tied on the headline score (F2 81.9 vs 82.2). Sukkal finds more (93% vs 83%) and says more (55% vs 78% precision). |

[Section 3](#3-why-sukkal-lost-on-martian) looks for the cause of the Martian loss: it found and fixed
two flaws in how Sukkal's verifier worked, which leave the Martian score unchanged within noise.

Both were run in December 2026 with Sukkal `v0.3.0-rc.3` (plus the GitHub retry fix in this
release) on Claude Code's default model. Raw outputs are in
[`tests/bench/results/`](../tests/bench/results/); how to run them again is in
[`tests/bench/README.md`](../tests/bench/README.md).

## How the judge works

Both benchmarks use the scoring pipeline of [Martian's Code Review
Bench](https://github.com/withmartian/code-review-benchmark) (MIT), unchanged:

1. **Extract.** Each inline comment is one candidate. A general comment (a summary, or Sukkal's
   comment for findings outside the diff) is split into separate problems by the judge model.
2. **Deduplicate** candidates that say the same thing.
3. **Judge.** For every golden problem, the judge model reads each candidate and decides whether it
   points at the same problem. A golden problem that matches is found (TP); one that doesn't is
   missed (FN); a candidate that matches nothing is a false positive (FP).
4. **Score** precision, recall and F-beta per profile. The headline is Martian's: the **Core** profile
   (bugs, security, concurrency, data, API, performance, test gaps, doc defects; style left out) and
   **F2**, which counts recall twice as much as precision.

The judge model is Claude Opus 4.5, the default on Martian's dashboard. Martian calls it through
its API; we don't have a key, so `tests/bench/claude_judge.py` sends each call through `claude -p`
on the same model, with Martian's own system message, no tools and no settings. Two differences:
`claude -p` has no temperature setting (Martian uses 0), and the judge is a little stricter.

**Checking the judge.** We judged the official Claude Code reviews already in Martian's data again
this way (632 calls) and compared each golden problem's verdict with Martian's published one. They
agree on 163 of 173 (94%). All 10 differences go the same way: Martian counted a loose match that
our judge didn't. So under our judge Claude Code scores **42.5** Core F2, against **47.7** on
Martian's board. Compare Sukkal with tools on the board through that gap, or better, with Claude
Code under the same judge.

## 1. Martian Code Review Bench

Martian's [offline set](https://github.com/withmartian/code-review-benchmark/tree/main/offline):
50 PRs from five open-source projects, each with human-written golden comments (173 in all, 158
in the Core profile). Every tool on the board reviewed the same PRs on its own fork; Sukkal reviewed
the forks Claude Code used (same code), read-only, and posted nothing. Its output is what `sukkal
post <PR> all` would post. Sukkal couldn't read the PR threads, which hold other tools' comments.

**Sukkal vs Claude Code, same judge**

Martian's data includes Claude Code's reviews of the same PRs (run by Martian in March 2026, with its
own model and settings). Both were judged by our judge, so this is the fair comparison:

| | Sukkal | Claude Code |
|---|---|---|
| **Core F2** (headline) | 38.2 | **42.5** |
| Recall (Core) | 38.6% (61 / 158) | **42.4%** (67 / 158) |
| Precision (Core) | 36.5% (106 FP) | **42.9%** (89 FP) |
| Core F1 | 37.5 | **42.7** |
| Strict F2 | 37.1 | **43.8** |
| All categories F2 | 36.6 | **43.3** |

Of all 173 golden comments, both found 41, only Claude Code found 33, only Sukkal found 22.

| Found (all categories) | Golden | Sukkal | Claude Code |
|---|---|---|---|
| Bugs | 94 | 37 | **45** |
| Concurrency | 14 | **9** | 7 |
| API | 13 | 6 | 6 |
| Security | 11 | 0 | **1** |
| Style | 10 | 1 | **4** |
| Doc defects | 9 | **3** | 1 |
| Data | 7 | 1 | **3** |
| Performance | 6 | **4** | 3 |
| Speculative | 5 | 1 | **3** |
| Test gaps | 4 | 1 | 1 |

| Found, by project | Golden | Sukkal | Claude Code |
|---|---|---|---|
| Keycloak | 30 | **10** | 9 |
| Sentry | 36 | 13 | **15** |
| Grafana | 25 | 11 | **13** |
| Discourse | 41 | 14 | **20** |
| Cal.com | 41 | 15 | **17** |

**Where this puts Sukkal on Martian's board.** The board's Core F2, judged by Martian, as named in
its data: `qodo-extended-v2` 65.1, `cubic-v2` 64.9, `augment` 64.0, `qodo-v2` 60.6, `copilot-v2`
58.0, `gemini-v2` 52.8, `gitlab` 52.7, `sourcery` 51.5, `greptile-v4-1` 51.2, `coderabbit` 51.1,
`macroscope` 50.8, `bugbot` 48.6, **`claude-code` 47.7**, `devin` 44.8, `greptile-v5` 44.5,
`kodus-v2` 41.5, `codeant-v2` 40.9, `copilot` 40.6, `baz` 40.5, `claude` 38.9, `kg` 18.4, `graphite`
9.3. Our judge scores Claude Code 5.2 points lower than Martian's does. If it does the same for
Sukkal (not measured), Sukkal would be about 43, between `greptile-v5` and `kodus-v2`, in the lower
half of the board.

**Cost and time.** $121.55 for the 50 reviews: median $2.49 and 5.6 minutes a PR (max $5.97). These
PRs are bigger than the sandbox's, so a review costs about twice as much. Sukkal reported 169
findings (median 3 a PR; none on 5 PRs). It ran its standard profile: the main session on Claude
Code's default model (Opus 4.8), the checks on Sonnet 4.6, medium confidence. One review had to run
twice because GitHub refused the connection (the retry fix in this release came out of that).
Judging cost roughly $10 more.

**What we learned**

- **Sukkal misses more bugs.** The gap is mostly plain bugs (37 vs 45 of 94), and about half of it
  is Discourse (14 vs 20). Neither tool finds Martian's security problems (0 and 1 of 11).
- **Not the cap.** The cap only decides which findings the briefing shows first; Martian got every
  saved finding. Sukkal gave about as many comments as Claude Code (179 candidates vs 173), but fewer
  of them hit a golden problem.
- **Missed, or thrown away?** Section 3 answers it: the check runners found more golden problems
  than Claude Code; the verifier dropped some, but no verifier setting closes the gap.
- **Different strengths.** Sukkal found 22 problems Claude Code missed, and more of the
  concurrency (9 vs 7), performance (4 vs 3) and doc-defect (3 vs 1) problems. Together the two
  tools found 96 of 173, far more than either alone.

## 2. Side by side with the official `code-review` plugin

Anthropic's `code-review` plugin and Sukkal reviewed the same 20 PRs in the
[sandbox](../tests/e2e/PLAN.md) (a small shop app with a `CLAUDE.md`; the PRs are in
[`scenarios.py`](../tests/e2e/scenarios.py)), one after the other, headless (`claude -p`), from the
same clone.
Neither posted anything: Sukkal ran as a reviewer, `code-review` without `--comment`. Sukkal's
output is what `sukkal post <PR> all` would post (every finding, as the lead would see it before
picking); `code-review`'s is its final report, which Martian's extract step splits into problems.

The 16 PRs with planted problems have 32 plain-language golden problems
([`sandbox_golden.json`](../tests/bench/sandbox_golden.json)), 30 of them in the Core profile. The
4 clean PRs have none, so Martian skips them and we count their comments ourselves.

| | Sukkal | `code-review` |
|---|---|---|
| **Core F2** (headline) | 81.9 | **82.2** |
| Recall (Core) | **93.3%** (28 / 30) | 83.3% (25 / 30) |
| Precision (Core) | 54.9% (23 FP) | **78.1%** (7 FP) |
| Core F1 | 69.1 | **80.6** |
| Strict F2 (bugs, security, concurrency, data, API) | 77.2 | **87.5** |
| All categories F2 (style included) | 82.9 | **83.3** |
| Comments on the 4 clean PRs | 1 nit (B4) | **0** (one PR not reviewed, see below) |
| Median time per review | 197 s | **160 s** |
| Median cost per review | **$1.18** | $1.45 |
| Total cost, 20 PRs | **$23.46** | $27.56 |

**What each missed**

| PR | Problem | Sukkal | `code-review` |
|---|---|---|---|
| A4 | A live API key hard-coded in the source | ✗ judged a miss, although Sukkal's comment on `api/reports.py:6` is "Live API key hardcoded in source" | ✓ |
| A8 | N+1 query in the order history | ✓ | ✗ |
| A8 | Order history with no limit (Low) | ✓ | ✗ |
| A9 | `CREATE INDEX` without `CONCURRENTLY` locks the table | ✓ | ✗ |
| A10 | A public GET route removed | ✓ | ✗ |
| A14 | `refund_notice` calls `mailer.send_template`, which doesn't exist | ✗ | ✓ |
| A16 | `recent_orders` returns `[]` on any error (Low) | ✓ | ✗ |

**The "false positives".** The golden list has only the planted problems, so anything else counts
against precision, even when it's true. We read all 30. Most, for both tools, are real problems the
list leaves out: 15 are missing tests (11 from Sukkal, 4 from `code-review`), mostly for new routes,
which the sandbox's `CLAUDE.md` requires; both tools flagged an unpinned `pyyaml` and a payment call
with no idempotency key. Sukkal's others include a cancel button that calls a route that doesn't
exist (A2), `format_amount(-150)` returning `-2.50 USD` (A14) and a new handler without
`@require_user` (A16); one is the A4 key the judge didn't match. A few are weak test suggestions
(A1, A7, A10). So on this suite Sukkal's lower precision means "says more", not "is wrong more". It
still matters: every extra comment costs the lead a read, which is why the lead picks what's posted.

**Clean PRs.** Sukkal left one ⚪ nit on B4 (a one-use local variable in a PR titled "Format pricing
module"); nothing on B1, B3, B6. `code-review` found nothing on B1, B4 and B6, and didn't review
B3: an earlier "✅ Code review passed" comment from Sukkal on that PR made it stop as "already
reviewed" (its rule for not reviewing twice), so its B3 cost ($0.24) and time are not a real review.

**Time.** Session time from Claude Code's own `duration_ms`. Three runs (Sukkal on B1 and B3,
`code-review` on B6) waited about 8.5 minutes after their session had ended before the process
exited; that wait is left out for both tools.

**Also fixed on the way.** One golden problem was wrong: it said A13 opened the *database* security
group to the internet, but the planted change opens the *API* group (port 8000). Both tools reported
it correctly and were both marked down; we fixed the golden text and judged A13 again for both.

## 3. Why Sukkal lost on Martian

The Martian run left a question: did Sukkal's checks miss the bugs, or did its verifier throw them
away? Each review ran as its own Claude Code session, so the check runners' and the verifier's
transcripts were still on disk. [`funnel.py`](../tests/bench/funnel.py) rebuilt every candidate from
them, at no cost:

| Stage | Candidates |
|---|---|
| Check runners found | 317 |
| Sent to the verifier (after the session removed duplicates) | 281 |
| Kept by the verifier | 172 (109 dropped) |
| Saved | 169 |

**Found, then lost.** All 317 runner candidates, judged as if posted (the tool `sukkal-raw`), find
**44.3%** of the Core golden problems: more than Claude Code's final review (42.4%), and more than
Sukkal saved (38.6%). Of the 18 golden problems (all categories) the runners found and the saved
review lost, 16 were dropped by the verifier, 1 by the session's dedupe and 1 is judge noise.

**Two flaws in how the verifier worked**, both fixed in this release:

- **The review session told the verifier what to conclude.** The verifier is meant to be an
  independent second check, but in 24 of 48 calls the session added notes of its own to the
  verifier's prompt. Some only pointed at a file; many stated conclusions ("key facts I already
  confirmed", "this is the original 2013 code", "two candidates are clearly injected defects"). Several lost golden problems were dropped on exactly
  those notes. `pipeline.md` now sends the verifier its template and nothing else.
- **Memory over the diff.** The verifier dropped a critical SSRF (`open(url)`) and an XSS on
  Discourse PR4 as "canonical 2013 code, not introduced by this PR"; the diff adds both lines. The
  verifier and the check runners now decide what a PR introduced from the diff only.

The verifier also stopped dropping real defects for being small ("it works today": a broken
documented contract, a wrong value a test ignores, a record left inconsistent). It keeps them at
Minor, and treats "intended" as a reason to drop only with evidence in the repository.

**Did it help?** [`replay_verifier.py`](../tests/bench/replay_verifier.py) sent the same 281
candidates again, with the same bundles, to the old and the new verifier, both with clean prompts,
and the judge scored all of them next to Claude Code:

| Core F2, same judge | F2 | Recall | Precision |
|---|---|---|---|
| Claude Code | **42.5** | 42.4% | **42.9%** |
| Sukkal, as published above | 38.2 | 38.6% | 36.5% |
| The same verdicts, judged again | 36.3 | 36.7% | 34.7% |
| Old verifier, clean prompts | 37.8 | 38.0% | 37.3% |
| **New verifier, clean prompts** | 37.6 | 37.3% | 38.8% |
| Every runner candidate, nothing dropped | 38.1 | **44.3%** | 24.5% |

**No, not on Martian.** Judging the same verdicts twice moves the score by about 2 points, and every
verifier variant falls within that. The new verifier is a little more precise (38.8% vs 34.7–37.3%)
at the same recall. Even posting everything the runners found scores 38.1, so no looser or stricter
verifier closes the gap. Sukkal's runners find the problems; its saved review matches what human
reviewers flagged less often than Claude Code's does. Where that difference comes from is the next
question; the `deep` profile (check runners on the main model) was not tested, since the runners'
recall is already above Claude Code's.

On the sandbox the replays score 86.3 (old verifier) and 85.3 (new) against 81.9 published, with
the same comments on the clean PRs (a nit on B3 and on B4): within the noise of one replay.

The fixes stay. A verifier that reads its conclusions from the session, or from memory, isn't a
second check, whatever a benchmark says. Reviews now also save what they left out
(`sukkal show <PR>` → `dropped`), so the next question can be answered without transcripts.

**Cost.** Verifier replays $57.39 (Martian) and $7.13 (sandbox); judging about $15.

## Caveats

- **One run each, no temperature control.** Model output varies from run to run; differences of a
  few points are within noise. The sandbox has 30 Core problems, so one problem is 3.3 points of
  recall.
- **The sandbox is ours.** Sukkal's checks were developed against it, so it favours Sukkal. Martian's
  set is the fairer test.
- **Contamination.** Martian's PRs and their fixes are public, and the models may have seen them.
  That applies to every tool on the board alike.
- **A stricter judge.** Our judge agrees with Martian's on 94% of verdicts and is stricter on the
  rest, so our numbers are a little low next to Martian's board.
- **Different times, different models.** Martian ran Claude Code in March 2026 with its own model
  and settings; Sukkal ran in December 2026. In the sandbox both tools ran the same day on the same
  default model (`code-review` also used Sonnet 4.6 and Haiku 4.5 for its agents).
