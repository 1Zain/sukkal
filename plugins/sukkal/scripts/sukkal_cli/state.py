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


read_json, write_json = _read, _write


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
SECRET_NAME = r"(?:key|token|secret|passw(?:or)?d|pwd|credential|auth(?!or))"  # not author
# `password = "hunter2"`, `"api_key": 'abc…'` — a quoted value after a secret-looking name.
SECRET_ASSIGN = re.compile(
    r"""(""" + SECRET_NAME + r"""\w*["']?\s*[:=]\s*f?["'])([^"'\s]{6,})(["'])""", re.I)
# `API_KEY=abc123…`, `password: hunter2…` (.env, YAML, INI) — an unquoted value right after the name.
SECRET_BARE = re.compile(
    r"""(\b\w*""" + SECRET_NAME + r"""\w*\s*[:=]\s*)([^\s"'`#,;(){}\[\]<>]{8,})(?=$|[\s#,;])""", re.I | re.M)
# `postgres://user:password@host`
URL_PASSWORD = re.compile(r"(\b[a-z][a-z0-9+.-]*://[^/\s:@]+:)([^@\s/]{3,})(@)", re.I)
SECRET_TOKENS = re.compile(
    r"\b(?:sk_(?:live|test)_\w{8,}|(?:rk|pk)_live_\w{8,}|whsec_\w{16,}|gh[pousr]_\w{16,}|github_pat_\w{20,}|"
    r"glpat-[\w-]{20,}|(?:AKIA|ASIA)[0-9A-Z]{16}|xox[abpr]-[\w-]{10,}|AIza[\w-]{30,}|sk-ant-[\w-]{10,}|"
    r"sk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{20,}|hf_[A-Za-z0-9]{30,}|npm_[A-Za-z0-9]{30,}|"
    r"SG\.[\w-]{16,}\.[\w-]{16,}|eyJ[\w-]{10,}\.[\w-]{10,}\.[\w-]{10,})")
# Long base64 runs with upper case, lower case and digits, like the body of a private key.
BASE64_BLOB = re.compile(r"(?<![\w+/])(?=[A-Za-z0-9+/]*[A-Z])(?=[A-Za-z0-9+/]*[a-z])(?=[A-Za-z0-9+/]*\d)"
                         r"[A-Za-z0-9+/]{40,}={0,2}")
DOTTED_NAME = re.compile(r"^[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+$")


def looks_random(value):
    """A bare value that looks like a real secret, not code: letters and digits, not `settings.API_KEY`."""
    return (any(c.isdigit() for c in value) and any(c.isalpha() for c in value)
            and not DOTTED_NAME.match(value) and not value.startswith("$"))


def redact(text):
    """Mask secret values so findings say where a secret is, never what it is."""
    if not isinstance(text, str):
        return text
    text = SECRET_ASSIGN.sub(lambda m: m.group(1) + "•••" + m.group(3), text)
    text = SECRET_BARE.sub(lambda m: m.group(1) + "•••" if looks_random(m.group(2)) else m.group(0), text)
    text = URL_PASSWORD.sub(lambda m: m.group(1) + "•••" + m.group(3), text)
    text = SECRET_TOKENS.sub(lambda m: m.group(0)[:4] + "•••", text)
    return BASE64_BLOB.sub("•••", text)


def suggestion_text(finding):
    """A suggestion is the replacement text for `line`..`end_line`, or None. A model sometimes writes it
    as {"line", "end_line", "code"}: take the code only when those lines are the finding's own, since a
    suggestion on other lines would replace the wrong code."""
    value = finding.get("suggestion")
    if value is None or isinstance(value, str):
        return value or None
    if isinstance(value, dict) and isinstance(value.get("code"), str):
        line, end = finding.get("line"), finding.get("end_line") or finding.get("line")
        if value.get("line", line) == line and (value.get("end_line") or value.get("line", line)) == end:
            return redact(value["code"])
    return None


def normalize_findings(findings):
    out = []
    for index, raw in enumerate(findings, 1):
        missing = [k for k in REQUIRED if not raw.get(k)]
        if missing:
            raise ValueError(f"finding {index} is missing {', '.join(missing)}")
        severity = str(raw["severity"]).lower()
        if severity not in config.SEVERITY_ORDER:
            raise ValueError(f"finding {index}: severity must be one of {', '.join(config.SEVERITY_ORDER)}")
        item = {k: redact(v) for k, v in raw.items()}
        item["severity"] = severity
        item["suggestion"] = suggestion_text(item)
        item["id"] = index
        item["fp"] = item.get("fp") or fingerprint(item)
        out.append(item)
    return out


