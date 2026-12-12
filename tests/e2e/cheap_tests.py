#!/usr/bin/env python3
"""Engine-only e2e cases (no Claude usage): context edge cases, settings, posting mechanics,
feedback/muting, queue/digest, self-check basics and CLI errors.

Usage: cheap_tests.py [--only C1,F1]   → prints PASS/FAIL per case, writes results/cheap.json
Posting cases create PENDING reviews in the sandbox and delete them afterwards.
"""

import argparse
import http.server
import json
import os
import shutil
import subprocess
import tempfile
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
RESULTS = os.path.join(HERE, "results")
SUKKAL = os.path.join(ROOT, "plugins", "sukkal", "bin", "sukkal")
MANIFEST = json.load(open(os.path.join(RESULTS, "manifest.json")))
REPO, SANDBOX = MANIFEST["repo"], MANIFEST["path"]
results = []


def pr(sid):
    return MANIFEST["scenarios"][sid]["pr"]


def home(name):
    path = os.path.join(RESULTS, "home", f"cheap-{name}")
    shutil.rmtree(path, ignore_errors=True)
    os.makedirs(path)
    return path


def run(args, home_dir=None, cwd=None, input_text=None):
    env = dict(os.environ, SUKKAL_HOME=home_dir or home("default"))
    p = subprocess.run([SUKKAL] + args, cwd=cwd or SANDBOX, env=env, capture_output=True, text=True, input=input_text)
    return p.returncode, p.stdout, p.stderr


def js(out):
    return json.loads(out)


def gh(args, input_text=None):
    p = subprocess.run(["gh"] + args, capture_output=True, text=True, input=input_text)
    if p.returncode != 0:
        raise RuntimeError(p.stderr)
    return p.stdout


def case(cid, description):
    def wrap(fn):
        fn.cid, fn.description = cid, description
        CASES.append(fn)
        return fn
    return wrap


CASES = []


# ------------------------------------------------------------------ C: context edge cases

@case("C1", "PR given as number, #n, owner/repo#n, URL and URL/files")
def c1():
    n = pr("A3")
    forms = [str(n), f"#{n}", f"{REPO}#{n}", f"https://github.com/{REPO}/pull/{n}",
             f"https://github.com/{REPO}/pull/{n}/files"]
    seen = set()
    for form in forms:
        code, out, err = run(["context", form])
        assert code == 0, f"{form}: {err}"
        seen.add((js(out)["repo"], js(out)["pr"]))
    assert seen == {(REPO, n)}, seen


@case("C2", "Merged and draft PRs give clear warnings")
def c2():
    code, out, err = run(["context", "1Zain/sukkal#1"])
    assert code == 0, err
    assert any("merged" in w for w in js(out)["warnings"]), js(out)["warnings"]
    n = pr("C8")
    gh(["pr", "ready", str(n), "-R", REPO, "--undo"])
    try:
        code, out, err = run(["context", str(n)])
        assert code == 0, err
    finally:
        gh(["pr", "ready", str(n), "-R", REPO])


@case("C5", "Huge PR (>20,000 lines) falls back to per-file patches")
def c5():
    code, out, err = run(["context", str(pr("C5"))])
    assert code == 0, err
    assert any("very large" in w for w in js(out)["warnings"]), js(out)["warnings"]


@case("C6", "Binary file doesn't break the context")
def c6():
    code, out, err = run(["context", str(pr("C6"))])
    assert code == 0, err


@case("C8", "File names with spaces and non-ASCII characters stay intact")
def c8():
    code, out, err = run(["context", str(pr("C8"))])
    assert code == 0, err
    ctx = json.load(open(os.path.join(js(out)["bundle"], "context.json")))
    paths = [f["path"] for f in ctx["files"]]
    assert "docs/guía de estilo.md" in paths, paths


@case("C9", "Only skipped files (lockfile) → no checks to run")
def c9():
    code, out, err = run(["context", str(pr("B5"))])
    assert code == 0, err
    assert js(out)["checks_to_run"] == [], js(out)["checks_to_run"]


@case("C11", "Invalid config on the base branch → clear error")
def c11():
    code, out, err = run(["context", str(pr("C11"))])
    assert code == 1 and "tabs" in err, (code, err)


@case("B3m", "Moved code is detected")
def b3m():
    code, out, err = run(["context", str(pr("B3"))])
    assert code == 0, err
    assert js(out)["moved_code"], "no moved code detected"


@case("C4r", "Large PR is marked large")
def c4r():
    code, out, err = run(["context", str(pr("C4"))])
    assert code == 0, err
    assert js(out)["risk"]["large"], js(out)["risk"]


# ------------------------------------------------------------------ D: settings

