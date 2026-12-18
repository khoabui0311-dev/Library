"""Independent ordered XY overlay seed for KPA (NumPy + Matplotlib)."""
from pathlib import Path
import numpy as np
import matplotlib as mpl
from matplotlib.figure import Figure
from matplotlib.backends.backend_agg import FigureCanvasAgg


def _numeric(v):
    """Real numbers only: Booleans, strings and complex values are refused, not coerced;
    None is kept as a NaN gap."""
    a = np.asarray(v)
    if isinstance(v, np.ndarray) and a.dtype.kind in 'iuf':
        return a.astype(float)
    if a.dtype.kind not in 'iufO' or not all(
            e is None or (isinstance(e, (int, float, np.integer, np.floating))
                          and not isinstance(e, (bool, np.bool_))) for e in np.asarray(v, dtype=object).ravel()):
        raise ValueError('Invalid series: x and y must be real numbers (not Boolean, text or complex)')
    return np.asarray(v, dtype=object).astype(float)


def overlay(series, *, xlabel, ylabel, output, dpi=600):
    """Preserve acquisition order and NaN gaps; no automatic normalization or aggregation.

    series: iterable of {'x': ..., 'y': ..., 'label': ...}. Axis labels must
    reflect the caller-confirmed units. No unit conversion is performed here.
    """
    if not xlabel or not ylabel:
        raise ValueError('Explicit axis labels required')
    out = Path(output)
    if out.suffix.lower() not in {'.png', '.svg', '.pdf', '.tiff', '.tif'}:
        raise ValueError('Unsupported export format')
    if not isinstance(dpi, int) or dpi <= 0:
        raise ValueError('DPI must be a positive integer')
    fig = Figure(figsize=(5, 3.6), layout='constrained')
    FigureCanvasAgg(fig)
    ax = fig.subplots()
    count = 0
    for s in series:
        x, y = _numeric(s['x']), _numeric(s['y'])
        if x.ndim != 1 or y.shape != x.shape or len(x) < 2 or np.isinf(x).any() or np.isinf(y).any():
            raise ValueError('Invalid series')
        ax.plot(x, y, label=s['label'])
        count += 1
    if not count:
        raise ValueError('No series')
    ax.set(xlabel=xlabel, ylabel=ylabel)
    ax.legend(frameon=False)
    with mpl.rc_context({'svg.fonttype': 'none', 'pdf.fonttype': 42}):
        fig.savefig(out, dpi=dpi)
    return out, fig, ax
