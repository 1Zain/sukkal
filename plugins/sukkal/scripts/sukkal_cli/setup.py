"""`sukkal init` (copy templates into a repo), `sukkal doctor` (check the setup) and `sukkal setup-pr`
(open a pull request with the setup files the lead approved)."""

import os
import re
import shutil
import subprocess
import sys
import tempfile

from . import checks, config, gh, paths, scan, state, yamlish

INIT_FILES = [
    ("config.yaml", ".sukkal/config.yaml"),
    ("severity.md", ".sukkal/severity.md"),
    ("CLAUDE.md", "CLAUDE.md"),
]


def repo_root():
    result = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode != 0:
        raise RuntimeError("run this inside a git repository")
    return result.stdout.strip()


def init(force=False):
    root = repo_root()
    created, kept = [], []
    for template, target in INIT_FILES:
        dest = os.path.join(root, target)
        if os.path.exists(dest) and not force:
            kept.append(target)
            continue
        if target == "CLAUDE.md" and os.path.isfile(os.path.join(root, "AGENTS.md")):
            kept.append("AGENTS.md (used for the project's rules; no CLAUDE.md needed)")
            continue
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.copyfile(os.path.join(paths.TEMPLATES, template), dest)
        created.append(target)
    checks_dir = os.path.join(root, ".sukkal", "checks")
    os.makedirs(checks_dir, exist_ok=True)
    readme = os.path.join(checks_dir, "README.md")
    if not os.path.exists(readme):
        shutil.copyfile(os.path.join(paths.TEMPLATES, "checks-README.md"), readme)
        created.append(".sukkal/checks/README.md")
    return {"root": root, "created": created, "kept": kept}


def doctor():
    results = []

    def add(ok, message):
        results.append(("ok" if ok else "problem", message))

    add(sys.version_info >= (3, 9), f"Python {sys.version.split()[0]} (needs 3.9+)")
    try:
        gh.run(["--version"])
        add(True, "GitHub CLI installed")
        try:
            add(True, f"GitHub CLI logged in as {gh.viewer()}")
        except gh.GhError:
            add(False, "GitHub CLI not logged in: run `gh auth login`")
    except gh.GhError:
        add(False, "GitHub CLI missing: install it from https://cli.github.com")
    try:
        root = repo_root()
        add(True, f"git repository: {root}")
        for target in (".sukkal/config.yaml", paths.personal_config_file()):
            full = target if os.path.isabs(target) else os.path.join(root, target)
            if os.path.isfile(full):
                try:
                    config.load_yaml_file(full)
                    add(True, f"settings file is valid: {target}")
                except yamlish.YamlError as err:
                    add(False, f"settings file has an error: {target}: {err}")
        if not any(os.path.isfile(os.path.join(root, name)) for name in ("CLAUDE.md", "AGENTS.md")):
            add(False, "no CLAUDE.md or AGENTS.md: run /sukkal:config to write one from the code, so reviews know the project")
        try:
            add(True, f"GitHub repo: {gh.current_repo()}")
        except gh.GhError as err:
            add(False, str(err))
    except RuntimeError:
        add(False, "not inside a git repository (fine for /sukkal:queue; reviews need a repo or a PR URL)")
    home = paths.sukkal_home()
    try:
        os.makedirs(home, exist_ok=True)
        add(os.access(home, os.W_OK), f"state folder is writable: {home}")
    except OSError as err:
        add(False, f"can't create {home}: {err}")
    add(bool(checks.builtin()), f"{len(checks.builtin())} built-in checks found")
    return results


# ---------------------------------------------------------------- setup PR

SETUP_BRANCH = "sukkal/setup"


class SetupError(Exception):
    pass


def setup_file(path):
    """Only these go into a setup PR: Sukkal's own settings and the rule files."""
    name = path.rsplit("/", 1)[-1]
    return path.startswith(".sukkal/") or name in scan.RULE_NAMES


def staged_files(stage):
    found = []
    for folder, _dirs, names in os.walk(stage):
        for name in names:
            full = os.path.join(folder, name)
            found.append(os.path.relpath(full, stage).replace(os.sep, "/"))
    return sorted(found)


def git_env(root, *args, env=None, input_text=None):
    result = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, env=env, input=input_text,
                            encoding="utf-8", errors="replace")
    if result.returncode != 0:
        raise SetupError(result.stderr.strip() or f"git {' '.join(args)} failed")
    return result.stdout.strip()


def default_branch(repo):
    try:
        info = gh.run_json(["repo", "view", repo, "--json", "defaultBranchRef"])
        return (info.get("defaultBranchRef") or {}).get("name") or "main"
    except gh.GhError:
        return "main"


def pr_body(changes, note=None, intro=None):
    lines = [intro or "Sets up Sukkal reviews for this repository.", ""]
    words = {"added": "Adds", "changed": "Updates"}
    for path, status in changes:
        lines.append(f"- {words[status]} `{path}`")
    if note:
        lines += ["", note]
    lines += ["", "Sukkal reads these from a pull request's base branch, so they apply to reviews once this "
                  "is merged. Nothing else in the repo changes."]
    return "\n".join(lines)


