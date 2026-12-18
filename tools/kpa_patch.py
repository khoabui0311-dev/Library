"""Apply a recorded patch inside a VERBATIM block of a Library JS component.

    python tools/kpa_patch.py FILE ID OLD_FILE NEW_FILE

OLD_FILE holds whole lines that occur exactly once in FILE; they are replaced by

    <indent>/* KPA PATCH ID { */
    <NEW_FILE lines>
    <indent>/* } KPA PATCH ID was: ["old line", ...] */

so the original lines stay in the file. tests/kpa-patch.mjs (unpatch) restores them, and the verbatim tests compare
the restored block with sources/ byte for byte. Used for the defect fixes of the review backlog (docs/REVIEW-BACKLOG.md).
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
    if "*/" in was:
        raise SystemExit(f"{pid}: original contains */")
    block = f"{indent}/* KPA PATCH {pid} {{ */\n{new}{indent}/* }} KPA PATCH {pid} was: {was} */\n"
    open(path, "w", encoding="utf-8").write(s.replace(old, block))


if __name__ == "__main__":
    f, pid, a, b = sys.argv[1:5]
    apply(f, pid, open(a, encoding="utf-8").read(), open(b, encoding="utf-8").read())
