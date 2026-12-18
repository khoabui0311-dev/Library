"""Experimental publication layout/export helpers; no scientific calculations."""
from contextlib import contextmanager
from math import isfinite
from pathlib import Path


def size_inches(width_mm, height_mm):
    if not all(isfinite(x) and x > 0 for x in (width_mm, height_mm)):
        raise ValueError("Figure dimensions must be finite and positive")
    return width_mm / 25.4, height_mm / 25.4


def validate_mosaic(rows):
    if not rows or not rows[0] or any(len(r) != len(rows[0]) for r in rows):
        raise ValueError("Mosaic must be rectangular")
    positions = {}
    for i, row in enumerate(rows):
        for j, key in enumerate(row):
            if not isinstance(key, str) or not key:
                raise ValueError("Panel IDs must be nonempty strings")
            if key != ".":
                positions.setdefault(key, []).append((i, j))
    if not positions:
        raise ValueError("Mosaic has no panels")
    for key, cells in positions.items():
        ii, jj = zip(*cells)
        if len(cells) != (max(ii)-min(ii)+1)*(max(jj)-min(jj)+1):
            raise ValueError(f"Panel {key} must occupy a rectangle")
    return list(positions)


@contextmanager
def publication_style(font_pt=8):
    import matplotlib as mpl
    if not isfinite(font_pt) or font_pt <= 0:
        raise ValueError("Invalid font size")
    with mpl.rc_context({"font.size": font_pt, "axes.labelsize": font_pt,
                         "xtick.labelsize": font_pt, "ytick.labelsize": font_pt,
                         "legend.fontsize": font_pt, "font.family": "sans-serif",
                         "pdf.fonttype": 42, "svg.fonttype": "none",
                         "text.usetex": False, "savefig.bbox": None}):
        yield


def create_mosaic(rows, width_mm, height_mm, **kwargs):
    import matplotlib.pyplot as plt
    validate_mosaic(rows)
    return plt.subplot_mosaic(rows, figsize=size_inches(width_mm, height_mm),
                              empty_sentinel=".", layout="constrained", **kwargs)


def save_exact(fig, path, width_mm, height_mm, dpi=300, *, close=False):
    """Export full canvas, not a tight crop. Reject size mismatch instead of resizing.

    pyplot keeps every figure made by create_mosaic open until it is closed.
    Pass close=True (or call plt.close(fig) yourself) when exporting in a loop.
    """
    import matplotlib as mpl
    target = size_inches(width_mm, height_mm)
    if any(abs(a-b) > 1e-8 for a, b in zip(fig.get_size_inches(), target)):
        raise ValueError("Figure size differs from requested physical size")
    if not isfinite(dpi) or dpi <= 0:
        raise ValueError("Invalid DPI")
    path = Path(path)
    if path.suffix.lower() not in {".png", ".tif", ".tiff", ".pdf", ".svg"}:
        raise ValueError("Unsupported export format")
    with mpl.rc_context({"savefig.bbox": None, "pdf.fonttype": 42,
                         "svg.fonttype": "none"}):
        fig.savefig(path, dpi=dpi, bbox_inches=None)
    if close:
        import matplotlib.pyplot as plt
        plt.close(fig)
    return path
