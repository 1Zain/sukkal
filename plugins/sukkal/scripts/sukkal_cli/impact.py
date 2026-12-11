"""What else could break: code outside a change that uses the functions and classes it changed.

Reads the diff for definitions it removes, moves, renames or changes, then searches the rest of the
repository for their names. A heuristic that works for any language: it matches names, it doesn't
compile anything, so a use may be another thing with the same name. The check runners decide.
"""

import os
import re
import subprocess
import tarfile
import time

from . import gh, paths, risk, state

MAX_SYMBOLS = 8      # names traced per review
MAX_USES = 8         # uses listed per name
TOO_COMMON = 40      # more uses than this: give the count only

DEFINITIONS = [re.compile(p) for p in (
    r"^\s*(?:async\s+)?def\s+(?:self\.)?([A-Za-z_]\w*[?!]?)\s*[(:]?",                    # Python, Ruby
    r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s*\*?\s*([A-Za-z_$][\w$]*)\s*[<(]",  # JS, TS, PHP
    r"^\s*(?:export\s+)?(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*(?::[^=]*)?=\s*(?:async\s+)?"
    r"(?:function\b|\([^)]*\)\s*(?::[^=]*)?=>|[A-Za-z_$][\w$]*\s*=>)",                    # arrow functions
    r"^func\s+(?:\([^)]*\)\s*)?([A-Za-z_]\w*)\s*[\[(]",                                    # Go
    r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:const\s+)?(?:async\s+)?(?:unsafe\s+)?fn\s+([A-Za-z_]\w*)",  # Rust
    r"^\s*(?:(?:public|private|protected|internal|open|override|static|final|abstract|suspend|inline|"
    r"operator|fileprivate|mutating|class)\s+)*(?:fun|func)\s+(?:<[^>]*>\s*)?(?:[\w.]+\.)?([A-Za-z_]\w*)",  # Kotlin, Swift
    r"^\s*(?:(?:public|private|protected|static|final|abstract)\s+)+function\s+&?([A-Za-z_]\w*)\s*\(",  # PHP methods
    r"^\s*(?:(?:public|private|protected|internal|static|final|abstract|override|virtual|async|"
    r"synchronized|sealed|extern|unsafe)\s+)+(?:[\w<>\[\],.?]+\s+)+([A-Za-z_]\w*)\s*\(",  # Java, C#
    r"^\s*(?:export\s+)?(?:default\s+)?(?:(?:public|abstract|final|sealed|data|pub|open)\s+)*"
    r"(?:class|interface|struct|enum|trait|protocol|record)\s+([A-Za-z_]\w*)",            # types
    r"^type\s+([A-Za-z_]\w*)\s+(?:struct|interface)\b",                                    # Go types
    r"^\s+(?:(?:public|private|protected|static|async|readonly|override|get|set)\s+)*"
    r"([A-Za-z_$][\w$]*)\s*(?:<[^>]*>)?\s*\([^)]*\)\s*(?::\s*[^={]+)?\{\s*$",              # JS/TS methods
)]
TYPES = (DEFINITIONS[-3], DEFINITIONS[-2])
KEYWORDS = {"if", "for", "while", "switch", "catch", "return", "function", "else", "do", "try", "new",
            "typeof", "await", "yield", "with", "elif", "except", "match", "case", "fn", "func", "def"}
# Names too generic to trace by name alone.
COMMON = {"main", "init", "setup", "teardown", "run", "get", "set", "put", "post", "patch", "delete",
          "update", "create", "handle", "handler", "render", "call", "apply", "execute", "process",
          "start", "stop", "close", "open", "read", "write", "load", "save", "build", "parse",
          "validate", "to_dict", "from_dict", "toString", "toJSON", "equals", "hashCode",
          "constructor", "default", "index", "show", "list", "value", "name", "test", "configure",
          "register", "reset", "clear", "next", "map", "filter", "reduce", "then", "app", "config",
          "data", "item", "items", "key", "keys", "Meta", "Config", "Props", "State", "Error"}
