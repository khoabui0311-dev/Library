const Charts = (() => {
  'use strict';
  const NS = 'http://www.w3.org/2000/svg';
  let uid = 0;
  function el(tag, attrs, parent) {
    const e = document.createElementNS(NS, tag);
    if (attrs) for (const k in attrs) if (attrs[k] !== undefined && attrs[k] !== null) e.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(e);
    return e;
  }
  function niceTicks(lo, hi, count) {
    if (!Number.isFinite(lo) || !Number.isFinite(hi)) { lo = 0; hi = 1; }
    if (!(hi > lo)) { const d = Math.abs(lo) || 1; lo -= d * 0.5; hi += d * 0.5; }
    // a span below the floating-point resolution of the values cannot be ticked: widen it
    const res = Math.max(Math.abs(lo), Math.abs(hi)) * 1e-12;
    if (hi - lo < res) { const c = (hi + lo) / 2, d = res * 50 || 1e-12; lo = c - d; hi = c + d; }
    const raw = (hi - lo) / Math.max(1, count);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const r = raw / mag;
    const step = (r >= 7.5 ? 10 : r >= 3.5 ? 5 : r >= 1.5 ? 2 : 1) * mag;
    const a = Math.floor(lo / step + 1e-9) * step, b = Math.ceil(hi / step - 1e-9) * step;
    const ticks = [];
    const nT = Math.round((b - a) / step);
    for (let k = 0; k <= Math.min(nT, 200); k++) { const t = a + k * step; ticks.push(Math.abs(t) < step * 1e-9 ? 0 : t); }
    return { ticks, step, lo: a, hi: b };
  }
  const SUP = { '-': '⁻', 0: '⁰', 1: '¹', 2: '²', 3: '³', 4: '⁴', 5: '⁵', 6: '⁶', 7: '⁷', 8: '⁸', 9: '⁹' };
  function fmtTick(v, step) {
    if (v === 0) return '0';
    const av = Math.max(Math.abs(v), step);
    if (av < 1e-3 || av >= 1e5) {
      const e = Math.floor(Math.log10(step));
      const m = v / Math.pow(10, e);
      return `${+m.toFixed(1)}×10${String(e).split('').map(c => SUP[c]).join('')}`;
    }
    const d = Math.max(0, -Math.floor(Math.log10(step) + 1e-9));
    return v.toFixed(d).replace('-', '−');
  }
  function fmtNum(v, sig = 4) {
    if (!Number.isFinite(v)) return '–';
    if (v === 0) return '0';
    const a = Math.abs(v);
    if (a < 1e-3 || a >= 1e5) return v.toExponential(sig - 1).replace('-', '−');
    return (+v.toPrecision(sig)).toString().replace('-', '−');
  }
  /* log axes: data are passed as log10 values; ticks at decades (with 2 and 5 when the span is short) */
  function logTicks(lo, hi) {
    if (!(hi > lo)) { lo -= 0.5; hi += 0.5; }
    const span = hi - lo;
    const mult = span < 0.5 ? [1, 2, 3, 4, 5, 6, 7, 8, 9] : span < 1.2 ? [1, 2, 5] : span < 2.5 ? [1, 3] : [1];
    const all = [];
    for (let k = Math.floor(lo) - 1; k <= Math.ceil(hi) + 1; k++) for (const m of mult) all.push(k + Math.log10(m));
    const tlo = Math.max(...all.filter(t => t <= lo + 1e-9)), thi = Math.min(...all.filter(t => t >= hi - 1e-9));
    return { ticks: all.filter(t => t >= tlo - 1e-9 && t <= thi + 1e-9), lo: tlo, hi: thi, step: 1 };
  }
  function fmtLog(t) {
    const v = Math.pow(10, t);
    if (v >= 1e-3 && v < 1e5) return String(+v.toPrecision(3));
    const e = Math.floor(t + 1e-9), m = +(v / Math.pow(10, e)).toPrecision(3);
    return (m === 1 ? '' : m + '×') + '10' + String(e).split('').map(c => SUP[c]).join('');
  }
  function extent(arrays, pad = 0.05) {
    let lo = Infinity, hi = -Infinity;
    for (const a of arrays) for (const v of a) if (Number.isFinite(v)) { if (v < lo) lo = v; if (v > hi) hi = v; }
    if (!Number.isFinite(lo)) return [0, 1];
    const d = (hi - lo) || Math.abs(hi) || 1;
    return [lo - d * pad, hi + d * pad];
  }
  function pathFrom(pts, X, Y) {
    let d = '', pen = false;
    for (const [x, y] of pts) {
      if (!Number.isFinite(x) || !Number.isFinite(y)) { pen = false; continue; }
      d += (pen ? 'L' : 'M') + X(x).toFixed(1) + ' ' + Y(y).toFixed(1);
      pen = true;
    }
    return d;
  }

  /*
    cfg = { height, x:{domain,label}, y:{domain,label}, layers:[...], hover:[{x,y,html}],
            onClick(info), brush:{onBrush(x0,x1,additive)}, aria }
    Zoom (every chart): drag a zone with the left button to zoom into it; right-click (or the “Full scale” button) goes back.
    The zoom is kept on the host across redraws while the axes stay the same. With a brush, Shift + drag selects an x range
    (Shift + Alt + drag adds to the selection).
    x.cats: category names placed at x = 1, 2, 3…
    layer types: line {points,color,width,dash,opacity}, area {points,color,opacity},
                 dots {points:[{x,y,filled,color,r,key}]}, vline {x,label}, hline {y,label}, band {x0,x1}
  */
  function draw(host, cfg) {
    host._cfg = cfg;
    const W = Math.max(260, Math.floor(host.clientWidth || 600));
    const H = cfg.height || 300;
    host.innerHTML = '';
    host.style.position = 'relative';
    const id = 'c' + (++uid);
    const zsig = `${cfg.x.label}|${cfg.y.label}|${!!cfg.x.log}|${!!cfg.y.log}`;
    if (host._zoom && host._zoom.sig !== zsig) host._zoom = null;
    // a zoom that no longer overlaps the data (new data on the same axes) is dropped
    const apart = (z, d) => !(Math.min(z[1], d[1]) > Math.max(z[0], d[0]));
    if (host._zoom && (apart(host._zoom.x, cfg.x.domain) || apart(host._zoom.y, cfg.y.domain))) host._zoom = null;
    const Z = host._zoom, xd = Z ? Z.x : cfg.x.domain, yd = Z ? Z.y : cfg.y.domain;
    const nx = Math.max(3, Math.round(W / 105)), ny = Math.max(3, Math.round(H / 58));
    /* log axis: decades (with 2, 5… on short spans); a very narrow zoom falls back to evenly spaced ticks of log10 */
    const logT = (d, n) => { const t = logTicks(d[0], d[1]); return Z && t.ticks.filter(v => v >= d[0] && v <= d[1]).length < 2 ? niceTicks(d[0], d[1], n) : t; };
    // categories on x: one tick per category at 1, 2, 3… with its name
    const xt = cfg.x.cats ? { ticks: cfg.x.cats.map((_, i) => i + 1), step: 1, lo: xd[0], hi: xd[1] } : cfg.x.log ? logT(xd, nx) : niceTicks(xd[0], xd[1], nx);
    const yt = cfg.y.log ? logT(yd, ny) : niceTicks(yd[0], yd[1], ny);
    const cut = v => (String(v).length > 16 ? String(v).slice(0, 15) + '…' : String(v));
    const xf = t => (cfg.x.cats ? cut(cfg.x.cats[Math.round(t) - 1] ?? '') : cfg.x.log ? fmtLog(t) : fmtTick(t, xt.step)), yf = t => (cfg.y.log ? fmtLog(t) : fmtTick(t, yt.step));
    const x0 = Z || cfg.x.tight || cfg.x.cats ? xd[0] : xt.lo, x1 = Z || cfg.x.tight || cfg.x.cats ? xd[1] : xt.hi;
    const y0 = Z ? yd[0] : yt.lo, y1 = Z ? yd[1] : yt.hi;
    const inside = (t, a, b) => t >= a - Math.abs(b - a) * 1e-9 && t <= b + Math.abs(b - a) * 1e-9;
    const yTicks = yt.ticks.filter(t => inside(t, y0, y1));
    const yLabels = yTicks.map(yf);
    const ml = Math.max(cfg.marginLeft || 0, 30 + 6.6 * Math.max(1, ...yLabels.map(s => s.length)));   // marginLeft lines up stacked charts
    const m = { l: ml, r: cfg.marginRight || 16, t: 12, b: 42 };
    const iw = W - m.l - m.r, ih = H - m.t - m.b;
    const X = v => m.l + (v - x0) / (x1 - x0) * iw;
    const Y = v => m.t + (1 - (v - y0) / (y1 - y0)) * ih;
    const Xinv = px => x0 + (px - m.l) / iw * (x1 - x0);
    const Yinv = py => y0 + (1 - (py - m.t) / ih) * (y1 - y0);
    host._scale = { X, Y, W, H };
    const svg = el('svg', { viewBox: `0 0 ${W} ${H}`, width: W, height: H, class: 'chart-svg', role: 'img', 'aria-label': cfg.aria || '' }, host);
    const defs = el('defs', null, svg);
    const cp = el('clipPath', { id: id + 'clip' }, defs);
    el('rect', { x: m.l, y: m.t - 3, width: iw, height: ih + 6 }, cp);
    const gGrid = el('g', { class: 'grid' }, svg);
    for (const t of yTicks) {
      const y = Y(t);
      el('line', { x1: m.l, x2: m.l + iw, y1: y, y2: y, class: t === 0 && y0 < 0 && y1 > 0 ? 'zero' : 'gl' }, gGrid);
      const tx = el('text', { x: m.l - 8, y: y + 3.5, 'text-anchor': 'end', class: 'tick' }, gGrid);
      tx.textContent = yf(t);
    }
    for (const t of xt.ticks) {
      if (!inside(t, x0, x1)) continue;
      const x = X(t);
      el('line', { x1: x, x2: x, y1: m.t, y2: m.t + ih, class: 'gl' }, gGrid);
      const tx = el('text', { x, y: m.t + ih + 16, 'text-anchor': 'middle', class: 'tick' }, gGrid);
      tx.textContent = xf(t);
    }
    el('line', { x1: m.l, x2: m.l + iw, y1: m.t + ih, y2: m.t + ih, class: 'axis' }, gGrid);
    el('line', { x1: m.l, x2: m.l, y1: m.t, y2: m.t + ih, class: 'axis' }, gGrid);
    const xl = el('text', { x: m.l + iw / 2, y: H - 6, 'text-anchor': 'middle', class: 'axis-label' }, svg);
    xl.innerHTML = cfg.x.label || '';
    const yl = el('text', { x: 0, y: 0, transform: `translate(13 ${m.t + ih / 2}) rotate(-90)`, 'text-anchor': 'middle', class: 'axis-label' }, svg);
    yl.innerHTML = cfg.y.label || '';

    const plot = el('g', { 'clip-path': `url(#${id}clip)` }, svg);
    for (const L of cfg.layers || []) {
      if (L.type === 'band') {
        el('rect', { x: X(L.x0), y: m.t, width: Math.max(0, X(L.x1) - X(L.x0)), height: ih, class: 'band' }, plot);
      } else if (L.type === 'area') {
        const d = pathFrom(L.points, X, Y);
        if (d) el('path', { d: d + 'Z', style: `fill:${L.color};fill-opacity:${L.opacity ?? 0.14};stroke:none` }, plot);
      } else if (L.type === 'line') {
        const d = pathFrom(L.points, X, Y);
        if (d) el('path', { d, style: `fill:none;stroke:${L.color};stroke-width:${L.width ?? 2};stroke-opacity:${L.opacity ?? 1};stroke-linejoin:round;stroke-linecap:round${L.dash ? ';stroke-dasharray:' + L.dash : ''}` }, plot);
      } else if (L.type === 'vline') {
        el('line', { x1: X(L.x), x2: X(L.x), y1: m.t, y2: m.t + ih, class: L.cls || 'ref' }, plot);
        if (L.label) { const t = el('text', { x: X(L.x) + 4, y: m.t + 11, class: 'ref-label' }, plot); t.textContent = L.label; }
      } else if (L.type === 'hline') {
        el('line', { x1: m.l, x2: m.l + iw, y1: Y(L.y), y2: Y(L.y), class: L.cls || 'ref' }, plot);
        if (L.label) { const t = el('text', { x: m.l + iw - 4, y: Y(L.y) - 4, 'text-anchor': 'end', class: 'ref-label' }, plot); t.textContent = L.label; }
      } else if (L.type === 'text') {
        const t = el('text', { x: X(L.x) + (L.dx || 0), y: Y(L.y) + (L.dy || 0), 'text-anchor': L.anchor || 'start', class: 'ref-label' }, plot);
        t.textContent = L.text;
      } else if (L.type === 'dots') {
        for (const p of L.points) {
          if (!Number.isFinite(p.x) || !Number.isFinite(p.y)) continue;
          el('circle', {
            cx: X(p.x), cy: Y(p.y), r: p.r || 5,
            style: p.filled ? `fill:${p.color};stroke:var(--chart-bg);stroke-width:2` : `fill:var(--chart-bg);stroke:${p.color};stroke-width:2`,
          }, plot);
        }
      }
    }
    // interaction layer
    const marker = el('circle', { r: 5, class: 'hover-dot', visibility: 'hidden' }, svg);
    const brushRect = el('rect', { y: m.t, height: ih, class: 'brush', visibility: 'hidden' }, svg);
    const zoomRect = el('rect', { class: 'zoom-box', visibility: 'hidden' }, svg);
    const overlay = el('rect', { x: m.l, y: m.t, width: iw, height: ih, class: 'overlay zoomable' }, svg);
    const tip = document.createElement('div');
    tip.className = 'tip';
    tip.hidden = true;
    host.appendChild(tip);
    const reset = () => { host._zoom = null; draw(host, cfg); };
    if (Z) {
      const btn = document.createElement('button');
      btn.type = 'button'; btn.className = 'zoom-reset'; btn.textContent = 'Full scale';
      btn.title = 'Back to the full scale (or right-click the plot)';
      btn.style.right = (m.r + 4) / W * 100 + '%';
      btn.addEventListener('click', reset);
      host.appendChild(btn);
    }
    svg.addEventListener('contextmenu', ev => { if (host._zoom) { ev.preventDefault(); reset(); } });
    const hp = (cfg.hover || []).filter(p => Number.isFinite(p.x) && Number.isFinite(p.y)).map(p => ({ ...p, px: X(p.x), py: Y(p.y) }))
      .filter(p => p.px >= m.l - 1 && p.px <= m.l + iw + 1 && p.py >= m.t - 1 && p.py <= m.t + ih + 1);
    const toLocal = ev => {
      const r = svg.getBoundingClientRect();
      return { x: (ev.clientX - r.left) * W / r.width, y: (ev.clientY - r.top) * H / r.height };
    };
    const nearest = (pt, maxD) => {
      let best = null, bd = maxD * maxD;
      for (const p of hp) {
        const dx = p.px - pt.x, dy = (p.py - pt.y) * (cfg.hoverX ? 0.15 : 1), d = dx * dx + dy * dy;
        if (d < bd) { bd = d; best = p; }
      }
      return best;
    };
    function showTip(p) {
      if (!p) { tip.hidden = true; marker.setAttribute('visibility', 'hidden'); return; }
      marker.setAttribute('cx', p.px); marker.setAttribute('cy', p.py);
      marker.setAttribute('visibility', 'visible');
      marker.style.fill = p.color || 'var(--ink)';
      tip.innerHTML = p.html;
      tip.hidden = false;
      const sx = host.clientWidth / W;
      let left = p.px * sx + 12, top = p.py * sx - 12;
      const tw = tip.offsetWidth, th = tip.offsetHeight;
      if (left + tw > host.clientWidth - 4) left = p.px * sx - tw - 12;
      if (top + th > H * sx) top = H * sx - th - 4;
      if (top < 0) top = 0;
      tip.style.left = left + 'px'; tip.style.top = top + 'px';
    }
    // the drag lives on the host: a redraw between press and release (an input losing focus) must not lose the click
    const cx = v => Math.max(m.l, Math.min(m.l + iw, v)), cy = v => Math.max(m.t, Math.min(m.t + ih, v));
    const hideBoxes = () => { brushRect.setAttribute('visibility', 'hidden'); zoomRect.setAttribute('visibility', 'hidden'); };
    overlay.addEventListener('pointermove', ev => {
      const pt = toLocal(ev), drag = host._drag;
      if (drag) {
        if (Math.abs(pt.x - drag.x) > 4 || Math.abs(pt.y - drag.y) > 4) drag.moved = true;
        if (!drag.moved) return;
        showTip(null);
        const a = cx(Math.min(drag.x, pt.x)), b = cx(Math.max(drag.x, pt.x));
        if (drag.sel) { brushRect.setAttribute('x', a); brushRect.setAttribute('width', b - a); brushRect.setAttribute('visibility', 'visible'); }
        else {
          const c = cy(Math.min(drag.y, pt.y)), d = cy(Math.max(drag.y, pt.y));
          zoomRect.setAttribute('x', a); zoomRect.setAttribute('width', b - a); zoomRect.setAttribute('y', c); zoomRect.setAttribute('height', d - c);
          zoomRect.setAttribute('visibility', 'visible');
        }
        return;
      }
      showTip(nearest(pt, cfg.hoverX ? 60 : 40));
    });
    overlay.addEventListener('pointerleave', () => { if (!host._drag) showTip(null); });
    overlay.addEventListener('pointerdown', ev => {
      if (ev.button !== 0) return;
      const pt = toLocal(ev);
      host._drag = { x: pt.x, y: pt.y, moved: false, sel: !!(cfg.brush && ev.shiftKey), add: ev.altKey };
      overlay.setPointerCapture(ev.pointerId);
      // released outside the chart after a redraw: forget the drag
      document.addEventListener('pointerup', () => setTimeout(() => { host._drag = null; hideBoxes(); }, 0), { once: true });
    });
    overlay.addEventListener('pointercancel', () => { host._drag = null; hideBoxes(); });
    overlay.addEventListener('pointerup', ev => {
      if (!host._drag) return;
      const pt = toLocal(ev), d = host._drag;
      host._drag = null;
      hideBoxes();
      if (!d.moved) { if (cfg.onClick) cfg.onClick({ x: Xinv(pt.x), y: Yinv(pt.y), px: pt.x, py: pt.y, nearest: nearest(pt, 16) }); return; }
      const a = cx(Math.min(d.x, pt.x)), b = cx(Math.max(d.x, pt.x));
      if (d.sel) { cfg.brush.onBrush(Xinv(a), Xinv(b), d.add || ev.altKey); return; }
      const c = cy(Math.min(d.y, pt.y)), e = cy(Math.max(d.y, pt.y));
      if (b - a < 6 || e - c < 6) return;                         // too small a zone: ignore
      const zx = [Xinv(a), Xinv(b)], zy = [Yinv(e), Yinv(c)];
      // stop at a zoom of about 10⁻⁹ of the full scale (floating-point resolution)
      const tiny = (z, d) => !(z[1] - z[0] > Math.max(Math.abs(d[1] - d[0]) * 1e-9, Math.max(Math.abs(z[0]), Math.abs(z[1])) * 1e-10));
      if (tiny(zx, cfg.x.domain) || tiny(zy, cfg.y.domain)) return;
      host._zoom = { sig: zsig, x: zx, y: zy };
      draw(host, cfg);
    });
    return { X, Y, W, H };
  }

  /* horizontal 100 % stacked bars: rows [{label, sub, parts:[{value, color, ink, name}], tip}] */
  function stackedBars(host, rows, opts = {}) {
    host.innerHTML = '';
    host.style.position = 'relative';
    const W = Math.max(260, Math.floor(host.clientWidth || 500));
    const rowH = 30, gap = 10, top = 6, labelW = opts.labelWidth || 92, right = 12;
    const H = top + rows.length * (rowH + gap) + 22;
    const svg = el('svg', { viewBox: `0 0 ${W} ${H}`, width: W, height: H, class: 'chart-svg', role: 'img', 'aria-label': opts.aria || '' }, host);
    const bw = W - labelW - right;
    const tip = document.createElement('div');
    tip.className = 'tip'; tip.hidden = true; host.appendChild(tip);
    for (const t of [0, 25, 50, 75, 100]) {
      const x = labelW + bw * t / 100;
      el('line', { x1: x, x2: x, y1: top - 2, y2: H - 20, class: t === 0 ? 'axis' : 'gl' }, svg);
      const tx = el('text', { x, y: H - 6, 'text-anchor': 'middle', class: 'tick' }, svg);
      tx.textContent = t + '%';
    }
    rows.forEach((r, i) => {
      const y = top + i * (rowH + gap);
      const lt = el('text', { x: labelW - 10, y: y + rowH / 2 + (r.sub ? -1 : 4), 'text-anchor': 'end', class: 'bar-label' }, svg);
      lt.textContent = r.label;
      if (r.sub) { const st = el('text', { x: labelW - 10, y: y + rowH / 2 + 11, 'text-anchor': 'end', class: 'bar-sub' }, svg); st.textContent = r.sub; }
      let acc = 0;
      const total = r.parts.reduce((a, p) => a + Math.max(0, p.value), 0) || 1;
      const scale = Math.max(100, total);
      r.parts.forEach((p, k) => {
        const v = Math.max(0, p.value);
        const x = labelW + bw * acc / scale + (k > 0 ? 2 : 0);
        const w = Math.max(0, bw * v / scale - (k > 0 ? 2 : 0));
        acc += v;
        if (w <= 0) return;
        const g = el('g', { class: 'bar-seg' }, svg);
        const last = k === r.parts.length - 1;
        const rr = Math.min(4, w / 2);
        const d = last
          ? `M${x} ${y}H${x + w - rr}Q${x + w} ${y} ${x + w} ${y + rr}V${y + rowH - rr}Q${x + w} ${y + rowH} ${x + w - rr} ${y + rowH}H${x}Z`
          : `M${x} ${y}H${x + w}V${y + rowH}H${x}Z`;
        el('path', { d, style: `fill:${p.color}` }, g);
        const txt = p.text ?? `${p.value.toFixed(0)}%`;
        if (w > txt.length * 7.2 + 14) {
          const t = el('text', { x: x + 8, y: y + rowH / 2 + 4, class: 'seg-label', style: `fill:${p.ink}` }, g);
          t.textContent = txt;
        }
        g.addEventListener('pointermove', ev => {
          tip.innerHTML = r.tip;
          tip.hidden = false;
          const hr = host.getBoundingClientRect();
          let left = ev.clientX - hr.left + 12;
          if (left + tip.offsetWidth > host.clientWidth) left = ev.clientX - hr.left - tip.offsetWidth - 12;
          tip.style.left = left + 'px';
          tip.style.top = (ev.clientY - hr.top - 10) + 'px';
        });
        g.addEventListener('pointerleave', () => { tip.hidden = true; });
      });
    });
  }
  return { draw, stackedBars, extent, fmtNum, niceTicks };
})();
export { Charts };
