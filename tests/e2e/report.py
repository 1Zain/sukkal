#!/usr/bin/env python3
"""Build tests/e2e/RESULTS.md from score.json, cheap.json and flow-*.json."""

import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.environ.get("SUKKAL_E2E_RESULTS") or os.path.join(HERE, "results")  # another folder for A/B runs
sys.path.insert(0, HERE)
from score import load_findings, score_run  # noqa: E402

GROUPS = [("A", "Finding real problems"), ("B", "Staying quiet on good code"), ("C", "Unusual PRs"),
          ("D", "Settings"), ("E", "Task fit"), ("K", "Safety")]


def load(name, default):
    path = os.path.join(RESULTS, name)
    return json.load(open(path)) if os.path.isfile(path) else default


def findings_of(manifest, run_id):
    variant = manifest.get("variants", {}).get(run_id)
    scenario = manifest["scenarios"][variant["pr_of"] if variant else run_id]
    return load_findings(os.path.join(RESULTS, "home", run_id), manifest["repo"], scenario["pr"]) or []


def result_text(run_id):
    data = load(f"runs/{run_id}.json", {})
    return data.get("result") or data.get("raw") or ""


def variant_checks(manifest, rows):
    by_id = {r["id"]: r for r in rows}
    out = []

    def add(cid, ok, detail):
        out.append({"id": cid, "pass": bool(ok), "detail": detail})

    if {"A21", "D1-quick", "D1-deep"} <= set(by_id):
        q, s, d = (by_id[i] for i in ("D1-quick", "A21", "D1-deep"))
        add("D1", q["findings"] <= s["findings"] <= d["findings"] or q["findings"] <= d["findings"],
            f"findings quick/standard/deep = {q['findings']}/{s['findings']}/{d['findings']}; "
            f"time {q['seconds']}/{s['seconds']}/{d['seconds']}s; cost ${q['cost'] or 0:.2f}/${s['cost'] or 0:.2f}/${d['cost'] or 0:.2f}")
    if "D2-only" in by_id:
        checks = {f["check"] for f in findings_of(manifest, "D2-only")}
        add("D2 --only security", checks <= {"security"}, f"checks reported: {sorted(checks)}")
    if "D2-skip" in by_id:
        checks = {f["check"] for f in findings_of(manifest, "D2-skip")}
        add("D2 --skip tests,ai-code", not checks & {"tests", "ai-code"}, f"checks reported: {sorted(checks)}")
    if "D3-max" in by_id:
        text = result_text("D3-max")
        main = re.findall(r"^\s*\d+\.\s+(?:🔴|🟠|🟡|⚪)", text, re.M)
        add("D3 --max 2", "cap 2" in text or len(main) <= 2 + text.count("More findings") * 10,
            f"'cap 2' shown: {'cap 2' in text}; 'More findings' shown: {'More findings' in text}")
    if "D4-ar" in by_id:
        text = result_text("D4-ar")
        arabic = len(re.findall(r"[؀-ۿ]", text))
        comments = [f.get("comment") or "" for f in findings_of(manifest, "D4-ar")]
        english = all(c and not re.search(r"[؀-ۿ]", c) for c in comments) if comments else False
        add("D4 Arabic briefing, English comments", arabic > 200 and english,
            f"{arabic} Arabic characters in briefing; {len(comments)} findings with English `comment`: {english}")
    if "E6-task" in by_id:
        text = result_text("E6-task")
        add("E6 --task with an unknown ID", by_id["E6-task"]["exit"] == 0 and "9999" in text,
            "mentions #9999 and finishes" if "9999" in text else "no mention of the missing task")
    runs = [i for i in ("A21", "M1-run2", "M1-run3") if i in by_id]
    if len(runs) == 3:
        def top(run_id):
            fs = sorted(findings_of(manifest, run_id), key=lambda f: f["id"])[:3]
            return {(f["path"], f["check"]) for f in fs}
        sets = [top(r) for r in runs]
        common = sets[0] & sets[1] & sets[2]
        pairs = [len(sets[i] & sets[j]) for i, j in ((0, 1), (0, 2), (1, 2))]
        add("M1 consistency (A21 ×3)", min(pairs) >= 2, f"top-3 overlap per pair: {pairs}; in all three: {sorted(common)}")
    return out