CHANGE_ORDER = {"removed": 0, "moved": 0, "signature": 1, "body": 2}
CHANGE_TEXT = {"removed": "removed or renamed", "moved": "moved", "signature": "signature changed",
               "body": "changed inside"}


class SearchError(RuntimeError):
    pass


class TooCommon(Exception):
    def __init__(self, count):
        super().__init__(count)
        self.count = count


def definition_name(line):
    """The name a line defines (function, method or type), or None."""
    for pattern in DEFINITIONS:
        match = pattern.match(line or "")
        if match and match.group(1) not in KEYWORDS:
            return match.group(1)
    return None


def is_type(line):
    return any(pattern.match(line or "") for pattern in TYPES)


def traceable(name):
    return (len(name) >= 3 and name not in COMMON and not name.startswith("test")
            and not (name.startswith("__") and name.endswith("__")))


def _norm(text):
    return re.sub(r"\s+", " ", text).strip()


def changed_symbols(parsed):
    """Definitions this diff removes, moves, re-signs or edits, most likely to break callers first."""
    symbols, defined_in = [], {}
    for path, info in parsed.items():
        for hunk in info["hunks"]:
            for kind, _old, _new, text in hunk["lines"]:
                name = definition_name(text) if kind == "+" else None
                if name:
                    defined_in.setdefault(name, path)
    for path, info in parsed.items():
        if info["status"] == "added" or not risk.is_code(path):
            continue
        removed, added, body = {}, {}, {}
        for hunk in info["hunks"]:
            context = hunk.get("context", "")
            current = None if is_type(context) else definition_name(context)
            last_new = hunk["new_start"] - 1
            for kind, old_no, new_no, text in hunk["lines"]:
                name = definition_name(text)
                if name:
                    if kind == "-":
                        removed.setdefault(name, (old_no, text))
                    elif kind == "+":
                        added.setdefault(name, (new_no, text))
                    current = None if is_type(text) else name
                elif kind != " " and current and text.strip():
                    body.setdefault(current, new_no or last_new + 1)
                last_new = new_no or last_new
        for name, (_old_no, old_text) in removed.items():
            if name in added:
                new_no, new_text = added[name]
                if _norm(old_text) != _norm(new_text):
                    symbols.append({"name": name, "change": "signature", "path": path, "line": new_no,
                                    "was": old_text.strip(), "now": new_text.strip()})
                continue
            entry = {"name": name, "change": "removed", "path": path, "line": None, "was": old_text.strip()}
            elsewhere = defined_in.get(name)
            if elsewhere and elsewhere != path:
                entry.update(change="moved", to=elsewhere)
            symbols.append(entry)
        for name, line in body.items():
            if name in removed or name in added:
                continue
            symbols.append({"name": name, "change": "body", "path": path, "line": line})
    seen, result = set(), []
    for symbol in sorted(symbols, key=lambda s: CHANGE_ORDER[s["change"]]):
        if symbol["name"] in seen or not traceable(symbol["name"]):
            continue
        seen.add(symbol["name"])
        result.append(symbol)
    return result[:MAX_SYMBOLS]


def word(name):
    return re.compile(r"(?<![\w$])" + re.escape(name) + r"(?![\w$])")


def lines_using(text, name):
    pattern = word(name)
    return [(number, line) for number, line in enumerate(text.splitlines(), 1) if pattern.search(line)]