def setup_pr(stage=None, base=None, branch=SETUP_BRANCH, title=None, note=None, dry_run=False, intro=None):
    """Commit the staged setup files on top of the base branch and open a PR. The commit is built with a
    temporary index, so the local checkout (branch, files, staging area) is never touched."""
    root = repo_root()
    repo = gh.current_repo()
    stage = stage or scan.stage_dir(root)
    if not os.path.isdir(stage):
        raise SetupError(f"nothing staged in {stage}: run /sukkal:config first")
    files = staged_files(stage)
    refused = [p for p in files if not setup_file(p)]
    if refused:
        raise SetupError("only .sukkal/ files and CLAUDE.md, AGENTS.md or REVIEW.md go in a setup PR; "
                         "remove: " + ", ".join(refused))
    if not files:
        raise SetupError(f"nothing staged in {stage}")
    base = base or default_branch(repo)
    git_env(root, "fetch", "--quiet", "origin", f"+refs/heads/{base}:refs/remotes/origin/{base}")
    base_sha = git_env(root, "rev-parse", f"refs/remotes/origin/{base}^{{commit}}")
    changes = []
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(os.environ, GIT_INDEX_FILE=os.path.join(tmp, "index"))
        git_env(root, "read-tree", base_sha, env=env)
        for path in files:
            blob = git_env(root, "hash-object", "-w", os.path.join(stage, path))
            try:
                old = git_env(root, "rev-parse", f"{base_sha}:{path}")
            except SetupError:
                old = None
            if old == blob:
                continue
            changes.append((path, "changed" if old else "added"))
            git_env(root, "update-index", "--add", "--cacheinfo", f"100644,{blob},{path}", env=env)
        if not changes:
            return {"repo": repo, "base": base, "changes": [], "note": f"{base} already has these files"}
        tree = git_env(root, "write-tree", env=env)
    message = (title or "Set up Sukkal reviews") + "\n\n" + "\n".join(
        f"- {'Add' if s == 'added' else 'Update'} {p}" for p, s in changes)
    commit = git_env(root, "commit-tree", tree, "-p", base_sha, input_text=message)
    result = {"repo": repo, "base": base, "branch": branch, "commit": commit,
              "changes": [{"path": p, "status": s} for p, s in changes]}
    if dry_run:
        return result
    if git_env(root, "ls-remote", "--heads", "origin", f"refs/heads/{branch}"):
        raise SetupError(f"the branch {branch} already exists on GitHub: merge or close its PR and delete it, "
                         "or pass --branch with another name")
    try:
        git_env(root, "push", "--quiet", "origin", f"{commit}:refs/heads/{branch}")
    except SetupError as err:
        raise SetupError(f"couldn't push {branch} to {repo} ({err}). Copy the files from {stage} into the "
                         "repo and open the PR yourself.") from err
    url = gh.run(["pr", "create", "-R", repo, "--base", base, "--head", branch,
                  "--title", title or "Set up Sukkal reviews", "--body", pr_body(changes, note, intro)]).strip()
    result["pr_url"] = url.splitlines()[-1] if url else None
    return result


RULES_BRANCH = "sukkal/review-rules"


def add_rule_line(text, line, section="Do not report"):
    """REVIEW.md with `- line` added at the end of its `## <section>` (made if missing)."""
    bullet = "- " + line.strip().lstrip("-*").strip()
    if not text or not text.strip():
        return f"# Review instructions\n\n## {section}\n\n{bullet}\n"
    lines = text.rstrip("\n").split("\n")
    heading = re.compile(r"^##\s+" + re.escape(section) + r"\s*$", re.I)
    for i, current in enumerate(lines):
        if heading.match(current.strip()):
            end = i + 1
            while end < len(lines) and not lines[end].startswith("## "):
                end += 1
            if bullet in (l.strip() for l in lines[i + 1:end]):
                return text
            insert = end
            while insert > i + 1 and not lines[insert - 1].strip():
                insert -= 1
            lines[insert:insert] = [bullet] if insert > i + 1 else ["", bullet]
            return "\n".join(lines) + "\n"
    return "\n".join(lines) + f"\n\n## {section}\n\n{bullet}\n"


def rule_pr(line, section="Do not report", reasons=None, dry_run=False):
    """Open a PR that adds one line to REVIEW.md on the default branch, after the lead's OK. Built like
    the setup PR: the checkout isn't touched."""
    root = repo_root()
    repo = gh.current_repo()
    base = default_branch(repo)
    git_env(root, "fetch", "--quiet", "origin", f"+refs/heads/{base}:refs/remotes/origin/{base}")
    try:
        current = git_env(root, "show", f"refs/remotes/origin/{base}:REVIEW.md") + "\n"
    except SetupError:
        current = None
    updated = add_rule_line(current, line, section)
    if current is not None and updated == current:
        return {"repo": repo, "base": base, "changes": [], "note": "REVIEW.md already has this line"}
    note = None
    if reasons:
        note = "Why: reviews kept being dismissed for the same reason:\n" + "\n".join(
            f"- {state.redact(str(r))[:200]}" for r in reasons[:10])
    with tempfile.TemporaryDirectory() as stage:
        with open(os.path.join(stage, "REVIEW.md"), "w", encoding="utf-8") as f:
            f.write(updated)
        for attempt in [RULES_BRANCH] + [f"{RULES_BRANCH}-{i}" for i in range(2, 10)]:
            try:
                result = setup_pr(stage=stage, base=base, branch=attempt, dry_run=dry_run, note=note,
                                  title="Add a review rule to REVIEW.md",
                                  intro=f"Adds one line under **{section}** in `REVIEW.md`: {line.strip()}")
                break
            except SetupError as err:
                if "already exists" not in str(err):
                    raise
        else:
            raise SetupError(f"branches {RULES_BRANCH} to {RULES_BRANCH}-9 already exist")
    if dry_run:
        result["review_md"] = updated
    return result
