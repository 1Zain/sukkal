"""Replay only the verifier on a finished Martian run: same candidates, same bundle, another verifier.

Holds the check runners fixed, so a change to `agents/verifier.md` can be measured for a fraction of a
full run. Each PR's verifier calls are sent again, exactly as they were (from `funnel.py rebuild`), to
`sukkal:verifier` from the plugin folder given. `export` then keeps what a review would keep (verdict
`keep`, confidence medium or higher, the verifier's corrected finding) and adds it to Martian's data
as `sukkal-<label>`, for Martian's pipeline to judge.

    python3 tests/bench/funnel.py rebuild --out <dir>
    python3 tests/bench/replay_verifier.py run --out <dir> --plugin <plugin folder> --label new
    python3 tests/bench/replay_verifier.py export --out <dir> --label new --data <benchmark_data.json>

Run the old verifier the same way (`--plugin` pointing at a copy of the old plugin, `--label old`) so
both sides are replayed under the same conditions. `--clean` sends only the template's fields, as
pipeline.md now asks: in 0.3.0-rc.3 the review session added notes of its own to half the prompts.
"""

import argparse
import collections
import concurrent.futures
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from funnel import last_json  # noqa: E402
from martian import latest_run, targets  # noqa: E402
from sukkal_cli import config, post, state  # noqa: E402

ALLOWED = ["Read", "Grep", "Glob", "Bash(sukkal file *)", "Bash(sukkal diff *)", "Bash(git log *)",
           "Bash(git show *)", "Bash(git blame *)"]
RANK = {"high": 3, "medium": 2, "low": 1}


def clean_prompt(prompt):
    """The prompt as pipeline.md now builds it: the template's fields only, without notes the review
    session added of its own ("facts I already confirmed", views on which candidates are right)."""
    head, at = prompt[:prompt.find("candidates:")], prompt.find("candidates:")
    m = re.search(r"local_checkout:[^\n]*\n", head)
    head = head[:m.end()] if m else head
    rest = prompt[at + len("candidates:"):].lstrip()
    candidates, end = json.JSONDecoder().raw_decode(rest)
    previous = re.search(r"previous:\s*(none|\[.*\])", rest[end:], re.S)
    return (head + "candidates: " + json.dumps(candidates, ensure_ascii=False) + "\n"
            + (previous.group(0) if previous else "previous: none") + "\n")


def replay_one(args, slug, k, prompt):
    path = os.path.join(args.out, "replay", args.label, f"{slug}--{k}.json")
    if os.path.isfile(path):
        return slug, k, "done before", 0.0
    cmd = ["claude", "--plugin-dir", args.plugin, "--agent", "sukkal:verifier", "-p", prompt,
           "--output-format", "json", "--allowedTools"] + ALLOWED
    start = time.time()
    proc = subprocess.run(cmd, cwd=args.cwd or os.path.join(args.out, "cwd", slug), capture_output=True, text=True,
                          env=dict(os.environ, SUKKAL_HOME=os.path.join(args.out, "home", slug)), timeout=1800)
    try:
        result = json.loads(proc.stdout)
    except json.JSONDecodeError:
        result = {"raw": proc.stdout[-4000:]}
    result["_replay"] = {"exit_code": proc.returncode, "wall_seconds": round(time.time() - start, 1),
                         "stderr_tail": proc.stderr[-2000:], "reply": last_json(result.get("result") or "")}
    os.makedirs(os.path.dirname(path), exist_ok=True)
    json.dump(result, open(path, "w"), indent=1)
    return slug, k, f"exit={proc.returncode}", result.get("total_cost_usd") or 0.0


