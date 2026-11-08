"""Review state per pull request, and feedback per repository, stored under SUKKAL_HOME/state.

Nothing here records who wrote a PR: insights stay at team level by design.
"""

import hashlib
import json
import os
import re
import tempfile
from datetime import datetime, timezone

from . import config, paths

SIGNALS = {"up", "down", "posted", "skipped", "fixed", "dismissed"}
USEFUL = {"up", "posted", "fixed"}
NOT_USEFUL = {"down", "dismissed"}


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _read(path, default):
    if not os.path.isfile(path):
        return default
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


def pr_file(repo, pr):
    return os.path.join(paths.repo_state_dir(repo), f"pr-{pr}.json")


def feedback_file(repo):
    return os.path.join(paths.repo_state_dir(repo), "feedback.json")


def fingerprint(finding):
    """A stable id for 'the same finding' across runs: check + file + normalized title."""
    title = re.sub(r"[^a-z0-9]+", " ", str(finding.get("title", "")).lower()).strip()
    key = f"{finding.get('check', '')}|{finding.get('path', '')}|{title}"
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:12]


REQUIRED = ("check", "severity", "title", "path")


def normalize_findings(findings):
    out = []
    for index, raw in enumerate(findings, 1):
        missing = [k for k in REQUIRED if not raw.get(k)]
        if missing:
            raise ValueError(f"finding {index} is missing {', '.join(missing)}")
        severity = str(raw["severity"]).lower()
        if severity not in config.SEVERITY_ORDER:
            raise ValueError(f"finding {index}: severity must be one of {', '.join(config.SEVERITY_ORDER)}")
        item = dict(raw)
        item["severity"] = severity
        item["id"] = index
        item["fp"] = item.get("fp") or fingerprint(item)
        out.append(item)
    return out


def load_pr(repo, pr):
    return _read(pr_file(repo, pr), {"repo": repo, "pr": pr, "runs": []})


def save_run(repo, pr, run):
    """Store one review run. `run` has head_sha, profile, findings and optional notes."""
    data = load_pr(repo, pr)
    entry = {
        "at": now(),
        "head_sha": run.get("head_sha"),
        "profile": run.get("profile"),
        "mode": run.get("mode", "full"),
        "findings": normalize_findings(run.get("findings") or []),
        "carried": run.get("carried") or [],
        "posted": [],
    }
    learned = carried_signals(data["runs"], entry["carried"])
    data["runs"].append(entry)
    data["runs"] = data["runs"][-20:]
    _write(pr_file(repo, pr), data)
    for finding, signal in learned:
        record(repo, pr, [finding], signal)
    return entry


def carried_signals(runs, carried):
    """On a re-review, posted findings that got fixed count as useful; resolved-but-unfixed as dismissed."""
    posted = {}
    for run in runs:
        ids = set(run.get("posted") or [])
        for finding in run.get("findings", []):
            if finding["id"] in ids:
                posted[finding["fp"]] = finding
    out = []
    for item in carried or []:
        status = item.get("status")
        if item.get("fp") in posted and status in ("fixed", "dismissed"):
            out.append((posted[item["fp"]], status))
    return out


def latest_run(repo, pr):
    runs = load_pr(repo, pr)["runs"]
    return runs[-1] if runs else None


def mark_posted(repo, pr, ids, review):
    data = load_pr(repo, pr)
    if not data["runs"]:
        return
    run = data["runs"][-1]
    run["posted"] = sorted(set(run.get("posted", [])) | set(ids))
    run["review"] = review
    _write(pr_file(repo, pr), data)


def dismissed_fingerprints(repo, pr):
    events = _read(feedback_file(repo), {"events": []})["events"]
    return sorted({e["fp"] for e in events if e.get("pr") == pr and e.get("signal") in NOT_USEFUL})


def record(repo, pr, findings, signal, note=None):
    if signal not in SIGNALS:
        raise ValueError(f"signal must be one of {', '.join(sorted(SIGNALS))}")
    data = _read(feedback_file(repo), {"events": []})
    for finding in findings:
        data["events"].append({"at": now(), "pr": pr, "fp": finding["fp"], "check": finding["check"],
                               "severity": finding.get("severity"), "signal": signal, "note": note})
    _write(feedback_file(repo), data)


def feedback_stats(repo, cfg):
    """Per-check counts and useful rate; which checks are muted under the learning settings."""
    learning = cfg.get("learning") or {}
    min_ratings = int(learning.get("min_ratings", 8))
    min_rate = float(learning.get("min_useful_rate", 0.3))
    auto_mute = config.enabled(learning.get("auto_mute", True))
    events = _read(feedback_file(repo), {"events": []})["events"]
    per = {}
    for event in events:
        row = per.setdefault(event["check"], {s: 0 for s in SIGNALS})
        row[event["signal"]] = row.get(event["signal"], 0) + 1
    result = {}
    for check, row in per.items():
        useful = sum(row[s] for s in USEFUL)
        rated = useful + sum(row[s] for s in NOT_USEFUL)
        rate = useful / rated if rated else None
        muted = auto_mute and rated >= min_ratings and rate is not None and rate < min_rate
        result[check] = dict(row, rated=rated, useful_rate=rate, muted=muted)
    return result


def muted_checks(repo, cfg):
    return sorted(name for name, row in feedback_stats(repo, cfg).items() if row["muted"])


def reset_check(repo, check):
    data = _read(feedback_file(repo), {"events": []})
    before = len(data["events"])
    data["events"] = [e for e in data["events"] if e["check"] != check]
    _write(feedback_file(repo), data)
    return before - len(data["events"])


def all_prs(repo):
    directory = paths.repo_state_dir(repo)
    if not os.path.isdir(directory):
        return []
    out = []
    for name in sorted(os.listdir(directory)):
        if name.startswith("pr-") and name.endswith(".json"):
            out.append(_read(os.path.join(directory, name), None))
    return [d for d in out if d]
