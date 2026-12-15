"""Experimental figure contract and integrity bundle. No fitting or data conversion."""
import csv
import hashlib
import json
import math
import re
from pathlib import Path

VERSION = "0.1.0-draft"
MANIFEST = "bundle_manifest.json"
SPEC = "figure_spec.json"


def digest(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")


def token(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", value):
        raise ValueError(f"Invalid ID or flat filename: {value!r}")
    return value


def number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
        raise ValueError("Positive finite dimension required")
    return value


def validate(spec):
    if spec["version"] != VERSION:
        raise ValueError("Unsupported contract version")
    token(spec["figure_id"])
    for key in ("width_mm", "height_mm"):
        number(spec["canvas"][key])
    for key in ("journal", "stage", "column", "profile_version"):
        token(spec["target"][key])
    sources, panels = spec["sources"], spec["panels"]
    if not sources or not panels:
        raise ValueError("Sources and panels required")
    for sid, source in sources.items():
        token(sid); token(source["file"])
        if source["file"] in (SPEC, MANIFEST) or not source["file"].endswith(".csv"):
            raise ValueError("Source must be a flat CSV file")
        if not re.fullmatch(r"[0-9a-f]{64}", source["sha256"]):
            raise ValueError("Source SHA-256 required")
        token(source["dataset_revision"])
        if source["kind"] not in ("measurement", "analysis_result", "synthetic"):
            raise ValueError("Explicit source kind required")
        if source["kind"] == "analysis_result":
            token(source["analysis_revision"])
    ids = set()
    for panel in panels:
        pid = token(panel["id"])
        if pid in ids:
            raise ValueError("Duplicate panel")
        ids.add(pid)
        if not panel["series"]:
            raise ValueError("Empty panel")
        for axis in ("x", "y"):
            if panel[axis]["scale"] not in ("linear", "log") or not panel[axis]["unit"]:
                raise ValueError("Explicit axis unit and supported scale required")
        for series in panel["series"]:
            if series["source"] not in sources:
                raise ValueError("Unknown series source")
            for k in ("x_column", "y_column", "label"):
                if not isinstance(series[k], str) or not series[k]:
                    raise ValueError("Missing series binding")
            if series["x_unit"] != panel["x"]["unit"] or series["y_unit"] != panel["y"]["unit"]:
                raise ValueError("Unit mismatch; no implicit conversion")
    canonical(spec)
    return spec


def file_at(root, name):
    p = Path(root) / token(name)
    if p.is_symlink() or not p.is_file():
        raise ValueError(f"Missing or unsafe file: {name}")
    return p


def load_series(root, spec):
    validate(spec)
    output = {}
    for sid, src in spec["sources"].items():
        p = file_at(root, src["file"])
        if digest(p) != src["sha256"]:
            raise ValueError(f"Source hash mismatch: {sid}")
        with p.open(encoding="utf-8-sig", newline="") as f:
            reader = csv.reader(f)
            header = next(reader, [])
            if not header or len(set(header)) != len(header):
                raise ValueError("Missing or duplicate CSV headers")
            rows = list(reader)
        if not rows or any(len(r) != len(header) for r in rows):
            raise ValueError("Empty or ragged CSV")
        output[sid] = (header, rows)
    result = []
    for panel in spec["panels"]:
        curves = []
        for s in panel["series"]:
            header, rows = output[s["source"]]
            ix, iy = header.index(s["x_column"]), header.index(s["y_column"])
            x, y = zip(*[(float(r[ix]), float(r[iy])) for r in rows])
            for vals, axis in ((x, "x"), (y, "y")):
                if any(not math.isfinite(v) or (panel[axis]["scale"] == "log" and v <= 0) for v in vals):
                    raise ValueError("Nonfinite or invalid log data; no silent filtering")
            curves.append((s["label"], x, y))
        result.append((panel, curves))
    return result


def seal(root, spec, *, artifacts, runtime):
    """Seal an existing flat bundle; not a signature or scientific certification."""
    root = Path(root)
    load_series(root, spec)
    if not artifacts or not runtime:
        raise ValueError("Artifact list and runtime required")
    names = [s["file"] for s in spec["sources"].values()] + list(artifacts)
    if SPEC in names or MANIFEST in names or len(set(names)) != len(names):
        raise ValueError("Duplicate or reserved bundle filename")
    hashes = {n: digest(file_at(root, n)) for n in names}
    for src in spec["sources"].values():
        if hashes[src["file"]] != src["sha256"]:
            raise ValueError("Source changed while sealing")
    if set(p.name for p in root.iterdir()) != set(names):
        raise ValueError("Unexpected existing files; use a fresh bundle directory")
    data = canonical(spec)
    (root / SPEC).write_bytes(data)
    hashes[SPEC] = hashlib.sha256(data).hexdigest()
    manifest = {"version": VERSION, "files": hashes, "artifacts": list(artifacts), "runtime": runtime}
    (root / MANIFEST).write_bytes(canonical(manifest))
    return manifest


def verify(root):
    root = Path(root)
    manifest = json.loads(file_at(root, MANIFEST).read_text(encoding="utf-8"))
    if manifest["version"] != VERSION:
        raise ValueError("Unsupported bundle version")
    hashes = manifest["files"]
    if set(p.name for p in root.iterdir()) != set(hashes) | {MANIFEST} or MANIFEST in hashes:
        raise ValueError("Missing or unexpected bundle files")
    for name, expected in hashes.items():
        if digest(file_at(root, name)) != expected:
            raise ValueError(f"Bundle hash mismatch: {name}")
    spec = json.loads(file_at(root, SPEC).read_text(encoding="utf-8"))
    load_series(root, spec)
    sources = [s["file"] for s in spec["sources"].values()]
    artifacts = manifest["artifacts"]
    if not artifacts or not manifest["runtime"] or set(hashes) != set(sources + artifacts + [SPEC]) or len(set(sources + artifacts + [SPEC])) != len(sources + artifacts + [SPEC]):
        raise ValueError("Inconsistent bundle manifest")
    return spec


def render(root, spec, output):
    """Limited original line renderer; reuse PUB-CORE-01. No solver rerun."""
    from publication import create_mosaic, publication_style, save_exact
    import matplotlib.pyplot as plt
    curves = load_series(root, spec)
    w, h = (spec["canvas"][k] for k in ("width_mm", "height_mm"))
    with publication_style():
        fig, axes = create_mosaic([[p["id"]] for p, _ in curves], w, h)
        try:
            for panel, series in curves:
                ax = axes[panel["id"]]
                for label, x, y in series:
                    ax.plot(x, y, label=label)
                for axis in ("x", "y"):
                    getattr(ax, f"set_{axis}scale")(panel[axis]["scale"])
                    getattr(ax, f"set_{axis}label")(f'{panel[axis]["label"]} ({panel[axis]["unit"]})')
                ax.legend()
            save_exact(fig, output, w, h)
        finally:
            plt.close(fig)