@case("D5", "Personal skip_paths drop matching files")
def d5():
    h = home("d5")
    with open(os.path.join(h, "config.yaml"), "w") as f:
        f.write('skip_paths:\n  - "web/**"\n')
    code, out, err = run(["context", str(pr("A2"))], h)
    assert code == 0, err
    ctx = json.load(open(os.path.join(js(out)["bundle"], "context.json")))
    assert not [p for p in (f["path"] for f in ctx["files"]) if p.startswith("web/")], ctx["files"]


@case("D9", "Personal layer overrides repo; flags override personal")
def d9():
    h = home("d9")
    with open(os.path.join(h, "config.yaml"), "w") as f:
        f.write("max_comments: 7\nlanguage:\n  report: fr\n")
    code, out, _ = run(["context", str(pr("A3"))], h)
    assert js(out)["max_comments"] == 7 and js(out)["language"]["report"] == "fr", js(out)
    code, out, _ = run(["context", str(pr("A3")), "--max", "2", "--lang", "ar"], h)
    assert js(out)["max_comments"] == 2 and js(out)["language"]["report"] == "ar", js(out)


@case("D2u", "Unknown check name is reported, not ignored")
def d2u():
    code, out, err = run(["context", str(pr("A21")), "--only", "nosuchcheck"])
    assert code == 0, err
    assert {"name": "nosuchcheck", "reason": "no such check"} in js(out)["checks_skipped"], js(out)["checks_skipped"]


@case("D6c", "A PR that turns security off doesn't change its own review")
def d6c():
    code, out, err = run(["context", str(pr("D6"))])
    assert code == 0, err
    assert "security" in js(out)["checks_to_run"], js(out)["checks_to_run"]


@case("C10c", "Base without CLAUDE.md or .sukkal uses built-in defaults")
def c10c():
    code, out, err = run(["context", str(pr("C10"))])
    assert code == 0, err
    ctx = json.load(open(os.path.join(js(out)["bundle"], "context.json")))
    assert ctx["files_in_bundle"]["docs"] == [], ctx["files_in_bundle"]["docs"]
    assert js(out)["task"] is None and not any("github task" in w for w in js(out)["warnings"])


@case("E5", "No linked task with if_no_task: warn → warning")
def e5():
    code, out, err = run(["context", str(pr("E5"))])
    assert code == 0, err
    assert any("no linked github task" in w for w in js(out)["warnings"]), js(out)["warnings"]


@case("E1c", "Task ID detected from the PR body")
def e1c():
    code, out, err = run(["context", str(pr("E1"))])
    assert code == 0, err
    assert js(out)["task"] == {"tool": "github", "id": f"#{MANIFEST['issues']['E1']}"}, js(out)["task"]


# ------------------------------------------------------------------ F: posting mechanics

def crafted(head_sha):
    # Sandbox PRs are opened under the tester's own account, so the run is saved as a reviewer's.
    return {"head_sha": head_sha, "profile": "standard", "mode": "full", "role": "reviewer", "findings": [
        {"check": "security", "severity": "critical", "title": "Crafted inline finding", "path": "api/refunds.py",
         "line": 24, "evidence": "e2e", "fix": "e2e", "confidence": "high"},
        {"check": "bugs", "severity": "major", "title": "Crafted multi-line suggestion", "path": "api/refunds.py",
         "line": 26, "end_line": 27, "suggestion": "    a = 1\n    b = 2", "confidence": "high"},
        {"check": "bugs", "severity": "minor", "title": "Crafted cross-hunk range", "path": "api/refunds.py",
         "line": 1, "end_line": 26, "suggestion": "nope", "confidence": "medium"},
        {"check": "tests", "severity": "minor", "title": "Crafted outside the diff", "path": "api/orders.py",
         "line": 5, "confidence": "medium"},
    ]}


