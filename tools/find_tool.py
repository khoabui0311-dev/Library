"""Search public library source groups. No network or third-party dependencies."""
import argparse
import json
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("query", nargs="?", default="")
p.add_argument("--id", dest="tool_id")
p.add_argument("--json", action="store_true")
a = p.parse_args()
root = Path(__file__).resolve().parents[1]
groups = json.loads((root / "MANIFEST.json").read_text(encoding="utf-8"))["source_groups"]
matches = [g for g in groups if (not a.tool_id or g["id"].lower() == a.tool_id.lower()) and a.query.lower() in json.dumps(g, ensure_ascii=False).lower()]
if a.json:
    print(json.dumps(matches, ensure_ascii=False, indent=2))
else:
    for g in matches:
        print(g["id"], g["status"], g["category"], g["source"]["symbols"], sep=" | ")
        print("  Source:", g["source"]["local_path"], g["source"]["lines"])
        print("  Requirements:", g["requirements"])
        print("  Tests:", ", ".join(g["tests_required"]))
