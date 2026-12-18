"""plotlib.py - dependency-free chart generation (SVG) for the DADA skill.

Generates charts as standalone SVG (viewable in any browser, embeddable in
reports) using only the Python standard library. If matplotlib is available,
the wrapper plot.py can optionally emit PNG too; SVG is always produced so the
skill never fails on a missing plotting package.

Chart selection is rule-based (see references/chart-selection.md):
  - group comparison of a numeric outcome  -> box plot + mean markers
  - relationship of two numeric variables  -> scatter plot + OLS line
  - distribution of one numeric variable   -> histogram
  - categorical frequency                  -> bar chart

Every chart embeds a provenance caption (source columns, n, cleaning rule).

Author: DADA skill (agent-6aefb2fd)
"""

from __future__ import annotations

import html
import math

import statlib as S


def _svg_wrap(w, h, title, caption, body):
    title = html.escape(str(title))
    caption = html.escape(str(caption))
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" font-family="Arial, sans-serif">
<rect width="100%" height="100%" fill="#ffffff"/>
<text x="{w/2}" y="28" text-anchor="middle" font-size="18" font-weight="bold" fill="#1a1a1a">{title}</text>
{body}
<text x="16" y="{h-12}" font-size="11" fill="#555">{caption}</text>
</svg>
'''


def _axes(x0, y0, w, h, xlabel, ylabel, xmin, xmax, ymin, ymax):
    parts = []
    parts.append(f'<line x1="{x0}" y1="{y0+h}" x2="{x0+w}" y2="{y0+h}" stroke="#333"/>')
    parts.append(f'<line x1="{x0}" y1="{y0}" x2="{x0}" y2="{y0+h}" stroke="#333"/>')
    parts.append(f'<text x="{x0+w/2}" y="{y0+h+34}" text-anchor="middle" font-size="12">{html.escape(str(xlabel))}</text>')
    parts.append(f'<text x="{x0-38}" y="{y0+h/2}" text-anchor="middle" font-size="12" transform="rotate(-90 {x0-38} {y0+h/2})">{html.escape(str(ylabel))}</text>')
    for i in range(5):
        yv = ymin + (ymax - ymin) * i / 4
        yy = y0 + h - h * i / 4
        parts.append(f'<line x1="{x0-4}" y1="{yy:.1f}" x2="{x0+w}" y2="{yy:.1f}" stroke="#eee"/>')
        parts.append(f'<text x="{x0-8}" y="{yy+4:.1f}" text-anchor="end" font-size="10" fill="#666">{yv:.3g}</text>')
    return "\n".join(parts)


def histogram(values, title="Distribution", xlabel="value", bins=12, color="#4C78A8", caption=""):
    xs = S._clean(values)
    if not xs:
        return _svg_wrap(640, 360, title, "no valid values", "<text x='320' y='180' text-anchor='middle' fill='#c00'>No valid numeric values</text>")
    lo, hi = min(xs), max(xs)
    if lo == hi:
        hi = lo + 1
    width = (hi - lo) / bins
    counts = [0] * bins
    for x in xs:
        idx = min(bins - 1, int((x - lo) / width))
        counts[idx] += 1
    x0, y0, W, H = 70, 60, 520, 240
    mx = max(counts) or 1
    body = [_axes(x0, y0, W, H, xlabel, "count", lo, hi, 0, mx)]
    for i, c in enumerate(counts):
        bx = x0 + W * i / bins
        bw = W / bins - 2
        bh = H * c / mx
        body.append(f'<rect x="{bx:.1f}" y="{y0+H-bh:.1f}" width="{bw:.1f}" height="{bh:.1f}" fill="{color}"/>')
    return _svg_wrap(640, 360, title, caption, "\n".join(body))


def scatter(xs, ys, title="Relationship", xlabel="x", ylabel="y", fit=True, color="#4C78A8", caption=""):
    pairs = [(S.num(a), S.num(b)) for a, b in zip(xs, ys)]
    pairs = [(a, b) for a, b in pairs if a is not None and b is not None]
    x0, y0, W, H = 70, 60, 520, 240
    if not pairs:
        return _svg_wrap(640, 360, title, "no valid pairs", "<text x='320' y='180' text-anchor='middle' fill='#c00'>No valid pairs</text>")
    xmin = min(a for a, _ in pairs); xmax = max(a for a, _ in pairs)
    ymin = min(b for _, b in pairs); ymax = max(b for _, b in pairs)
    if xmin == xmax: xmax = xmin + 1
    if ymin == ymax: ymax = ymin + 1
    body = [_axes(x0, y0, W, H, xlabel, ylabel, xmin, xmax, ymin, ymax)]
    if fit:
        reg = S.linear_regression([a for a, _ in pairs], [b for _, b in pairs])
        if reg.get("available"):
            xa, xb = xmin, xmax
            ya = reg["intercept"] + reg["slope"] * xa
            yb = reg["intercept"] + reg["slope"] * xb
            body.append(f'<line x1="{x0:.1f}" y1="{y0+H-H*(ya-ymin)/(ymax-ymin):.1f}" x2="{x0+W:.1f}" y2="{y0+H-H*(yb-ymin)/(ymax-ymin):.1f}" stroke="#e45756" stroke-width="2" stroke-dasharray="6,4"/>')
    for a, b in pairs:
        px = x0 + W * (a - xmin) / (xmax - xmin)
        py = y0 + H - H * (b - ymin) / (ymax - ymin)
        body.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="3.5" fill="{color}" opacity="0.75"/>')
    return _svg_wrap(640, 360, title, caption, "\n".join(body))


def boxplot(groups, title="Group comparison", ylabel="value", colors=None, caption=""):
    """groups: dict[label] -> list of values."""
    x0, y0, W, H = 70, 60, 520, 240
    clean = {k: S._clean(v) for k, v in groups.items()}
    clean = {k: v for k, v in clean.items() if v}
    if not clean:
        return _svg_wrap(640, 360, title, "no valid groups", "<text x='320' y='180' text-anchor='middle' fill='#c00'>No valid values</text>")
    allv = [x for v in clean.values() for x in v]
    ymin, ymax = min(allv), max(allv)
    if ymin == ymax: ymax = ymin + 1
    palette = colors or ["#4C78A8", "#F58518", "#54A24B", "#E45756", "#72B7B2"]
    body = [_axes(x0, y0, W, H, "group", ylabel, 0, len(clean), ymin, ymax)]
    n = len(clean)
    for gi, (name, vals) in enumerate(clean.items()):
        cx = x0 + W * (gi + 0.5) / n
        bw = min(60, W / n * 0.6)
        q1, med, q3 = S.quantile(vals, 0.25), S.median(vals), S.quantile(vals, 0.75)
        lo, hi = min(vals), max(vals)
        col = palette[gi % len(palette)]
        def yy(v): return y0 + H - H * (v - ymin) / (ymax - ymin)
        body.append(f'<line x1="{cx:.1f}" y1="{yy(lo):.1f}" x2="{cx:.1f}" y2="{yy(hi):.1f}" stroke="#333"/>')
        body.append(f'<rect x="{cx-bw/2:.1f}" y="{yy(q3):.1f}" width="{bw:.1f}" height="{max(1,yy(q1)-yy(q3)):.1f}" fill="{col}" opacity="0.6" stroke="#333"/>')
        body.append(f'<line x1="{cx-bw/2:.1f}" y1="{yy(med):.1f}" x2="{cx+bw/2:.1f}" y2="{yy(med):.1f}" stroke="#111" stroke-width="2"/>')
        body.append(f'<circle cx="{cx:.1f}" cy="{yy(S.mean(vals)):.1f}" r="3" fill="#fff" stroke="#111"/>')
        body.append(f'<text x="{cx:.1f}" y="{y0+H+18:.1f}" text-anchor="middle" font-size="11">{html.escape(str(name))}</text>')
    body.append('<text x="560" y="40" font-size="10" fill="#666">line=median, dot=mean</text>')
    return _svg_wrap(640, 360, title, caption, "\n".join(body))


def bar_chart(labels, values, title="Frequency", xlabel="category", ylabel="count", color="#4C78A8", caption=""):
    x0, y0, W, H = 70, 60, 520, 240
    if not labels:
        return _svg_wrap(640, 360, title, "no categories", "<text x='320' y='180' text-anchor='middle' fill='#c00'>No data</text>")
    mx = max(values) if values else 1
    if mx == 0:
        mx = 1
    body = [_axes(x0, y0, W, H, xlabel, ylabel, 0, len(labels), 0, mx)]
    n = len(labels)
    for i, (lab, val) in enumerate(zip(labels, values)):
        bx = x0 + W * (i + 0.1) / n
        bw = W / n * 0.8
        bh = H * val / mx
        body.append(f'<rect x="{bx:.1f}" y="{y0+H-bh:.1f}" width="{bw:.1f}" height="{bh:.1f}" fill="{color}"/>')
        body.append(f'<text x="{bx+bw/2:.1f}" y="{y0+H-bh-4:.1f}" text-anchor="middle" font-size="10">{val:g}</text>')
        body.append(f'<text x="{bx+bw/2:.1f}" y="{y0+H+16:.1f}" text-anchor="middle" font-size="10" transform="rotate(20 {bx+bw/2:.1f} {y0+H+16:.1f})">{html.escape(str(lab))}</text>')
    return _svg_wrap(640, 360, title, caption, "\n".join(body))
