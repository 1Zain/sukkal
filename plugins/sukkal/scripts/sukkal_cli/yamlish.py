"""A small YAML subset parser, so Sukkal needs nothing beyond the Python standard library.

Supported: nested mappings by indentation, block lists (`- item`), flow lists
(`[a, "b"]`), quoted and plain scalars, booleans (on/off/true/false/yes/no),
null (`null`, `~`), integers, floats and `#` comments. Not supported: anchors,
multi-line strings, lists of mappings, and flow mappings.
"""

import re

TRUE = {"on", "true", "yes"}
FALSE = {"off", "false", "no"}
NULL = {"null", "~", ""}


class YamlError(ValueError):
    pass


def strip_comment(line):
    """Remove a trailing `# comment` that is outside quotes."""
    quote = None
    for i, ch in enumerate(line):
        if quote:
            if ch == quote:
                quote = None
        elif ch in "'\"":
            quote = ch
        elif ch == "#" and (i == 0 or line[i - 1] in " \t"):
            return line[:i].rstrip()
    return line.rstrip()


def split_flow(text):
    """Split the inside of a flow list on commas that are outside quotes."""
    items, current, quote = [], "", None
    for ch in text:
        if quote:
            current += ch
            if ch == quote:
                quote = None
        elif ch in "'\"":
            quote = ch
            current += ch
        elif ch == ",":
            items.append(current.strip())
            current = ""
        else:
            current += ch
    if current.strip():
        items.append(current.strip())
    return items


def scalar(text):
    text = text.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "'\"":
        return text[1:-1]
    if text.startswith("[") and text.endswith("]"):
        return [scalar(item) for item in split_flow(text[1:-1])]
    low = text.lower()
    if low in TRUE:
        return True
    if low in FALSE:
        return False
    if low in NULL:
        return None
    if re.fullmatch(r"[-+]?\d+", text):
        return int(text)
    if re.fullmatch(r"[-+]?\d*\.\d+", text):
        return float(text)
    return text


def _lines(text):
    out = []
    for number, raw in enumerate(text.splitlines(), 1):
        if "\t" in raw[: len(raw) - len(raw.lstrip())]:
            raise YamlError(f"line {number}: use spaces, not tabs, for indentation")
        line = strip_comment(raw)
        if line.strip():
            out.append((len(line) - len(line.lstrip(" ")), line.strip(), number))
    return out


def _split_key(content, number):
    match = re.match(r"^(\"[^\"]*\"|'[^']*'|[^:]+?)\s*:(?:\s+(.*))?$", content)
    if not match:
        raise YamlError(f"line {number}: expected 'key: value', got {content!r}")
    key = match.group(1)
    if key[0] in "'\"":
        key = key[1:-1]
    return key, match.group(2)


def _parse_block(lines, index, indent):
    if lines[index][1].startswith("- ") or lines[index][1] == "-":
        return _parse_list(lines, index, indent)
    return _parse_map(lines, index, indent)


def _parse_list(lines, index, indent):
    items = []
    while index < len(lines):
        ind, content, number = lines[index]
        if ind < indent:
            break
        if ind > indent:
            raise YamlError(f"line {number}: unexpected indentation")
        if not (content.startswith("- ") or content == "-"):
            break
        value = content[1:].strip()
        if re.match(r"^[^'\"\[][^:]*:\s", value + " ") and not value.startswith("http"):
            raise YamlError(f"line {number}: lists of mappings are not supported")
        items.append(scalar(value))
        index += 1
    return items, index


def _parse_map(lines, index, indent):
    result = {}
    while index < len(lines):
        ind, content, number = lines[index]
        if ind < indent:
            break
        if ind > indent:
            raise YamlError(f"line {number}: unexpected indentation")
        if content.startswith("- "):
            raise YamlError(f"line {number}: list item where a key was expected")
        key, value = _split_key(content, number)
        index += 1
        if value is None or value == "":
            if index < len(lines) and lines[index][0] > ind:
                result[key], index = _parse_block(lines, index, lines[index][0])
            elif index < len(lines) and lines[index][0] == ind and lines[index][1].startswith("- "):
                # Lists may sit at the same indentation as their key.
                result[key], index = _parse_list(lines, index, ind)
            else:
                result[key] = None
        else:
            result[key] = scalar(value)
    return result, index


def loads(text):
    """Parse YAML-subset text into Python values. Empty text gives {}."""
    lines = _lines(text or "")
    if not lines:
        return {}
    value, index = _parse_block(lines, 0, lines[0][0])
    if index != len(lines):
        raise YamlError(f"line {lines[index][2]}: could not parse {lines[index][1]!r}")
    return value


def split_frontmatter(text):
    """Return (frontmatter dict, body) for a markdown file with `---` frontmatter."""
    if not text.startswith("---"):
        return {}, text
    parts = text.split("\n---", 1)
    if len(parts) < 2:
        return {}, text
    header = parts[0][3:]
    body = parts[1].split("\n", 1)[1] if "\n" in parts[1] else ""
    return loads(header), body.lstrip("\n")
