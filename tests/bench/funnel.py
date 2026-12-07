"""Where a review's candidates went, rebuilt from Claude Code's session transcripts.

For runs made before reviews saved their `dropped` list (Sukkal 0.3.0-rc.3 and earlier): each
`martian.py review` session ran in its own folder, so Claude Code kept its transcript, and the
check runners' and verifier's, under ~/.claude/projects/. This reads them back:

    check runners' candidates → verifier input → verifier verdicts → saved findings

    python3 tests/bench/funnel.py rebuild --out <martian.py --out folder>     # → <out>/funnel.json
    python3 tests/bench/funnel.py inject --data <benchmark_data.json> --out <same folder>

`inject` adds every runner candidate to Martian's data as the tool `sukkal-raw`, formatted the way
`sukkal post all` would post it. Judge it with Martian's pipeline next to `sukkal`: a golden problem
`sukkal-raw` finds and `sukkal` doesn't was found and then lost. Newer runs don't need this:
`martian.py export --raw` reads the saved `dropped` list instead.
"""

import argparse
import collections
import glob
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from martian import latest_run, targets  # noqa: E402
from sukkal_cli import config, post, state  # noqa: E402

PROJECTS = os.path.expanduser(os.environ.get("CLAUDE_PROJECTS", "~/.claude/projects"))
TOOL = "sukkal-raw"


def text_of(content):
    if isinstance(content, str):
        return content
    return "\n".join(x.get("text", "") for x in content if isinstance(x, dict) and x.get("type") == "text")


def last_json(text):
    """The agent's reply object: the last fenced JSON block that parses, else the first `{` at a line
    start that parses as a whole object with findings or verdicts."""
    for block in reversed(re.findall(r"```json\s*(.*?)```", text, re.S)):
        try:
            return json.loads(block)
        except json.JSONDecodeError:
            continue
    for m in re.finditer(r"(?m)^\{", text):
        try:
            obj, _ = json.JSONDecoder().raw_decode(text[m.start():])
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict) and ("findings" in obj or "verified" in obj):
            return obj
    return None


def candidates_in_prompt(prompt):
    at = prompt.find("candidates:")
    if at < 0:
        return None
    try:
        return json.JSONDecoder().raw_decode(prompt[at + len("candidates:"):].lstrip())[0]
    except json.JSONDecodeError:
        return None


def session_of(cwd):
    """The newest transcript for a session run in `cwd` that launched subagents."""
    folder = os.path.join(PROJECTS, re.sub(r"[^A-Za-z0-9]", "-", cwd))
    sessions = sorted(glob.glob(os.path.join(folder, "*.jsonl")), key=os.path.getmtime)
    with_agents = [s for s in sessions if glob.glob(s[:-6] + "/subagents/*.jsonl")]
    return (with_agents or sessions or [None])[-1]


def agents(session):
    for path in sorted(glob.glob(session[:-6] + "/subagents/*.jsonl")):
        meta = json.load(open(path[:-6] + ".meta.json"))
        lines = [json.loads(line) for line in open(path)]
        users = [x for x in lines if x.get("type") == "user"]
        replies = [x for x in lines if x.get("type") == "assistant"]
        yield (meta.get("agentType"), meta.get("description"),
               text_of(users[0]["message"]["content"]) if users else "",
               last_json(text_of(replies[-1]["message"]["content"])) if replies else None)


def cmd_rebuild(args):
    rows, totals = {}, collections.Counter()
    for home in sorted(glob.glob(os.path.join(args.out, "home", "*"))):
        slug = os.path.basename(home)
        run, _bundle = latest_run(home)
        session = session_of(os.path.join(os.path.realpath(args.out), "cwd", slug))
        row = {"saved": run["findings"] if run else None, "runners": [], "verifier": []}
        for kind, desc, prompt, reply in agents(session) if session else []:
            if kind == "sukkal:check-runner":
                row["runners"].append({"desc": desc, "findings": (reply or {}).get("findings")})
                totals["runner_replies_unreadable"] += reply is None
            elif kind == "sukkal:verifier":
                row["verifier"].append({"prompt": prompt, "candidates": candidates_in_prompt(prompt),
                                        "verified": (reply or {}).get("verified")})
        rows[slug] = row
        totals["prs"] += 1
        totals["runner_candidates"] += sum(len(r["findings"] or []) for r in row["runners"])
        totals["verifier_input"] += sum(len(v["candidates"] or []) for v in row["verifier"])
        for v in row["verifier"]:
            for item in v["verified"] or []:
                totals["verifier_" + item.get("verdict", "?")] += 1
        totals["saved"] += len(row["saved"] or [])
    json.dump(rows, open(os.path.join(args.out, "funnel.json"), "w"), indent=1)
    print(json.dumps(totals, indent=1))


def cmd_inject(args):
    funnel = json.load(open(os.path.join(args.out, "funnel.json")))
    data = json.load(open(args.data))
    added = 0
    for _i, url, fork, slug in targets(data):
        row, (_run, bundle) = funnel.get(slug), latest_run(os.path.join(args.out, "home", slug))
        if not row or not bundle:
            continue
        findings = []
        for runner in row["runners"]:
            for f in runner["findings"] or []:
                if f.get("path") and f.get("title"):
                    sev = str(f.get("severity", "minor")).lower()
                    item = dict(f, severity=sev if sev in config.SEVERITY_ORDER else "minor")
                    item["suggestion"] = state.suggestion_text(item)
                    findings.append(dict(item, fp=state.fingerprint(item)))
        payload, _ = post.build_payload(findings, open(os.path.join(bundle, "diff.patch")).read(), None)
        comments = [{"path": c["path"], "line": c["line"], "body": c["body"]} for c in payload["comments"]]
        if payload.get("body"):
            comments.append({"path": None, "line": None, "body": payload["body"]})
        entry = data[url]
        entry["reviews"] = [r for r in entry["reviews"] if r["tool"] != TOOL]
        entry["reviews"].append({"tool": TOOL, "repo_name": slug, "pr_url": fork, "review_comments": comments})
        added += 1
    json.dump(data, open(args.data, "w"), indent=2)
    print(f"added {TOOL} to {added} PRs in {args.data}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["rebuild", "inject"])
    parser.add_argument("--out", required=True, help="the martian.py --out folder")
    parser.add_argument("--data", help="Martian's offline/results/benchmark_data.json (inject)")
    args = parser.parse_args(argv)
    {"rebuild": cmd_rebuild, "inject": cmd_inject}[args.command](args)


if __name__ == "__main__":
    main()
