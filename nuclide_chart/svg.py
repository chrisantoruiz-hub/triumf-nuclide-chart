"""Vector SVG of the chart: one <rect> per box and real <text>, sized in mm so it
prints at any scale. Nothing is rasterised."""
from __future__ import annotations

import datetime as _dt
import json
import math
from xml.sax.saxutils import escape

from . import chart as ch
from . import measurements as ms
from . import branding as br
from . import nndc_colors as nc
from . import pubs as pb

DEFAULT_STYLE = {
    "box_mm": 10.0,            # box edge length on paper
    "line_width": 0.03,        # box outline, fraction of the box edge
    "line_color": "#5a5a5a",
    "label_font": 0.26,        # nuclide label height, fraction of the box edge
    "detail_font": 0.085,      # detail lines
    "axis_font": 0.45,         # element symbols and N numbers
    "font_family": "Helvetica, Arial, sans-serif",
    "detail": 2,               # 0 colour only, 1 + label, 2 + J^pi, T1/2, decays, mass
    "max_decay_lines": 3,
    "mass_decimals": 6,
    "show_axes": True,
    "show_legend": True,
    "overlay": True,
    "overlay_fade": 0.55,      # unmeasured boxes are blended this far toward white
    "overlay_outline": 0.07,   # outline of measured boxes, fraction of the box edge
    "overlay_outline_color": "#000000",
    "overlay_colors": {k: c for k, _, c in ms.TYPES},
    "overlay_types": list(ms.TYPE_KEYS),   # study types drawn as stripes (and listed)
    "show_shells": True,       # double lines along the magic-number rows and columns
    "shell_width": 0.08,       # their line width, fraction of the box edge
    "shell_color": "#000000",
    "refereed_only": False,    # only studies (and papers) in refereed journals
    "show_pubs": False,        # publications legend in the chart's empty space
    "pubs_font": 0.6,          # its text height, fraction of the box edge (when not fitted)
    "pubs_fit": True,          # largest text that fits the chart's two empty triangles
    "show_branding": True,     # logo top left, tagline bottom right (if branding/*.png exist)
    "logo_width": 24.0,        # in boxes
    "tagline_width": 14.0,     # in boxes
    "include_estimated": True,
    "title": "",
}


def _blend(hex_color: str, f: float) -> str:
    if f <= 0:
        return hex_color
    rgb = [int(hex_color[i:i + 2], 16) for i in (1, 3, 5)]
    # math.floor(x + 0.5) = JS Math.round, as app.js `blend` uses; Python's
    # round() rounds halves to even and differed by 1 (critic EXP-0009 m2).
    return "#%02x%02x%02x" % tuple(math.floor(c + (255 - c) * f + 0.5) for c in rgb)


def _f(x: float) -> str:
    return f"{x:.3f}".rstrip("0").rstrip(".")


