"""Experimental figure preflight; never certifies publisher acceptance."""
from math import isfinite
from pathlib import Path

VERSION = "0.1.0-draft"
CHECKED = "2026-12-15"
ACS = "https://researcher-resources.acs.org/publish/author_guidelines?coden="
PROFILES = {
    "macromolecules": {"url": ACS + "mamobx", "columns": {"single": (0, 240/72*25.4), "double": (300/72*25.4, 177.8)}, "targets": {"single": 82.55, "double": 177.8}},
    "acs-ami": {"url": ACS + "aamick", "columns": {"single": (0, 240/72*25.4), "double": (300/72*25.4, 177.8)}},
    "acs-macro-letters": {"url": ACS + "amclct", "columns": {"single": (0, 240/72*25.4), "double": (300/72*25.4, 177.8)}},
}
DPI = {"color": 300, "grayscale": 600, "bw-line": 1200}


def positive(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value) or value <= 0:
        raise ValueError("Expected positive finite number")
    return value


def preflight(fig, journal, column, *, stage, caption_lines=None, raster=None, artwork=None):
    """Inspect live Matplotlib figure and optional PNG/TIFF; no data transforms."""
    from matplotlib.text import Text
    from matplotlib.lines import Line2D
    from PIL import Image

    checks = []
    def add(rule, status, detail):
        checks.append(dict(rule=rule, status=status, detail=detail))

    width, height = (positive(float(v)*25.4) for v in fig.get_size_inches())
    profile = PROFILES.get(journal)
    if profile is None or stage != "manuscript" or column not in profile["columns"]:
        add("profile", "UNKNOWN", "Journal, stage or column not verified")
        return checks
    lo, hi = profile["columns"][column]
    add("column_width", "PASS" if lo <= width <= hi + 1e-8 else "FAIL", f"{width:.3f} mm; interval {lo:.3f}–{hi:.3f} mm")
    target = profile.get("targets", {}).get(column)
    if target is not None:
        add("checklist_width", "PASS" if abs(width-target) <= 0.1 else "FAIL", f"Target {target} mm; KPA tolerance 0.1 mm")
    if caption_lines is None:
        add("depth_with_caption", "UNKNOWN", "Caption line count unavailable")
    elif isinstance(caption_lines, bool) or not isinstance(caption_lines, int) or caption_lines < 0:
        raise ValueError("caption_lines must be a nonnegative integer")
    else:
        total = height/25.4*72 + 12*caption_lines
        add("depth_with_caption", "PASS" if total <= 660+1e-8 else "FAIL", f"{total:.2f} pt including estimated caption")
    fig.canvas.draw()
    texts = [t for t in fig.findobj(Text) if t.get_visible() and t.get_text() and (t.axes is None or t.axes.get_visible())]
    lines = [l for l in fig.findobj(Line2D) if l.get_visible() and l.get_linestyle() not in ("None", "none", "", " ") and (l.axes is None or l.axes.get_visible())]
    add("live_text_size", "FAIL" if any(t.get_fontsize()<4.5 for t in texts) else "PASS" if texts else "UNKNOWN", f"{len(texts)} visible text objects; minimum 4.5 pt")
    add("live_line_width", "FAIL" if any(l.get_linewidth()<0.5 for l in lines) else "PASS" if lines else "UNKNOWN", f"{len(lines)} visible Line2D objects; minimum 0.5 pt")
    if raster is not None:
        required = DPI.get(artwork)
        with Image.open(Path(raster)) as im:
            im.load()
            px, py = im.size
            fmt = im.format
            embedded = im.info.get("dpi")
            try:
                embedded = tuple(float(d) for d in embedded)
            except (TypeError, ValueError, OverflowError, ZeroDivisionError):
                embedded = None
        add("raster_format_scope", "PASS" if fmt in {"PNG", "TIFF"} else "UNKNOWN", f"Decoded format {fmt}; checker scope only, not journal acceptance")
        dx, dy = px*25.4/width, py*25.4/height
        if required is None:
            add("effective_dpi", "UNKNOWN", "Explicit artwork type required")
        else:
            ok = px >= width/25.4*required-1 and py >= height/25.4*required-1
            add("effective_dpi", "PASS" if ok else "FAIL", f"{dx:.2f} x {dy:.2f} dpi; target {required}; one pixel rounding allowance")
        if embedded and len(embedded)==2 and all(isinstance(d,(int,float)) and isfinite(d) and d>0 for d in embedded):
            wx, hy = px/embedded[0]*25.4, py/embedded[1]*25.4
            add("raster_physical_size", "PASS" if abs(wx-width)<=max(0.1,25.4/embedded[0]) and abs(hy-height)<=max(0.1,25.4/embedded[1]) else "FAIL", f"Metadata size {wx:.3f} x {hy:.3f} mm")
        else:
            add("raster_physical_size", "UNKNOWN", "Missing or invalid embedded DPI")
    else:
        add("export_artifact", "UNKNOWN", "No raster inspected; vector QA not implemented")
    add("manual_review", "UNKNOWN", "Font resolution, patches/collections, clipping, accessibility, embedded artwork and source-data integrity require additional checks")
    return checks
