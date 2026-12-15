"""Experimental Agg preview packet. No fitting or scientific data processing."""
import base64
import io
import math
from PIL import Image
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.transforms import Bbox

VERSION = '0.1.0-draft'


def preview(fig, graph_id, revision, panels, objects=(), crop=None):
    """panels: [(panel_id, ax, ax2_or_None)]; objects: [(id, panel_id, kind, artist, priority)].
    crop: optional integer (left, top, right, bottom) in full PNG pixel space.
    Caller owns figure and stable IDs; do not share figure across concurrent renders.
    """
    if not isinstance(graph_id, str) or not graph_id or type(revision) is not int or revision < 0:
        raise ValueError('Invalid graph identity')
    old = fig.canvas
    canvas = FigureCanvasAgg(fig)
    try:
        canvas.draw()
        renderer = canvas.get_renderer()
        image = Image.fromarray(__import__('numpy').asarray(canvas.buffer_rgba()).copy())
        w, h = image.size
        crop = (0, 0, w, h) if crop is None else tuple(crop)
        if len(crop) != 4 or any(type(v) is not int for v in crop):
            raise ValueError('Crop must contain four integer pixels')
        l, t, r, b = crop
        if not (0 <= l < r <= w and 0 <= t < b <= h):
            raise ValueError('Crop outside canvas')
        hits, axes, ids, panel_ids = [], [], set(), set()

        def box(ext):
            return [float(ext.x0-l), float(h-ext.y1-t), float(ext.x1-l), float(h-ext.y0-t)]

        def add(key, panel, kind, ext, priority):
            if key in ids:
                raise ValueError('Duplicate hit ID: '+key)
            ids.add(key)
            if ext is None:
                return
            x0,y0,x1,y1 = box(ext)
            if not all(map(math.isfinite, (x0,y0,x1,y1))):
                return
            clipped = [max(0,x0),max(0,y0),min(r-l,x1),min(b-t,y1)]
            if clipped[2]>clipped[0] and clipped[3]>clipped[1]:
                hits.append(dict(id=key,panel_id=panel,kind=kind,box=clipped,priority=priority))

        def axis_spec(axis, limits):
            scale = axis.get_scale()
            if scale not in ('linear','log'):
                raise ValueError('Unsupported axis scale: '+scale)
            return dict(min=float(limits[0]),max=float(limits[1]),scale=scale)

        def axis_hits(pid, key, axis):
            if not axis.get_visible():
                return
            labels = [a.get_window_extent(renderer) for a in axis.get_ticklabels() if a.get_visible() and a.get_text()]
            add(pid+':'+key+':ticks',pid,key+'axis',Bbox.union(labels) if labels else None,2)
            a = axis.label
            add(pid+':'+key+':label',pid,key+'label',a.get_window_extent(renderer) if a.get_visible() and a.get_text() else None,4)

        for pid, ax, ax2 in panels:
            if not isinstance(pid,str) or not pid or pid in panel_ids or ax.figure is not fig or (ax2 is not None and ax2.figure is not fig):
                raise ValueError('Invalid panel registration')
            panel_ids.add(pid)
            if ax.name != 'rectilinear' or (ax2 is not None and ax2.name != 'rectilinear'):
                raise ValueError('Only rectilinear axes supported')
            ext = ax.get_window_extent(renderer)
            meta = dict(id=pid,box=box(ext),x=axis_spec(ax.xaxis,ax.get_xlim()),y=axis_spec(ax.yaxis,ax.get_ylim()))
            if ax2 is not None:
                if not ax.get_shared_x_axes().joined(ax,ax2) or not all(abs(a-b)<1e-6 for a,b in zip(ext.bounds,ax2.get_window_extent(renderer).bounds)):
                    raise ValueError('Expected coincident shared-X twin axes')
                meta['y2'] = axis_spec(ax2.yaxis,ax2.get_ylim())
            axes.append(meta)
            add(pid+':plot',pid,'plot',ext,1)
            axis_hits(pid,'x',ax.xaxis); axis_hits(pid,'y',ax.yaxis)
            if ax2 is not None: axis_hits(pid,'y2',ax2.yaxis)
            title = ax.title
            add(pid+':title',pid,'title',title.get_window_extent(renderer) if title.get_visible() and title.get_text() else None,4)
        for key,pid,kind,artist,priority in objects:
            if not isinstance(key,str) or not key or pid not in panel_ids or artist.figure is not fig or not math.isfinite(priority):
                raise ValueError('Invalid artist registration')
            add(key,pid,kind,artist.get_window_extent(renderer) if artist.get_visible() else None,priority)
        buf = io.BytesIO()
        image.crop(crop).save(buf,format='PNG')
        return dict(version=VERSION,graph_id=graph_id,revision=revision,width=r-l,height=b-t,crop=list(crop),png=base64.b64encode(buf.getvalue()).decode('ascii'),axes=axes,hits=hits)
    finally:
        fig.set_canvas(old)