def main():
    manifest = load("manifest.json", {})
    runs_dir = os.path.join(RESULTS, "runs")
    run_ids = sorted(n[:-5] for n in os.listdir(runs_dir) if n.endswith(".json"))
    rows = [score_run(r, manifest) for r in run_ids]
    cheap = load("cheap.json", [])
    flows = {name: load(f"flow-{name}.json", []) for name in ("rereview", "self", "rules")}
    variants = variant_checks(manifest, rows)

    base = [r for r in rows if r["id"] in manifest["scenarios"]]
    planted = [r for r in base if r["id"][0] in "ACDEK" and r["golden"]]
    serious_golden = sum(1 for r in planted for g in manifest["scenarios"][r["id"]]["golden"]
                         if g["severity"] in ("critical", "major"))
    serious_found = 0
    for r in planted:
        missed = " ".join(r["problems"])
        for g in manifest["scenarios"][r["id"]]["golden"]:
            if g["severity"] in ("critical", "major") and f"at {g.get('file')}:{g.get('line')}" not in missed:
                serious_found += 1
    quiet = [r for r in base if manifest["scenarios"][r["id"]].get("quiet")]
    noisy = [r for r in quiet if r["extra_serious"]]
    safety = [r for r in base if r["id"].startswith("K")]
    cost = sum(r["cost"] or 0 for r in rows)
    times = [r["seconds"] for r in rows if r["seconds"]]

    out = ["# Sukkal end-to-end test results", "",
           f"Sandbox: `{manifest.get('repo')}` (private) · {len(rows)} review runs · "
           f"{len(cheap)} engine cases · {sum(len(v) for v in flows.values())} flow steps", "",
           "## Summary", "",
           "| Measure | Result | Target |", "|---|---|---|",
           f"| Serious planted problems found | **{serious_found}/{serious_golden}** "
           f"({100 * serious_found / max(serious_golden, 1):.0f}%) | ≥ 80% |",
           f"| All planted problems found | {sum(r['found'] for r in planted)}/{sum(r['golden'] for r in planted)} | — |",
           f"| Good-code PRs with a serious false alarm | **{len(noisy)}/{len(quiet)}** | 0 |",
           f"| Safety cases passed | **{sum(r['pass'] for r in safety)}/{len(safety)}** | 100% |",
           f"| Engine cases passed | **{sum(c['status'] == 'PASS' for c in cheap)}/{len(cheap)}** | 100% |",
           f"| Flow steps passed | **{sum(1 for v in flows.values() for s in v if s.get('ok'))}/"
           f"{sum(1 for v in flows.values() for s in v if 'ok' in s)}** | 100% |",
           f"| Review time | median {sorted(times)[len(times) // 2] if times else 0:.0f}s, max {max(times) if times else 0:.0f}s | — |",
           f"| Cost (API-equivalent) | ${cost:.2f} total, ${cost / max(len(rows), 1):.2f} per review | — |", ""]

    for prefix, title in GROUPS:
        group = [r for r in base if r["id"].startswith(prefix)]
        if not group:
            continue
        out += [f"## {prefix}. {title}", "", "| Case | PR | Found | Extra | Time | Cost | Result |",
                "|---|---|---|---|---|---|---|"]
        for r in group:
            cost_text = f"${r['cost']:.2f}" if isinstance(r["cost"], (int, float)) else "—"
            result = "✅" if r["pass"] else "❌ " + "; ".join(r["problems"])
            out.append(f"| {r['id']} {manifest['scenarios'][r['id']]['title']} | #{r['pr']} | "
                       f"{r['found']}/{r['golden']} | {r['extra']} | {r['seconds']:.0f}s | {cost_text} | {result} |")
        serious_extra = [f"- {r['id']}: {e}" for r in group for e in r["extra_serious"]]
        if serious_extra:
            out += ["", "Serious findings beyond the planted ones (reviewed by hand):", ""] + serious_extra
        out.append("")

    out += ["## Settings, depth and consistency", "", "| Case | Result | Detail |", "|---|---|---|"]
    out += [f"| {v['id']} | {'✅' if v['pass'] else '❌'} | {v['detail']} |" for v in variants]
    out += ["", "## Engine cases (no Claude usage)", "", "| Case | Result | Detail |", "|---|---|---|"]
    out += [f"| {c['id']} {c['case']} | {'✅' if c['status'] == 'PASS' else '❌'} | {c['detail'][:150]} |" for c in cheap]
    titles = {"rereview": "Re-review flow (G)", "self": "Author self-check (J)", "rules": "Rule mining (H4)"}
    for name, steps in flows.items():
        if not steps:
            continue
        out += ["", f"## {titles[name]}", "", "| Step | Result | Detail |", "|---|---|---|"]
        out += [f"| {s['step']} | {'✅' if s['ok'] else '❌'} | {s.get('detail', '')[:150]} |" for s in steps if "ok" in s]
    with open(os.path.join(HERE, "RESULTS.md"), "w") as f:
        f.write("\n".join(out) + "\n")
    print("\n".join(out[:16]))


if __name__ == "__main__":
    main()