def render(nucs: dict, mode: str, style: dict | None = None, region: dict | None = None,
           stripes: dict | None = None, vmin=None, vmax=None, provenance: dict | None = None,
           rows: list | None = None, branding: dict | None = None) -> str:
    """``rows`` (validated measurement rows) are only needed for the publications legend;
    ``branding`` is branding.available() (None or {} draws no logo or tagline)."""
    st = {**DEFAULT_STYLE, **(style or {})}
    st["overlay_colors"] = {**DEFAULT_STYLE["overlay_colors"], **(st.get("overlay_colors") or {})}
    enabled = enabled_types(st)
    if st["refereed_only"] and rows is not None:
        rows = ms.refereed_rows(rows)
        stripes = ms.stripes(rows, {n.el: n.Z for n in nucs.values() if n.Z > 0})
    stripes = filter_stripes(stripes or {}, enabled)
    sel = [n for n in nucs.values() if ch.in_region(n, region)]
    if not sel:
        raise ValueError("no nuclides in the selected region")
    cols, legend = ch.colours(nucs, mode, region, vmin, vmax, st["include_estimated"])
    s = float(st["box_mm"])
    zmin, zmax = min(n.Z for n in sel), max(n.Z for n in sel)
    nmin, nmax = min(n.N for n in sel), max(n.N for n in sel)
    ax = 2.0 if st["show_axes"] else 0.5            # margin in boxes for labels
    width = (nmax - nmin + 1 + ax + 0.5) * s
    chart_h = (zmax - zmin + 1 + ax + 0.5) * s
    overlay_on = st["overlay"] and bool(stripes)
    deco = pb.decorations(nucs, rows or [], region, st, branding or {})
    pl = deco["pubs"]
    if pl and pl["xmax"] is not None:
        width = max(width, (pl["xmax"] - nmin + ax + 0.5) * s)
    for b in deco["brand"]:
        width = max(width, (b["x"] + b["w"] - nmin + ax + 0.5) * s)
    leg_h = _legend_height(legend, overlay_on, s, width, enabled) if st["show_legend"] else 0.0
    title_h = 1.2 * s if st["title"] else 0.0
    height = title_h + chart_h + leg_h

    def X(N):
        return (N - nmin + ax) * s

    def Y(Z):
        return title_h + (zmax - Z + 0.5) * s

    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{_f(width)}mm" height="{_f(height)}mm" '
           f'viewBox="0 0 {_f(width)} {_f(height)}" font-family="{escape(st["font_family"])}">']
    meta = {"generator": "nuclide-chart", "created_utc": _dt.datetime.now(_dt.timezone.utc)
            .isoformat(timespec="seconds"), "mode": mode, "region": region, "vmin": vmin, "vmax": vmax,
            "style": st, "data": provenance}
    out.append("<metadata>" + escape(json.dumps(meta, default=str)) + "</metadata>")
    out.append(f'<rect x="0" y="0" width="{_f(width)}" height="{_f(height)}" fill="#ffffff"/>')
    if st["title"]:
        out.append(f'<text x="{_f(ax * s)}" y="{_f(0.85 * s)}" font-size="{_f(0.7 * s)}">'
                   f'{escape(st["title"])}</text>')

    lw = st["line_width"] * s
    out.append(f'<g id="boxes" stroke="{st["line_color"]}" stroke-width="{_f(lw)}">')
    texts = []
    for n in sorted(sel, key=lambda n: (n.Z, n.N)):
        x, y = X(n.N), Y(n.Z)
        base = cols[(n.Z, n.N)]
        types = stripes.get((n.Z, n.N)) if overlay_on else None
        tag = f'{n.A}{n.el if n.Z else "n"}'
        if types:
            h = s / len(types)
            out.append(f'<g id="n{n.A}_{n.Z}" data-nuclide="{tag}" data-studies="{" ".join(types)}">')
            for i, t in enumerate(types):
                out.append(f'<rect x="{_f(x)}" y="{_f(y + i * h)}" width="{_f(s)}" height="{_f(h)}" '
                           f'fill="{st["overlay_colors"][t]}" stroke="none"/>')
            ow = st["overlay_outline"] * s
            out.append(f'<rect x="{_f(x + ow / 2)}" y="{_f(y + ow / 2)}" width="{_f(s - ow)}" '
                       f'height="{_f(s - ow)}" fill="none" stroke="{st["overlay_outline_color"]}" '
                       f'stroke-width="{_f(ow)}"/></g>')
            fill_for_text = st["overlay_colors"][types[0]]
        else:
            fill = _blend(base, st["overlay_fade"]) if overlay_on else base
            out.append(f'<rect id="n{n.A}_{n.Z}" data-nuclide="{tag}" x="{_f(x)}" y="{_f(y)}" '
                       f'width="{_f(s)}" height="{_f(s)}" fill="{fill}"/>')
            fill_for_text = fill
        if st["detail"] >= 1:
            texts.append(_box_text(n, x, y, s, st, nc.font_color(fill_for_text)))
    out.append("</g>")
    if deco["shells"]:
        out.append(f'<g id="shells" stroke="{st["shell_color"]}" stroke-width="{_f(st["shell_width"] * s)}" '
                   f'stroke-linecap="square">')
        for L in deco["shells"]:
            out.append(f'<line data-magic="{L["kind"]}={L["magic"]}" x1="{_f((L["x0"] - nmin + ax) * s)}" '
                       f'y1="{_f(title_h + (zmax + 1.5 - L["u0"]) * s)}" x2="{_f((L["x1"] - nmin + ax) * s)}" '
                       f'y2="{_f(title_h + (zmax + 1.5 - L["u1"]) * s)}"/>')
        out.append("</g>")
    out.append('<g id="labels" text-anchor="middle">')
    out.extend(texts)
    out.append("</g>")
    if st["show_axes"]:
        out.append(_axes(sel, X, Y, s, st))
    PX, PU = (lambda x: (x - nmin + ax) * s), (lambda u: title_h + (zmax + 1.5 - u) * s)
    if pl and pl["items"]:
        out.append(_pubs(pl, st, PX, PU, s))
    for b in deco["brand"]:
        out.append(f'<image id="{b["name"]}" x="{_f(PX(b["x"]))}" y="{_f(PU(b["u"]))}" width="{_f(b["w"] * s)}" '
                   f'height="{_f(b["h"] * s)}" preserveAspectRatio="xMidYMid meet" '
                   f'href="{br.data_uri(branding[b["name"]])}"/>')
    if st["show_legend"]:
        out.append(_legend(legend, overlay_on, st, 0.5 * s, title_h + chart_h, s, width, enabled))
    out.append("</svg>")
    return "\n".join(out)