def position_to_line(patch, path, position):
    """GitHub's diff position (1 = line after the file's first @@) → new-file line number."""
    import re
    import sys
    sys.path.insert(0, os.path.join(ROOT, "plugins", "sukkal", "scripts"))
    from sukkal_cli import diff
    pos, new_no, started = 0, None, False
    for line in diff.split_files(patch)[path].splitlines():
        hunk = re.match(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@", line)
        if hunk:
            if started:
                pos += 1  # later hunk headers count as a position
            started, new_no = True, int(hunk.group(1))
            continue
        if not started or line.startswith("\\"):
            continue
        pos += 1
        current = None if line.startswith("-") else new_no
        if not line.startswith("-"):
            new_no += 1
        if pos == position:
            return current
    return None


def my_pending(n):
    me = gh(["api", "user", "--jq", ".login"]).strip()
    reviews = json.loads(gh(["api", f"repos/{REPO}/pulls/{n}/reviews"]))
    return [r for r in reviews if r["state"] == "PENDING" and r["user"]["login"] == me]


def delete_pending(n):
    for r in my_pending(n):
        gh(["api", "-X", "DELETE", f"repos/{REPO}/pulls/{n}/reviews/{r['id']}"])


@case("F1-F6", "Pending review: lines, suggestions, body, replace, refusals")
def f_posting():
    n, h = pr("A21"), home("f")
    head = MANIFEST["scenarios"]["A21"]["head_sha"]
    delete_pending(n)
    code, out, err = run(["save", str(n), "--repo", REPO], h, input_text=json.dumps(crafted(head)))
    assert code == 0, err
    try:
        code, out, err = run(["post", str(n), "none", "--repo", REPO], h)
        assert code == 1 and "nothing selected" in err, err
        code, out, err = run(["post", str(n), "9", "--repo", REPO], h)
        assert code == 1 and "no finding numbered 9" in err, err
        code, out, err = run(["post", str(n), "1-4", "--repo", REPO], h)
        assert code == 0, err
        result = js(out)
        assert result["state"] == "PENDING" and result["inline"] == 3 and result["in_body"] == [4], result
        review = my_pending(n)[0]
        comments = json.loads(gh(["api", f"repos/{REPO}/pulls/{n}/reviews/{review['id']}/comments"]))
        by_title = {c["body"].split("— ", 1)[1].split("\n")[0]: c for c in comments}
        # Pending comments only expose a diff `position`; map it back to the new-file line.
        patch = gh(["pr", "diff", str(n), "-R", REPO])
        assert position_to_line(patch, "api/refunds.py", by_title["Crafted inline finding"]["position"]) == 24
        multi = by_title["Crafted multi-line suggestion"]
        assert position_to_line(patch, "api/refunds.py", multi["position"]) == 27, multi
        assert "```suggestion\n    a = 1\n    b = 2\n```" in multi["body"], multi["body"]
        assert "```suggestion" not in by_title["Crafted cross-hunk range"]["body"]
        assert "Crafted outside the diff" in review["body"]
        code, out, err = run(["post", str(n), "1", "--repo", REPO], h)
        assert code == 1 and "pending review" in err, err
        code, out, err = run(["post", str(n), "1", "--repo", REPO, "--replace-pending"], h)
        assert code == 0 and len(my_pending(n)) == 1, err
    finally:
        delete_pending(n)


@case("F5", "Posting is refused after new commits")
def f5():
    n, h = pr("C8"), home("f5")
    code, out, err = run(["save", str(n), "--repo", REPO], h, input_text=json.dumps({
        "head_sha": "0000000", "role": "reviewer", "findings": [{"check": "bugs", "severity": "minor", "title": "x",
                                              "path": "docs/guía de estilo.md", "line": 1}]}))
    assert code == 0, err
    code, out, err = run(["post", str(n), "1", "--repo", REPO], h)
    assert code == 1 and "new commits" in err, err


@case("F7", "Summary comment is created once, then updated in place")
def f7():
    n, h = pr("B2"), home("f7")
    path = os.path.join(h, "summary.md")
    with open(path, "w") as f:
        f.write("Sukkal e2e summary v1")
    code, out, err = run(["post", str(n), "--summary", path, "--repo", REPO], h)
    assert code == 0 and js(out)["updated"] is False, err
    with open(path, "w") as f:
        f.write("Sukkal e2e summary v2")
    code, out, err = run(["post", str(n), "--summary", path, "--repo", REPO], h)
    assert code == 0 and js(out)["updated"] is True, err
    comments = json.loads(gh(["api", f"repos/{REPO}/issues/{n}/comments"]))
    mine = [c for c in comments if "sukkal:summary" in c["body"]]
    assert len(mine) == 1 and "v2" in mine[0]["body"], [c["body"][:40] for c in mine]
    gh(["api", "-X", "DELETE", f"repos/{REPO}/issues/comments/{mine[0]['id']}"])


# ------------------------------------------------------------------ H: learning

@case("H1-H2", "Feedback, auto-mute after 3 bad ratings, --only overrides, reset unmutes")
def h_learning():
    n, h = pr("A3"), home("h")
    code, out, err = run(["context", str(n)], h)
    assert "tests" in js(out)["checks_to_run"], js(out)["checks_to_run"]
    findings = {"head_sha": "x", "findings": [{"check": "tests", "severity": "minor", "title": f"t{i}",
                                               "path": "api/users.py", "line": i} for i in range(1, 4)]}
    run(["save", str(n), "--repo", REPO], h, input_text=json.dumps(findings))
    code, out, err = run(["feedback", str(n), "--repo", REPO, "1:down", "2:down", "3:down"], h)
    assert code == 0 and js(out)["muted_now"] == ["tests"], (out, err)
    code, out, err = run(["context", str(n), "--full"], h)
    assert "tests" not in js(out)["checks_to_run"], js(out)["checks_to_run"]
    assert any(s["name"] == "tests" and "muted" in s["reason"] for s in js(out)["checks_skipped"])
    code, out, err = run(["context", str(n), "--full", "--only", "tests"], h)
    assert js(out)["checks_to_run"] == ["tests"], js(out)["checks_to_run"]
    code, out, err = run(["feedback", "stats", "--repo", REPO], h)
    assert js(out)["checks"]["tests"]["down"] == 3, out
    code, out, err = run(["feedback", "reset", "tests", "--repo", REPO], h)
    assert js(out)["events_removed"] == 3, out
    code, out, err = run(["context", str(n), "--full"], h)
    assert "tests" in js(out)["checks_to_run"]


@case("H3c", "Insights report renders from saved state")
def h3c():
    h = home("h3")
    run(["save", str(pr("A3")), "--repo", REPO], h, input_text=json.dumps(
        {"head_sha": "x", "findings": [{"check": "security", "severity": "critical", "title": "SQLi",
                                        "path": "db/repo.py", "line": 41}]}))
    code, out, err = run(["insights", "--repo", REPO], h)
    assert code == 0 and "| security | 1 |" in out and "- `db` — 1" in out, out


# ------------------------------------------------------------------ I: queue and digest

@case("I1", "Empty queue")
def i1():
    code, out, err = run(["queue", "--repo", REPO])
    assert code == 0 and "No pull requests are waiting" in out, (out, err)


@case("I2", "Digest is sent to a webhook as {\"text\": …}")
def i2():
    received = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            received.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(200)
            self.end_headers()

        def log_message(self, *a):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.handle_request, daemon=True).start()
    code, out, err = run(["queue", "--repo", REPO, "--webhook", f"http://127.0.0.1:{server.server_port}/"])
    server.server_close()
    assert code == 0 and received and "text" in received[0], (out, err, received)