class LocalSearch:
    """`git grep` in a local clone: at a commit (`ref`) or in the working tree. Reads only."""

    def __init__(self, root, ref=None):
        self.root, self.ref = root, ref

    def uses(self, name):
        args = ["git", "grep", "-n", "-z", "-I", "-w", "-F", "--full-name", "-e", name]
        if self.ref:
            args.append(self.ref)
        result = subprocess.run(args + ["--"], cwd=self.root, capture_output=True, text=True,
                                encoding="utf-8", errors="replace")
        if result.returncode not in (0, 1):
            raise SearchError(result.stderr.strip() or "git grep failed")
        hits = []
        for row in result.stdout.splitlines():
            parts = row.split("\0")
            if len(parts) < 3:
                continue
            path, number, text = parts[0], parts[1], "\0".join(parts[2:])
            if self.ref and path.startswith(self.ref + ":"):
                path = path[len(self.ref) + 1:]
            if number.isdigit():
                hits.append((path, int(number), text))
        return hits


    def top(self, path, lines=5):
        """The first lines of `path` at `ref` (or in the working tree), or None."""
        if self.ref:
            result = subprocess.run(["git", "show", f"{self.ref}:{path}"], cwd=self.root, capture_output=True)
            if result.returncode != 0:
                return None
            text = result.stdout[:4096].decode("utf-8", "replace")
        else:
            try:
                with open(os.path.join(self.root, path), encoding="utf-8", errors="replace") as f:
                    text = f.read(4096)
            except OSError:
                return None
        return "\n".join(text.splitlines()[:lines])


class _Capped:
    """A stream that stops after `limit` bytes."""

    def __init__(self, stream, limit):
        self.stream, self.limit, self.total = stream, limit, 0

    def read(self, size=-1):
        data = self.stream.read(size)
        self.total += len(data)
        if self.total > self.limit:
            raise SearchError(f"the repository is over {self.limit // 1_000_000} MB, too big to download "
                              "for this; review from a clone of the repository to see callers")
        return data