DROP_FIELDS = ("check", "severity", "title", "path", "line", "evidence", "stage", "reason")
DROP_STAGES = ("duplicate", "verifier", "confidence", "cap")
MAX_DROPPED = 100


def normalize_dropped(items):
    """Candidates the review left out, and why (`stage`: removed as a duplicate, dropped by the verifier,
    under min_confidence, or past a REVIEW.md cap). Kept so the lead and benchmarks can see what was
    removed; never posted, never counted in feedback or insights."""
    out = []
    for raw in (items or [])[:MAX_DROPPED]:
        if not isinstance(raw, dict) or not raw.get("title"):
            continue
        item = {k: redact(raw[k]) for k in DROP_FIELDS if raw.get(k) not in (None, "")}
        if item.get("stage") not in DROP_STAGES:
            item["stage"] = "verifier"
        out.append(item)
    return out


def load_pr(repo, pr):
    return _read(pr_file(repo, pr), {"repo": repo, "pr": pr, "runs": []})


def latest_bundle_patch(repo, pr):
    """The diff from the newest review bundle for this PR, or None."""
    parent = paths.runs_dir(repo, pr)
    if not os.path.isdir(parent):
        return None
    for name in sorted(os.listdir(parent), reverse=True):
        path = os.path.join(parent, name, "diff.patch")
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as f:
                return f.read()
    return None


def fix_lines(repo, pr, findings):
    """Correct line numbers from the code each finding quotes. Returns (findings, how many moved)."""
    from . import diff  # local import: diff has no dependency on state

    patch = latest_bundle_patch(repo, pr)
    if not patch:
        return findings, 0
    parsed = diff.parse(patch)
    out, moved = [], 0
    for finding in findings:
        fixed, changed = diff.relocate(finding, parsed)
        out.append(fixed)
        moved += changed
    return out, moved


def resolved_threads(repo, pr):
    """Fingerprints whose review thread was resolved, from the newest bundle's previous.json."""
    parent = paths.runs_dir(repo, pr)
    if not os.path.isdir(parent):
        return set()
    for name in sorted(os.listdir(parent), reverse=True):
        path = os.path.join(parent, name, "previous.json")
        if os.path.isfile(path):
            previous = _read(path, {})
            return {f["fp"] for f in previous.get("findings", []) if f.get("thread_resolved")}
    return set()


def settle_carried(carried, resolved):
    """A finding still in the code but whose thread was resolved was dismissed, not left open."""
    out = []
    for item in carried or []:
        item = dict(item)
        if item.get("status") == "open" and item.get("fp") in resolved:
            item["status"] = "dismissed"
        out.append(item)
    return out


def save_run(repo, pr, run):
    """Store one review run. `run` has head_sha, profile, findings and optional notes."""
    data = load_pr(repo, pr)
    run = dict(run, carried=settle_carried(run.get("carried"), resolved_threads(repo, pr)))
    findings, moved = fix_lines(repo, pr, run.get("findings") or [])
    entry = {
        "at": now(),
        "head_sha": run.get("head_sha"),
        "profile": run.get("profile"),
        "mode": run.get("mode", "full"),
        "lines_corrected": moved,
        "checks": run.get("checks") or [],
        "language": run.get("language"),
        "role": run.get("role"),
        "findings": normalize_findings(findings),
        "dropped": normalize_dropped(run.get("dropped")),
        "carried": run.get("carried") or [],
        "posted": [],
    }
    learned = carried_signals(data["runs"], entry["carried"])
    data["runs"].append(entry)
    data["runs"] = data["runs"][-20:]
    _write(pr_file(repo, pr), data)
    for finding, signal, reason in learned:
        record(repo, pr, [finding], signal, note=reason)
    return entry


def carried_signals(runs, carried):
    """On a re-review, posted findings that got fixed count as useful; resolved-but-unfixed, or answered
    with a reason not to fix, as dismissed (with that reason)."""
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
            reason = redact(str(item["reason"]).strip()[:300]) if status == "dismissed" and item.get("reason") else None
            out.append((posted[item["fp"]], status, reason))
    return out


def latest_run(repo, pr):
    runs = load_pr(repo, pr)["runs"]
    return runs[-1] if runs else None


OPEN = ("open", "unclear")