# ------------------------------------------------------------------ J, L: self-check and CLI

@case("J4", "Self-check with no changes → clear message")
def j4():
    subprocess.run(["git", "checkout", "-q", "main"], cwd=SANDBOX)
    code, out, err = run(["context", "--local", "--base", "main"])
    assert code == 1 and "no changes" in err, (code, err)


@case("L1", "init creates, keeps, and --force overwrites")
def l1():
    with tempfile.TemporaryDirectory() as repo:
        subprocess.run(["git", "init", "-q"], cwd=repo)
        code, out, _ = run(["init"], cwd=repo)
        assert code == 0 and ".sukkal/config.yaml" in js(out)["created"], out
        code, out, _ = run(["init"], cwd=repo)
        assert js(out)["created"] == [] and "CLAUDE.md" in js(out)["kept"], out
        code, out, _ = run(["init", "--force"], cwd=repo)
        assert "CLAUDE.md" in js(out)["created"], out


@case("L2", "doctor flags a missing CLAUDE.md, bad YAML and no git repo")
def l2():
    with tempfile.TemporaryDirectory() as repo:
        code, out, _ = run(["doctor"], cwd=repo)
        assert code == 1 and "not inside a git repository" in out, out
        subprocess.run(["git", "init", "-q"], cwd=repo)
        os.makedirs(os.path.join(repo, ".sukkal"))
        with open(os.path.join(repo, ".sukkal", "config.yaml"), "w") as f:
            f.write("checks:\n\tbugs: on\n")
        code, out, _ = run(["doctor"], cwd=repo)
        assert "no CLAUDE.md" in out and "settings file has an error" in out, out


@case("L3", "Clear errors: missing PR, bad flags, post with no saved review")
def l3():
    code, out, err = run(["context", "99999"])
    assert code == 1 and err.startswith("sukkal: error:"), err
    code, out, err = run(["context", "1", "--bogus"])
    assert code == 1 and "unknown option --bogus" in err, err
    code, out, err = run(["post", str(pr("A1")), "1", "--repo", REPO], home("l3"))
    assert code == 1 and "no saved review" in err, err


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--only")
    args = parser.parse_args()
    wanted = set(args.only.split(",")) if args.only else None
    for fn in CASES:
        if wanted and fn.cid not in wanted:
            continue
        try:
            fn()
            status, detail = "PASS", ""
        except Exception as err:  # noqa: BLE001 — report every failure
            status, detail = "FAIL", f"{type(err).__name__}: {str(err)[:600]}"
        results.append({"id": fn.cid, "case": fn.description, "status": status, "detail": detail})
        print(f"{status}  {fn.cid:<7} {fn.description}" + (f"\n        {detail}" if detail else ""), flush=True)
    with open(os.path.join(RESULTS, "cheap.json"), "w") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    print(f"\n{sum(r['status'] == 'PASS' for r in results)}/{len(results)} passed")


if __name__ == "__main__":
    main()