def cmd_run(args):
    funnel = json.load(open(os.path.join(args.out, "funnel.json")))
    jobs = [(slug, k, clean_prompt(v["prompt"]) if args.clean else v["prompt"]) for slug, row in funnel.items() for k, v in enumerate(row["verifier"])
            if v.get("prompt") and (not args.only or slug in args.only.split(","))]
    print(f"{len(jobs)} verifier calls, concurrency {args.concurrency}", flush=True)
    total = 0.0
    with concurrent.futures.ThreadPoolExecutor(args.concurrency) as pool:
        for slug, k, status, cost in pool.map(lambda j: replay_one(args, *j), jobs):
            total += cost
            print(f"{slug} #{k}: {status} ${cost:.2f}", flush=True)
    print(f"cost this run: ${total:.2f}")


def kept(args, slug, row, label):
    """What a review would keep from this PR's verifier calls, and verdict counts."""
    out, counts = [], collections.Counter()
    for k, v in enumerate(row["verifier"]):
        if label == "original":
            verified = v["verified"] or []
        else:
            path = os.path.join(args.out, "replay", label, f"{slug}--{k}.json")
            reply = json.load(open(path))["_replay"]["reply"] if os.path.isfile(path) else None
            verified = (reply or {}).get("verified") or []
            counts["unreadable"] += reply is None
        for item in verified:
            index = item.get("index")
            cand = v["candidates"][index] if isinstance(index, int) and index < len(v["candidates"]) else {}
            finding = dict(cand, **(item.get("finding") or {}))
            if item.get("verdict") != "keep":
                counts["drop"] += 1
            elif RANK.get(str(finding.get("confidence", "medium")).lower(), 2) < RANK["medium"]:
                counts["low"] += 1
            else:
                counts["keep"] += 1
                out.append(finding)
    return out, counts


def cmd_export(args):
    funnel = json.load(open(os.path.join(args.out, "funnel.json")))
    data = json.load(open(args.data))
    tool, totals = f"sukkal-{args.label}", collections.Counter()
    for _i, url, fork, slug in targets(data):
        row, (_run, bundle) = funnel.get(slug), latest_run(os.path.join(args.out, "home", slug))
        if not row or not bundle:
            continue
        findings, counts = kept(args, slug, row, args.label)
        totals.update(counts)
        clean = []
        for f in findings:
            if f.get("path") and f.get("title"):
                sev = str(f.get("severity", "minor")).lower()
                item = dict(f, severity=sev if sev in config.SEVERITY_ORDER else "minor")
                item["suggestion"] = state.suggestion_text(item)
                clean.append(dict(item, fp=state.fingerprint(item)))
        payload, _ = post.build_payload(clean, open(os.path.join(bundle, "diff.patch")).read(), None)
        comments = [{"path": c["path"], "line": c["line"], "body": c["body"]} for c in payload["comments"]]
        if payload.get("body"):
            comments.append({"path": None, "line": None, "body": payload["body"]})
        entry = data[url]
        entry["reviews"] = [r for r in entry["reviews"] if r["tool"] != tool]
        entry["reviews"].append({"tool": tool, "repo_name": slug, "pr_url": fork, "review_comments": comments})
    json.dump(data, open(args.data, "w"), indent=2)
    print(f"{tool}: {dict(totals)}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["run", "export"])
    parser.add_argument("--out", required=True, help="the martian.py --out folder (with funnel.json)")
    parser.add_argument("--label", required=True, help="names the replay; `original` exports the first run")
    parser.add_argument("--plugin", help="plugin folder whose verifier to run (run)")
    parser.add_argument("--data", help="Martian's benchmark_data.json (export)")
    parser.add_argument("--only", help="comma-separated PR slugs")
    parser.add_argument("--clean", action="store_true",
                        help="send the template's fields only, without the session's own notes (run)")
    parser.add_argument("--concurrency", type=int, default=4)
    parser.add_argument("--cwd", help="run every replay in this folder (the sandbox clone); default <out>/cwd/<PR>")
    args = parser.parse_args(argv)
    {"run": cmd_run, "export": cmd_export}[args.command](args)


if __name__ == "__main__":
    main()