def enabled_types(st: dict) -> list:
    """Study types switched on, in TYPES order (none when the overlay is off)."""
    if not st.get("overlay", True):
        return []
    on = st.get("overlay_types")
    on = set(ms.TYPE_KEYS if on is None else on)
    return [k for k in ms.TYPE_KEYS if k in on]


def filter_stripes(stripes: dict, enabled) -> dict:
    """Keep only enabled types; nuclides left with none count as unmeasured."""
    on = set(enabled)
    out = {}
    for k, v in stripes.items():
        v = [t for t in v if t in on]
        if v:
            out[k] = v
    return out


def _pubs(pl, st, X, U, s):
    f = pl["font"] * s
    out = [f'<g id="publications" font-size="{_f(f)}" fill="#000000">']
    for it in pl["items"]:
        x, y = X(it["x"]), U(it["u"])
        if it["swatch"]:
            out.append(f'<rect x="{_f(x)}" y="{_f(y - 0.8 * f)}" width="{_f(0.8 * f)}" height="{_f(0.8 * f)}" '
                       f'fill="{st["overlay_colors"][it["swatch"]]}" stroke="{st["overlay_outline_color"]}" '
                       f'stroke-width="{_f(0.06 * f)}"/>')
            x += 1.2 * f
        bold = ' font-weight="bold"' if it["bold"] else ""
        parts, raised = [], False
        for t, sup in it["runs"]:
            # dy is relative, so each superscript run rises and the next run drops back
            dy = (-1 if sup else 1) * pb.SUP_RISE * f if sup != raised else 0
            fs = f' font-size="{_f(pb.SUP_SCALE * f)}"' if sup else ""
            parts.append(f'<tspan{fs}{f" dy={chr(34)}{_f(dy)}{chr(34)}" if dy else ""}>{escape(t)}</tspan>')
            raised = sup
        out.append(f'<text x="{_f(x)}" y="{_f(y)}"{bold}>{"".join(parts)}</text>')
    out.append("</g>")
    return "".join(out)


def _box_text(n, x, y, s, st, color):
    t = ch.box_text(n, st["max_decay_lines"], st["mass_decimals"])
    cx = x + s / 2
    lf, df = st["label_font"] * s, st["detail_font"] * s
    parts = [f'<g fill="{color}" stroke="none">']
    ly = y + 0.06 * s + lf * 0.85
    parts.append(f'<text x="{_f(cx)}" y="{_f(ly)}" font-size="{_f(lf)}" font-weight="bold">'
                 f'<tspan font-size="{_f(lf * 0.62)}" dy="{_f(-lf * 0.32)}">{escape(t["A"])}</tspan>'
                 f'<tspan dy="{_f(lf * 0.32)}">{escape(t["sym"])}</tspan></text>')
    if st["detail"] >= 2:
        yy = ly + df * 1.35
        bottom = y + s - 0.04 * s
        for line in t["lines"]:
            if yy > bottom:
                break
            parts.append(f'<text x="{_f(cx)}" y="{_f(yy)}" font-size="{_f(df)}">{escape(line)}</text>')
            yy += df * 1.18
    parts.append("</g>")
    return "".join(parts)


