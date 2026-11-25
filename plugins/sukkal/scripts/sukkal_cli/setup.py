"""`sukkal init` (copy templates into a repo) and `sukkal doctor` (check the setup)."""

import os
import shutil
import subprocess
import sys

from . import checks, config, gh, paths, yamlish

INIT_FILES = [
    ("config.yaml", ".sukkal/config.yaml"),
    ("severity.md", ".sukkal/severity.md"),
    ("CLAUDE.md", "CLAUDE.md"),
]


def repo_root():
    result = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True)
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
        for target in (".sukkal/config.yaml", os.path.join(os.path.expanduser("~"), ".sukkal", "config.yaml")):
            full = target if os.path.isabs(target) else os.path.join(root, target)
            if os.path.isfile(full):
                try:
                    config.load_yaml_file(full)
                    add(True, f"settings file is valid: {target}")
                except yamlish.YamlError as err:
                    add(False, f"settings file has an error: {target}: {err}")
        if not any(os.path.isfile(os.path.join(root, name)) for name in ("CLAUDE.md", "AGENTS.md")):
            add(False, "no CLAUDE.md or AGENTS.md: run `sukkal init` and describe your project, so reviews know it")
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