class ArchiveSearch:
    """The repository at `ref`, downloaded once as an archive and searched in memory. Nothing is
    written to disk. Works for private repositories and any branch or commit."""

    MAX_DOWNLOAD = 200_000_000
    MAX_FILE = 1_000_000

    def __init__(self, repo, ref):
        self.repo, self.ref, self.files = repo, ref, None

    def load(self):
        for attempt in range(gh.RETRIES + 1):
            try:
                self._download()
                return
            except SearchError as err:
                if attempt == gh.RETRIES or not gh.should_retry(["api", "tarball"], str(err)):
                    raise
                time.sleep(min(0.5 * 2 ** attempt, 4))

    def _download(self):
        try:
            proc = subprocess.Popen(["gh", "api", f"repos/{self.repo}/tarball/{self.ref}"],
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        except FileNotFoundError:
            raise SearchError("the GitHub CLI (gh) is not installed")
        files = {}
        try:
            with tarfile.open(fileobj=_Capped(proc.stdout, self.MAX_DOWNLOAD), mode="r|gz") as archive:
                for member in archive:
                    path = member.name.split("/", 1)[-1]
                    if not member.isfile() or member.size > self.MAX_FILE or not risk.CODE_EXTENSIONS.search(path):
                        continue
                    files[path] = archive.extractfile(member).read().decode("utf-8", "replace")
        except tarfile.TarError:
            pass                              # the error message comes from gh below
        finally:
            if proc.poll() is None:
                proc.kill()
            stderr = proc.communicate()[1].decode("utf-8", "replace").strip()
        if not files and proc.returncode:
            raise SearchError(f"couldn't download the repository ({stderr.splitlines()[-1] if stderr else 'gh failed'})")
        self.files = files

    def top(self, path, lines=5):
        """The first lines of `path`, only if the archive is already downloaded."""
        text = (self.files or {}).get(path)
        return "\n".join(text.splitlines()[:lines]) if text is not None else None

    def uses(self, name):
        if self.files is None:
            self.load()
        hits = []
        for path, text in self.files.items():
            if name in text:
                hits += [(path, number, line) for number, line in lines_using(text, name)]
        return hits


def trace(parsed, search, head_text=None):
    """Uses of changed definitions outside the diff's changed lines.

    `search.uses(name)` returns (path, line, text) at the base (or working tree). Files the diff
    changes are re-read at the head with `head_text(path)` when given, so line numbers match the PR.
    """
    result = {"symbols": [], "note": None}
    symbols = changed_symbols(parsed)
    if not symbols:
        return result
    heads = {}
    for symbol in symbols:
        name = symbol["name"]
        try:
            hits = search.uses(name)
            if len(hits) > TOO_COMMON:
                raise TooCommon(len(hits))
        except TooCommon as many:
            result["symbols"].append(dict(symbol, uses=[], total=many.count, too_common=True))
            continue
        except SearchError as err:
            left = symbols[symbols.index(symbol):]
            result["note"] = f"{err}. Not traced: " + ", ".join(s["name"] for s in left)
            break
        uses = []
        for path, number, text in hits:
            if path in parsed:
                continue                     # re-read at the head below
            uses.append((path, number, text))
        for path, info in parsed.items():
            if info["status"] == "deleted" or not any(p == path for p, _n, _t in hits):
                continue
            if head_text is None:
                rows = [(n, t) for p, n, t in hits if p == path]
            else:
                if path not in heads:
                    try:
                        heads[path] = head_text(path) or ""
                    except gh.GhError:
                        heads[path] = ""
                rows = lines_using(heads[path], name)
            changed = {new for hunk in info["hunks"] for kind, _o, new, _t in hunk["lines"] if kind == "+"}
            uses += [(path, n, t) for n, t in rows if n not in changed]
        uses = [(p, n, t) for p, n, t in uses
                if risk.CODE_EXTENSIONS.search(p) and definition_name(t) != name]   # code and tests, not docs
        if not uses:
            continue
        uses.sort(key=lambda u: (paths.is_test_file(u[0]), u[0] not in parsed, u[0], u[1]))
        result["symbols"].append(dict(symbol, total=len(uses), too_common=False,
                                      uses=[{"path": p, "line": n, "code": state.redact(t.strip())[:160]}
                                            for p, n, t in uses[:MAX_USES]]))
    return result


def where(symbol):
    if symbol["change"] == "removed":
        return f"was in {symbol['path']}"
    if symbol["change"] == "moved":
        return f"from {symbol['path']} to {symbol['to']}"
    return f"{symbol['path']}:{symbol['line']}"


def render(impact):
    """The callers file for the review bundle."""
    lines = ["# What else could break",
             "# Code outside this PR's changed lines that uses functions or types it changed. Found by",
             "# name, so a use may be something else with the same name. Files the PR doesn't touch are",
             "# shown as on the base branch; files it touches, as on the PR head.", ""]
    for symbol in impact["symbols"]:
        lines.append(f"{symbol['name']} — {CHANGE_TEXT[symbol['change']]} · {where(symbol)}")
        if symbol.get("was"):
            lines.append(f"  was: {state.redact(symbol['was'])[:200]}")
        if symbol.get("now"):
            lines.append(f"  now: {state.redact(symbol['now'])[:200]}")
        if symbol["too_common"]:
            count = f"{symbol['total']} places" if symbol.get("total") else "many places"
            lines += [f"  used in {count}: too common to list; search for it if the change matters", ""]
            continue
        lines.append(f"  used at ({symbol['total']}):")
        width = max(len(f"{u['path']}:{u['line']}") for u in symbol["uses"])
        for use in symbol["uses"]:
            lines.append(f"    {(use['path'] + ':' + str(use['line'])).ljust(width)}  {use['code']}")
        if symbol["total"] > len(symbol["uses"]):
            lines.append(f"    … {symbol['total'] - len(symbol['uses'])} more")
        lines.append("")
    if impact.get("note"):
        lines.append(f"Note: {impact['note']}")
    return "\n".join(lines).rstrip() + "\n"


def summary(impact):
    """A short version for the briefing."""
    rows = []
    for symbol in impact["symbols"]:
        rows.append({"name": symbol["name"], "change": CHANGE_TEXT[symbol["change"]], "at": where(symbol),
                     "uses": symbol.get("total"), "too_common": symbol["too_common"],
                     "where": [f"{u['path']}:{u['line']}" for u in symbol["uses"][:3]]})
    return {"symbols": rows, "note": impact.get("note")}
