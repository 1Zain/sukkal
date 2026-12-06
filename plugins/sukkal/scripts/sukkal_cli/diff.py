"""Parse unified diffs: which files changed, and which new-side lines can take a comment."""

import re

HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
ESCAPES = {"n": b"\n", "t": b"\t", '"': b'"', "\\": b"\\", "a": b"\a", "b": b"\b", "f": b"\f",
           "r": b"\r", "v": b"\v"}


def unquote(path):
    """Undo git's C-style quoting of unusual paths: "a/gu\\303\\255a de estilo.md" → a/guía de estilo.md."""
    if not (len(path) >= 2 and path[0] == path[-1] == '"'):
        return path
    raw, out, i = path[1:-1], bytearray(), 0
    while i < len(raw):
        ch = raw[i]
        if ch == "\\" and i + 1 < len(raw):
            nxt = raw[i + 1]
            if nxt in "01234567" and re.match(r"[0-7]{3}", raw[i + 1:i + 4]):
                out.append(int(raw[i + 1:i + 4], 8))
                i += 4
                continue
            out += ESCAPES.get(nxt, nxt.encode("utf-8"))
            i += 2
            continue
        out += ch.encode("utf-8")
        i += 1
    return out.decode("utf-8", errors="replace")


def header_paths(line):
    """Old and new paths from a `diff --git` line, quoted or not."""
    rest = line[len("diff --git "):].rstrip("\n")
    quoted = re.match(r'^("(?:[^"\\]|\\.)*"|a/\S*?) ("(?:[^"\\]|\\.)*"|b/.*)$', rest)
    if quoted and (quoted.group(1).startswith('"') or quoted.group(2).startswith('"')):
        old, new = unquote(quoted.group(1)), unquote(quoted.group(2))
    else:
        match = re.match(r"a/(.*?) b/(.*)$", rest)
        old, new = (match.group(1), match.group(2)) if match else (rest, rest)
    return old[2:] if old.startswith("a/") else old, new[2:] if new.startswith("b/") else new


def split_files(patch):
    """Split a multi-file patch into {path: chunk_text}, keyed by the new path."""
    chunks, current_path, current, in_hunks = {}, None, [], False
    for line in patch.splitlines(keepends=True):
        if line.startswith("diff --git "):
            if current_path is not None:
                chunks[current_path] = "".join(current)
            current_path = header_paths(line)[1]
            current, in_hunks = [line], False
        elif current_path is not None:
            if line.startswith("@@ "):
                in_hunks = True
            elif line.startswith("+++ ") and not in_hunks:  # inside a hunk it's an added line
                target = unquote(line[4:].rstrip("\n"))
                if target.startswith("b/"):
                    current_path = target[2:]
            current.append(line)
    if current_path is not None:
        chunks[current_path] = "".join(current)
    return chunks


def parse_file(chunk):
    """Return {'status', 'hunks': [{'new_start', 'context', 'lines': [(kind, old_no, new_no, text)]}]}.

    `---` / `+++` are file headers only before the first hunk; inside a hunk they are a removed line
    starting with `--` (an SQL comment, a YAML `---`) or an added line starting with `++`.
    """
    header = chunk.split("\n@@ ", 1)[0].splitlines()
    status = "modified"
    if any(l.startswith("new file mode") for l in header) or "--- /dev/null" in header:
        status = "added"
    elif any(l.startswith("deleted file mode") for l in header) or "+++ /dev/null" in header:
        status = "deleted"
    elif any(l.startswith("rename from ") for l in header):
        status = "renamed"
    old_path = next((unquote(l[len("rename from "):]) for l in header if l.startswith("rename from ")), None)
    hunks, hunk, old_no, new_no = [], None, 0, 0
    for line in chunk.splitlines():
        match = HUNK.match(line)
        if match:
            old_no, new_no = int(match.group(1)), int(match.group(3))
            # Text after the second @@ is the nearest line above that looks like a definition.
            hunk = {"new_start": new_no, "context": line[match.end():].strip(), "lines": []}
            hunks.append(hunk)
            continue
        if hunk is None or line.startswith("\\"):
            continue
        if line.startswith("+"):
            hunk["lines"].append(("+", None, new_no, line[1:]))
            new_no += 1
        elif line.startswith("-"):
            hunk["lines"].append(("-", old_no, None, line[1:]))
            old_no += 1
        elif line.startswith(" ") or line == "":
            hunk["lines"].append((" ", old_no, new_no, line[1:]))
            old_no += 1
            new_no += 1
    parsed = {"status": status, "hunks": hunks}
    if old_path:
        parsed["old_path"] = old_path
    return parsed


def parse(patch):
    return {path: parse_file(chunk) for path, chunk in split_files(patch).items()}