def finding_status(runs):
    """The latest known state of every finding reported on a PR: {fp: {finding, status, posted}}.

    A finding is `open` when a review reports it; a later re-review's `carried` entry updates it
    (fixed / open / dismissed / unclear). A full review starts over: what it doesn't report is gone.
    """
    known = {}
    for run in runs:
        if run.get("mode") != "incremental":
            known = {}
        for item in run.get("carried") or []:
            if item.get("fp") in known:
                known[item["fp"]]["status"] = item.get("status") or "open"
        posted = set(run.get("posted") or [])
        for finding in run.get("findings", []):
            was_posted = known.get(finding["fp"], {}).get("posted", False)
            known[finding["fp"]] = {"finding": finding, "status": "open",
                                    "posted": was_posted or finding["id"] in posted}
    return known


def open_findings(runs):
    """Findings still in the code as far as Sukkal knows, including ones from earlier reviews."""
    return [entry for entry in finding_status(runs).values() if entry["status"] in OPEN]


def update_finding(repo, pr, finding_id, changes):
    """Change fields of a finding in the latest run, e.g. a suggestion the lead asked for."""
    data = load_pr(repo, pr)
    if not data["runs"]:
        return None
    for finding in data["runs"][-1]["findings"]:
        if finding["id"] == finding_id:
            finding.update(changes)
            _write(pr_file(repo, pr), data)
            return finding
    return None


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
        event = {"at": now(), "pr": pr, "fp": finding["fp"], "check": finding["check"],
                 "severity": finding.get("severity"), "signal": signal, "note": note}
        if finding.get("rule"):
            event["rule"] = finding["rule"]
        if note and signal in NOT_USEFUL:
            event["title"], event["path"] = finding.get("title"), finding.get("path")
        data["events"].append(event)
    _write(feedback_file(repo), data)


PROPOSE_AFTER = 3  # reasons for not reporting something before Sukkal proposes a REVIEW.md rule


def dismissal_reasons(repo):
    """Why findings were rejected, per check: the lead's reasons (`feedback 2:down "why"`) and authors'
    "won't fix because…" replies. Only reasons since the last rule proposal for that check count, so the
    lead is asked again only after new ones. `propose` is true from PROPOSE_AFTER reasons."""
    data = _read(feedback_file(repo), {"events": []})
    last = {}
    for proposal in data.get("proposals", []):
        last[proposal["check"]] = max(last.get(proposal["check"], ""), proposal["at"])
    out = {}
    for event in data["events"]:
        if event.get("signal") not in NOT_USEFUL or not event.get("note"):
            continue
        if event["at"] <= last.get(event["check"], ""):
            continue
        row = out.setdefault(event["check"], {"reasons": []})
        row["reasons"].append({k: event.get(k) for k in ("note", "title", "path", "pr", "at")})
    for row in out.values():
        row["count"] = len(row["reasons"])
        row["propose"] = row["count"] >= PROPOSE_AFTER
    return out


def record_proposal(repo, check, answer, line=None):
    """Remember that a REVIEW.md rule was proposed for a check, and the lead's answer."""
    data = _read(feedback_file(repo), {"events": []})
    data.setdefault("proposals", []).append({"at": now(), "check": check, "answer": answer, "line": line})
    _write(feedback_file(repo), data)


def rule_stats(repo):
    """Per written team rule (a finding's `rule`, e.g. `CLAUDE.md:14`): accepted vs rejected findings."""
    verdicts = {}
    for event in _read(feedback_file(repo), {"events": []})["events"]:
        if not event.get("rule") or event["signal"] not in USEFUL | NOT_USEFUL:
            continue
        key = (event["rule"], event["pr"], event["fp"])
        # One verdict per finding: rejected wins over posted, the latest of fixed / dismissed wins.
        if event["signal"] in NOT_USEFUL or verdicts.get(key) != "rejected" or event["signal"] == "fixed":
            verdicts[key] = "rejected" if event["signal"] in NOT_USEFUL else "accepted"
    out = {}
    for (rule, _pr, _fp), verdict in verdicts.items():
        row = out.setdefault(rule, {"accepted": 0, "rejected": 0})
        row[verdict] += 1
    return out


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


def first_time(repo, name):
    """True the first time `name` is asked about for this repo, then False forever (one-time hints)."""
    path = os.path.join(paths.repo_state_dir(repo), "tips.json")
    seen = _read(path, {})
    if name in seen:
        return False
    seen[name] = now()
    _write(path, seen)
    return True


def all_prs(repo):
    directory = paths.repo_state_dir(repo)
    if not os.path.isdir(directory):
        return []
    out = []
    for name in sorted(os.listdir(directory)):
        if name.startswith("pr-") and name.endswith(".json"):
            out.append(_read(os.path.join(directory, name), None))
    return [d for d in out if d]
