"""Parse unified diffs: which files changed, and which new-side lines can take a comment."""

import re

HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def split_files(patch):
    """Split a multi-file patch into {path: chunk_text}, keyed by the new path."""
    chunks, current_path, current = {}, None, []
    for line in patch.splitlines(keepends=True):
        if line.startswith("diff --git "):
            if current_path is not None:
                chunks[current_path] = "".join(current)
            match = re.match(r"diff --git a/(.*?) b/(.*)$", line.rstrip("\n"))
            current_path = match.group(2) if match else line.split()[-1]
            current = [line]
        elif current_path is not None:
            if line.startswith("+++ b/"):
                current_path = line[6:].rstrip("\n")
            current.append(line)
    if current_path is not None:
        chunks[current_path] = "".join(current)
    return chunks


def parse_file(chunk):
    """Return {'status', 'hunks': [{'new_start', 'lines': [(kind, old_no, new_no, text)]}]}."""
    status = "modified"
    if "\nnew file mode" in chunk or "--- /dev/null" in chunk:
        status = "added"
    elif "\ndeleted file mode" in chunk or "+++ /dev/null" in chunk:
        status = "deleted"
    elif "\nrename from " in chunk:
        status = "renamed"
    hunks, hunk, old_no, new_no = [], None, 0, 0
    for line in chunk.splitlines():
        match = HUNK.match(line)
        if match:
            old_no, new_no = int(match.group(1)), int(match.group(3))
            hunk = {"new_start": new_no, "lines": []}
            hunks.append(hunk)
            continue
        if hunk is None or line.startswith("\\"):
            continue
        if line.startswith("+") and not line.startswith("+++"):
            hunk["lines"].append(("+", None, new_no, line[1:]))
            new_no += 1
        elif line.startswith("-") and not line.startswith("---"):
            hunk["lines"].append(("-", old_no, None, line[1:]))
            old_no += 1
        elif line.startswith(" ") or line == "":
            hunk["lines"].append((" ", old_no, new_no, line[1:]))
            old_no += 1
            new_no += 1
    return {"status": status, "hunks": hunks}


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


def _blocks(parsed, kind, min_lines):
    """Runs of at least `min_lines` consecutive added (or removed) non-blank lines."""
    blocks = []
    for path, info in parsed.items():
        for hunk in info["hunks"]:
            run = []
            for line_kind, old, new, text in hunk["lines"] + [(None, None, None, None)]:
                if line_kind == kind and text is not None and text.strip():
                    run.append((old if kind == "-" else new, text.strip()))
                    continue
                if line_kind == kind:  # blank line inside a block
                    continue
                if len(run) >= min_lines:
                    blocks.append((path, run[0][0], len(run), "\n".join(t for _, t in run)))
                run = []
    return blocks


def detect_moves(parsed, min_lines=4):
    """Code removed in one place and added unchanged somewhere else (ignoring indentation)."""
    removed = {}
    for path, start, count, text in _blocks(parsed, "-", min_lines):
        removed.setdefault(text, (path, start, count))
    moves = []
    for path, start, count, text in _blocks(parsed, "+", min_lines):
        if text in removed:
            src = removed[text]
            moves.append({"from": f"{src[0]}:{src[1]}", "to": f"{path}:{start}", "lines": count})
    return moves


def filter_patch(patch, keep):
    """Keep only the files for which keep(path) is true."""
    return "".join(chunk for path, chunk in split_files(patch).items() if keep(path))