def _axes(sel, X, Y, s, st):
    f = st["axis_font"] * s
    out = [f'<g id="axes" font-size="{_f(f)}" fill="#000000">']
    rows = {}
    for n in sel:
        rows.setdefault(n.Z, []).append(n)
    for Z, ns in rows.items():
        first = min(ns, key=lambda n: n.N)
        sym = "n" if Z == 0 else first.el
        out.append(f'<text x="{_f(X(first.N) - 0.15 * s)}" y="{_f(Y(Z) + 0.5 * s + 0.35 * f)}" '
                   f'text-anchor="end">{escape(sym)}</text>')
    cols = {}
    for n in sel:
        cols[n.N] = min(cols.get(n.N, 10**6), n.Z)
    for N, Zlow in cols.items():
        if N % 2:
            continue
        out.append(f'<text x="{_f(X(N) + 0.5 * s)}" y="{_f(Y(Zlow) + s + 1.05 * f)}" '
                   f'text-anchor="middle" font-size="{_f(0.75 * f)}">{N}</text>')
    out.append("</g>")
    return "".join(out)


def _per_row(width, s, step):
    return max(1, int((width - 1.0 * s) // step))


def _legend_height(legend, overlay_on, s, width, enabled=None):
    swatch_rows = -(-len(legend["items"]) // _per_row(width, s, 1.6 * s))
    h = 0.9 * s + swatch_rows * 1.3 * s + 0.4 * s
    if overlay_on:
        h += 0.9 * s + len(_overlay_rows(width, s, enabled)) * 0.9 * s
    return h


def _overlay_rows(width, s, enabled=None):
    rows, cur, used = [], [], 0.0
    for t in ms.TYPES:
        if enabled is not None and t[0] not in enabled:
            continue
        w = (0.9 + 0.2 * len(t[1])) * s
        if cur and used + w > width - 1.0 * s:
            rows.append(cur)
            cur, used = [], 0.0
        cur.append(t)
        used += w
    if cur:
        rows.append(cur)
    return rows


def _legend(legend, overlay_on, st, x0, y0, s, width, enabled=None):
    sw = 1.0 * s
    per = _per_row(width, s, 1.6 * s)
    f = 0.32 * s
    out = [f'<g id="legend" font-size="{_f(f)}" fill="#000000">',
           f'<text x="{_f(x0)}" y="{_f(y0 + 0.6 * s)}" font-weight="bold">{escape(legend["title"])}</text>']
    items = legend["items"]
    y = y0 + 0.9 * s
    for i, it in enumerate(items):
        if i and i % per == 0:
            y += 1.3 * s
        xx = x0 + (i % per) * sw * 1.6
        out.append(f'<rect x="{_f(xx)}" y="{_f(y)}" width="{_f(sw * 1.5)}" height="{_f(0.6 * s)}" '
                   f'fill="{it["color"]}" stroke="#5a5a5a" stroke-width="{_f(0.02 * s)}"/>')
        out.append(f'<text x="{_f(xx + 0.75 * sw)}" y="{_f(y + 0.6 * s + 1.1 * f)}" '
                   f'text-anchor="middle" font-size="{_f(0.85 * f)}">{escape(it["label"])}</text>')
    if overlay_on:
        y += 1.3 * s + 0.4 * s
        out.append(f'<text x="{_f(x0)}" y="{_f(y + 0.1 * s)}" font-weight="bold">'
                   f'Measured at TRIUMF (one stripe per study type)</text>')
        y += 0.35 * s
        for row in _overlay_rows(width, s, enabled):
            xx = x0
            for k, label, _ in row:
                out.append(f'<rect x="{_f(xx)}" y="{_f(y)}" width="{_f(0.6 * s)}" height="{_f(0.6 * s)}" '
                           f'fill="{st["overlay_colors"][k]}" stroke="{st["overlay_outline_color"]}" '
                           f'stroke-width="{_f(0.04 * s)}"/>')
                out.append(f'<text x="{_f(xx + 0.75 * s)}" y="{_f(y + 0.45 * s)}">{escape(label)}</text>')
                xx += (0.9 + 0.2 * len(label)) * s
            y += 0.9 * s
    out.append("</g>")
    return "".join(out)
