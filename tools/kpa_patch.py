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


_PY = re.compile(r"^[ \t]*# KPA PATCH (\S+) \{\n.*?^[ \t]*# \} KPA PATCH \1 was: ([^\n]*)\n", re.M | re.S)


def unpatch_py(s):
    """Python text with every recorded patch replaced by its original lines."""
    def back(m):
        a = json.loads(m.group(2))
        return "\n".join(a) + "\n" if a else ""
    return _PY.sub(back, s)


def patch_ids_py(s):
    return [m.group(1) for m in _PY.finditer(s)]


if __name__ == "__main__":
    f, pid, a, b = sys.argv[1:5]
    apply(f, pid, open(a, encoding="utf-8").read(), open(b, encoding="utf-8").read())