def commentable_lines(parsed_file):
    """Map each new-side line number GitHub accepts a comment on to its hunk index."""
    lines = {}
    for index, hunk in enumerate(parsed_file["hunks"]):
        for kind, _old, new, _text in hunk["lines"]:
            if kind in ("+", " ") and new is not None:
                lines[new] = index
    return lines


def added_lines(parsed_file):
    return {new for hunk in parsed_file["hunks"] for kind, _o, new, _t in hunk["lines"] if kind == "+"}


def stats(parsed):
    added = removed = 0
    for info in parsed.values():
        for hunk in info["hunks"]:
            for kind, *_ in hunk["lines"]:
                added += kind == "+"
                removed += kind == "-"
    return {"files": len(parsed), "additions": added, "deletions": removed}


def _runs(parsed, kind):
    """Runs of consecutive added (or removed) lines per hunk, blank lines dropped: [(path, [(no, text)])]."""
    runs = []
    for path, info in parsed.items():
        for hunk in info["hunks"]:
            run = []
            for line_kind, old, new, text in hunk["lines"] + [(None, None, None, None)]:
                if line_kind == kind:
                    if text.strip():
                        run.append((old if kind == "-" else new, text.strip()))
                    continue
                if run:
                    runs.append((path, run))
                run = []
    return runs


def detect_moves(parsed, min_lines=4, max_lines=20000):
    """Code removed in one place and added unchanged somewhere else (ignoring indentation and blank lines).

    Finds every stretch of at least `min_lines` removed lines that reappears, in order, among added lines.
    """
    added = _runs(parsed, "+")
    if sum(len(run) for _, run in added) > max_lines:
        return []
    where = {}
    for a_index, (_path, run) in enumerate(added):
        for k, (_no, text) in enumerate(run):
            where.setdefault(text, []).append((a_index, k))
    moves = []
    for r_path, removed in _runs(parsed, "-"):
        j = 0
        while j < len(removed):
            best = (0, None, None)
            for a_index, k in where.get(removed[j][1], []):
                run = added[a_index][1]
                length = 0
                while (j + length < len(removed) and k + length < len(run)
                       and removed[j + length][1] == run[k + length][1]):
                    length += 1
                if length > best[0]:
                    best = (length, a_index, k)
            length, a_index, k = best
            if length >= min_lines:
                a_path, run = added[a_index]
                moves.append({"from": f"{r_path}:{removed[j][0]}", "to": f"{a_path}:{run[k][0]}", "lines": length})
                j += length
            else:
                j += 1
    return moves


def annotate(patch):
    """A diff with each line's real line number printed, so nobody has to count from hunk headers.

        ### api/orders.py  (modified)
        @@ -10,4 +10,6 @@
          10  10   │ def list_orders(request, user):
              11 + │     page = ...
          11      - │     old line
    Columns: new-file line, old-file line, +/-/space, code. Comment on new-file line numbers.
    """
    out = []
    for path, info in parse(patch).items():
        out.append(f"### {path}  ({info['status']})")
        for hunk in info["hunks"]:
            out.append(f"@@ new line {hunk['new_start']} @@")
            for kind, old, new, text in hunk["lines"]:
                new_col = f"{new:>5}" if new is not None and kind != "-" else "     "
                old_col = f"{old:>5}" if old is not None and kind != "+" else "     "
                out.append(f"{new_col} {old_col} {kind} │ {text}")
        out.append("")
    return "\n".join(out) + "\n"


def relocate(finding, parsed):
    """Fix a finding's line using the exact code it quotes (`code`), if that code is in the diff.

    Returns the corrected finding (a copy) and whether the line changed.
    """
    code = (finding.get("code") or "").strip()
    info = parsed.get(finding.get("path"))
    if not code or not info:
        return finding, False
    lines = [(new, text.strip()) for hunk in info["hunks"] for kind, _o, new, text in hunk["lines"]
             if kind in ("+", " ") and new is not None]
    exact = [no for no, text in lines if text == code]
    candidates = exact or ([no for no, text in lines if code in text] if len(code) >= 8 else [])
    if not candidates:
        return finding, False
    line = finding.get("line") if isinstance(finding.get("line"), int) else candidates[0]
    best = min(candidates, key=lambda no: abs(no - line))
    if best == finding.get("line"):
        return finding, False
    fixed = dict(finding, line=best, line_reported=finding.get("line"))
    if isinstance(finding.get("end_line"), int) and isinstance(finding.get("line"), int):
        fixed["end_line"] = finding["end_line"] + (best - finding["line"])
    return fixed, True


def filter_patch(patch, keep):
    """Keep only the files for which keep(path) is true."""
    return "".join(chunk for path, chunk in split_files(patch).items() if keep(path))
