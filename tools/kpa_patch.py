"""Apply a recorded patch inside a VERBATIM block of a Library JS or Python component.

    python tools/kpa_patch.py FILE ID OLD_FILE NEW_FILE

OLD_FILE holds whole lines that occur exactly once in FILE; they are replaced by

    <indent>/* KPA PATCH ID { */
    <NEW_FILE lines>
    <indent>/* } KPA PATCH ID was: ["old line", ...] */

(for a .py file: "<indent># KPA PATCH ID {" and "<indent># } KPA PATCH ID was: [...]"), so the original lines
stay in the file. tests/kpa-patch.mjs (unpatch) restores them, and the verbatim tests compare
the restored block with sources/ byte for byte; for Python, unpatch_py() and patch_ids_py() below do the same. Used for the defect fixes of the review backlog (docs/REVIEW-BACKLOG.md on branch work/lib-review-backlog @ 1038bb4c).
"""
import json
import re
import sys


def apply(path, pid, old, new):
    s = open(path, encoding="utf-8").read()
    if not old.endswith("\n"):
        old += "\n"
    if not new.endswith("\n") and new:
        new += "\n"
    if s.count(old) != 1:
        raise SystemExit(f"{pid}: old text found {s.count(old)} times in {path}")
    i = s.index(old)
    if i and s[i - 1] != "\n":
        raise SystemExit(f"{pid}: old text must start at a line start")
    indent = re.match(r"[ \t]*", old).group(0)
    was = json.dumps(old[:-1].split("\n"), ensure_ascii=False)
    if str(path).endswith(".py"):
        block = f"{indent}# KPA PATCH {pid} {{\n{new}{indent}# }} KPA PATCH {pid} was: {was}\n"
    else:
        if "*/" in was:
            raise SystemExit(f"{pid}: original contains */")
        block = f"{indent}/* KPA PATCH {pid} {{ */\n{new}{indent}/* }} KPA PATCH {pid} was: {was} */\n"
    open(path, "w", encoding="utf-8").write(s.replace(old, block))


_PY_OPEN = re.compile(r"^[ \t]*# KPA PATCH (\S+) \{$")
_PY_CLOSE = re.compile(r"^[ \t]*# \} KPA PATCH (\S+) was: (.*)$")


def _py_blocks(s):
    """[(id, start line, end line, original lines)] of the recorded patches of a Python text. Fail-closed (fix
    round 3, R44-16): a nested, mismatched, duplicate, unclosed or unopened marker raises ValueError instead
    of a lazy match that could swallow the lines between two blocks."""
    lines = s.split("\n")
    out, cur, seen = [], None, set()
    for n, l in enumerate(lines):
        o, c = _PY_OPEN.match(l), _PY_CLOSE.match(l)
        if o:
            if cur:
                raise ValueError(f"line {n + 1}: patch {o.group(1)} opens inside patch {cur[0]}")
            if o.group(1) in seen:
                raise ValueError(f"line {n + 1}: patch {o.group(1)} recorded twice")
            cur = (o.group(1), n)
        elif c:
            if not cur:
                raise ValueError(f"line {n + 1}: patch {c.group(1)} closes but none is open")
            if c.group(1) != cur[0]:
                raise ValueError(f"line {n + 1}: patch {c.group(1)} closes patch {cur[0]}")
            try:
                was = json.loads(c.group(2))
            except json.JSONDecodeError:
                raise ValueError(f"line {n + 1}: patch {cur[0]}: the recorded original is not JSON") from None
            if not (isinstance(was, list) and all(isinstance(x, str) for x in was)):
                raise ValueError(f"line {n + 1}: patch {cur[0]}: the recorded original is not a list of lines")
            seen.add(cur[0])
            out.append((cur[0], cur[1], n, was))
            cur = None
        elif "KPA PATCH" in l and re.match(r"^[ \t]*# (\} )?KPA PATCH\b", l):
            raise ValueError(f"line {n + 1}: malformed patch marker: {l.strip()}")
    if cur:
        raise ValueError(f"patch {cur[0]} opened on line {cur[1] + 1} is not closed")
    return out


def unpatch_py(s):
    """Python text with every recorded patch replaced by its original lines (ValueError on malformed markers)."""
    lines, out, k = s.split("\n"), [], 0
    for _, a, b, was in _py_blocks(s):
        out += lines[k:a] + was
        k = b + 1
    return "\n".join(out + lines[k:])


def patch_ids_py(s):
    return [b[0] for b in _py_blocks(s)]


if __name__ == "__main__":
    f, pid, a, b = sys.argv[1:5]
    apply(f, pid, open(a, encoding="utf-8").read(), open(b, encoding="utf-8").read())
