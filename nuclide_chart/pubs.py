"""Publications legend: the TRIUMF measurement rows listed by study type, laid out
in the empty space of the chart (the upper-left triangle above the proton drip
line, then columns to the right of the chart if that fills up).

Positions are in chart units so the canvas and the SVG place the text the same
way: ``x`` in neutron number N (left edge of a column), ``u`` in proton number
measured to the box top (the top edge of row Z is u = Z + 1). Text widths are
estimated from a fixed average character width, since the standard library has
no font metrics; columns are wrapped to a character count, not measured.
"""
from __future__ import annotations

import html
import re
import textwrap

from . import branding as br
from . import chart as ch
from . import measurements as ms

CHAR_W = 0.55          # average Helvetica character width, in em (estimate)
COL_CHARS = 64         # characters per column before wrapping
LINE_H = 1.25          # line spacing, in em
MIN_LINES = 4          # shortest useful column
FIT_MIN, FIT_MAX = 0.15, 4.0           # font range searched by fit, in box units
FIT_COL_CHARS = (40, 52, 64, 80)       # column widths tried by fit, in characters
_YEAR_RE = re.compile(r"\((\d{4})\)\s*$")
# Mass numbers are drawn as raised, smaller text (as in the box labels), not as
# Unicode superscript digits: ¹²³ and ⁰⁴-⁹ come from different Unicode blocks and
# fonts draw them at different sizes. Entry text marks them SUP_ON ... SUP_OFF.
SUP_ON, SUP_OFF = "\x02", "\x03"
SUP_SCALE, SUP_RISE = 0.62, 0.32       # size and rise, fractions of the font size


def beam_label(nuclide: str) -> str:
    """'26Al' -> mass number marked as superscript, then the symbol."""
    s = nuclide.strip()
    i = 0
    while i < len(s) and s[i].isdigit():
        i += 1
    return (SUP_ON + s[:i] + SUP_OFF if i else "") + s[i:]


def plain(text: str) -> str:
    """Entry text without superscript marks ('26Al')."""
    return text.replace(SUP_ON, "").replace(SUP_OFF, "")


def runs(text: str) -> list:
    """[[text, is_superscript], ...] for drawing."""
    out, sup, cur = [], False, ""
    for ch_ in text:
        if ch_ in (SUP_ON, SUP_OFF):
            if cur:
                out.append([cur, sup])
            cur, sup = "", ch_ == SUP_ON
        else:
            cur += ch_
    if cur:
        out.append([cur, sup])
    return out


def split_refs(reference: str) -> list[str]:
    """A row's reference field holds one or more papers joined by '; '. HTML
    entities left over from imports (e.g. '&amp;') are decoded first so they do
    not split a citation."""
    return [p.strip() for p in html.unescape(reference).split("; ") if p.strip()]


def _year(ref: str, fallback: str) -> str:
    m = _YEAR_RE.search(ref)
    return m.group(1) if m else fallback


def entries(rows: list[dict], sym: dict, enabled, region=None, nucs=None) -> list[tuple[str, list[str]]]:
    """[(type key, [entry text, ...]), ...] in TYPES order, only enabled types and,
    when a region is given, only nuclides inside it. One entry per publication:
    'reference - facility: beams', with the beam isotopes that the type's rows
    attach to that publication. Rows without a reference make one entry each."""
    enabled = set(enabled)
    by_type: dict = {}
    for r in rows:
        if r["type"] not in enabled:
            continue
        Z, N = ms.parse_nuclide(r["nuclide"], sym)
        if region and nucs is not None and (Z, N) in nucs and not ch.in_region(nucs[(Z, N)], region):
            continue
        refs = split_refs(r["reference"]) or [f"(no reference) {r['year']}".strip()]
        for ref in refs:
            e = by_type.setdefault(r["type"], {}).setdefault(ref, {"beams": {}, "fac": [], "year": ""})
            e["beams"][(Z, Z + N)] = r["nuclide"]
            if r["facility"] and r["facility"] not in e["fac"]:
                e["fac"].append(r["facility"])
            e["year"] = e["year"] or _year(ref, r["year"])
    out = []
    for k in ms.TYPE_KEYS:
        if k not in by_type:
            continue
        lines = []
        for ref, e in sorted(by_type[k].items(), key=lambda kv: (kv[1]["year"], kv[0])):
            beams = ", ".join(beam_label(e["beams"][z]) for z in sorted(e["beams"]))
            fac = "/".join(e["fac"])
            lines.append(f"{beams}  ({fac}) {ref}" if fac else f"{beams}  {ref}")
        out.append((k, lines))
    return out


def _lines(groups, col_chars):
    """Lines to place: header (bold, swatch) then wrapped entries, a blank between groups."""
    labels = dict((k, l) for k, l, _ in ms.TYPES)
    lines = []
    for gi, (k, ents) in enumerate(groups):
        if gi:
            lines.append(("", False, None))
        # headings are bold (about 10% wider) and start after the swatch (about 2 characters)
        for j, h in enumerate(textwrap.wrap(labels[k], int(col_chars / 1.1) - 3, subsequent_indent="    ")):
            lines.append((h, True, k if j == 0 else None))
        for e in ents:
            for w in textwrap.wrap(e, col_chars, subsequent_indent="    "):
                lines.append((w, False, None))
    return lines


def _columns(sel, font, col_chars, show_axes, obstacles):
    """Candidate text columns, in reading order: the empty upper-left triangle
    (above the proton drip line) left to right, then the empty lower-right triangle
    (below the neutron drip line) left to right. Each is (x, top, bottom) in chart
    units; columns shorter than MIN_LINES lines are dropped."""
    lh, col_w, gap = LINE_H * font, col_chars * CHAR_W * font, 0.8 + font
    zmin, zmax = min(n.Z for n in sel), max(n.Z for n in sel)
    nmin, nmax = min(n.N for n in sel), max(n.N for n in sel)
    first_n, low_z = {}, {}
    for n in sel:
        first_n[n.Z] = min(first_n.get(n.Z, 10**6), n.N)
        low_z[n.N] = min(low_z.get(n.N, 10**6), n.Z)
    reach = 2.0 if show_axes else 0.3     # element symbols sit left of each row
    below = 1.3 if show_axes else 0.3     # N numbers sit under each column's lowest box
    top0, bottom0 = zmax + 1 - 0.4, zmin + 0.3

    def clear(x, top, bottom):
        for (ox0, ox1, ou0, ou1) in obstacles:   # logo, tagline: (x0, x1, u_bottom, u_top)
            if ox1 <= x or ox0 >= x + col_w:
                continue
            if (ou0 + ou1) / 2 > (top + bottom) / 2:
                top = min(top, ou0 - 0.5)
            else:
                bottom = max(bottom, ou1 + 0.5)
        return top, bottom

    def upper(x):        # rows whose first box or element symbol reaches into the column block it
        hit = [Z for Z, n0 in first_n.items() if n0 - reach <= x + col_w]
        return clear(x, top0, (max(hit) + 1 + 0.3) if hit else bottom0)

    def lower(x):        # boxes (and their N labels) in the column's N range block it
        hit = [z for N, z in low_z.items() if N + 1 > x and N < x + col_w]
        return clear(x, (min(hit) - below) if hit else top0, bottom0)

    ok = lambda t, b: t - b >= MIN_LINES * lh
    cols = []
    x = nmin - reach + 0.2
    while x + col_w <= nmax + 1:
        t, b = upper(x)
        if not ok(t, b):
            break
        cols.append((x, t, b))
        x += col_w + gap
    low = []
    x = nmax + 1 - col_w                  # pack from the right edge, where the space is tallest
    while x >= nmin:
        t, b = lower(x)
        if not ok(t, b):
            break
        if any(x < cx + col_w + gap and cx < x + col_w + gap and t > cb for cx, _, cb in cols):
            break                         # would overlap an upper-left column
        low.append((x, t, b))
        x -= col_w + gap
    return cols + low[::-1], (nmax + 2.5, top0, zmin)


def _place(lines, cols, overflow, lh, col_w, gap):
    """Fill columns in order; lines left over go in full-height columns right of the chart."""
    items, i, k, xmax, spilled = [], 0, 0, None, False
    while i < len(lines):
        if k < len(cols):
            x, top, bottom = cols[k]
        else:
            x0, top, bottom = overflow
            x = x0 + (k - len(cols)) * (col_w + gap)
            spilled = True
        k += 1
        n_fit = max(1, int((top - bottom) / lh))
        u, placed = top, 0
        while i < len(lines) and placed < n_fit:
            text, bold, sw = lines[i]
            if bold and sw and placed and placed > n_fit - 3:   # keep a heading with its first entries
                break
            if not text and placed == 0:                 # no blank line at a column top
                i += 1
                continue
            u -= lh
            if text:
                items.append({"x": round(x, 4), "u": round(u, 4), "text": plain(text), "runs": runs(text),
                              "bold": bold, "swatch": sw})
            placed += 1
            i += 1
        xmax = max(xmax or x + col_w, x + col_w)
    return items, xmax, spilled


def layout(nucs: dict, rows: list[dict], region=None, enabled=None, font: float = 0.35,
           show_axes: bool = True, obstacles=(), fit: bool = False) -> dict:
    """Place the legend in the chart's two empty triangles. ``font`` is the text height
    in box units; with ``fit`` it is the largest (over a few column widths) at which
    everything fits in the triangles, found by bisection (if nothing fits even at
    FIT_MIN, ``font`` is used and the rest spills right of the chart). ``obstacles`` are rectangles
    (x0, x1, u_bottom, u_top) to keep clear, e.g. the logo and tagline.

    Returns {"items": [{"x", "u", "text", "runs", "bold", "swatch"}], "font", "xmax",
    "spilled"}; ``swatch`` is a type key on header lines (draw a square of side
    ``font`` left of the text), ``xmax`` the right edge of the last column (N units),
    ``spilled`` whether some lines had to go right of the chart."""
    sym = {n.el: n.Z for n in nucs.values() if n.Z > 0}
    enabled = ms.TYPE_KEYS if enabled is None else enabled
    sel = [n for n in nucs.values() if ch.in_region(n, region)]
    if not sel:
        return {"items": [], "font": font, "xmax": None, "spilled": False}
    groups = entries(rows, sym, enabled, region, nucs)

    def run(f, cc):
        lines = _lines(groups, cc)
        cols, over = _columns(sel, f, cc, show_axes, obstacles)
        items, xmax, spilled = _place(lines, cols, over, LINE_H * f, cc * CHAR_W * f, 0.8 + f)
        return {"items": items, "font": round(f, 4), "xmax": xmax, "spilled": spilled, "col_chars": cc}

    if not fit:
        return run(font, COL_CHARS)
    best = None
    for cc in FIT_COL_CHARS:
        lo, hi = FIT_MIN, FIT_MAX
        if run(lo, cc)["spilled"]:
            continue
        for _ in range(16):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if not run(mid, cc)["spilled"] else (lo, mid)
        if best is None or lo > best[0]:
            best = (lo, cc)
    return run(*best) if best else run(font, COL_CHARS)   # cannot fit: use the set font and spill


def decorations(nucs: dict, rows: list[dict], region, st: dict, imgs: dict | None = None) -> dict:
    """Everything drawn in the chart's empty space, in chart units:
    {"pubs": layout() or None, "brand": branding items, "shells": chart.shell_lines()}. The logo takes the top-left
    corner and the tagline the bottom-right; the publications legend fills the two
    empty triangles around them. If it spills right of the chart, the tagline moves
    to the right of the spilled columns."""
    sel = [n for n in nucs.values() if ch.in_region(n, region)]
    if not sel:
        return {"pubs": None, "brand": [], "shells": []}
    shells = ch.shell_lines(sel) if st.get("show_shells", True) else []
    bounds = (min(n.Z for n in sel), max(n.Z for n in sel), min(n.N for n in sel), max(n.N for n in sel))
    imgs = (br.available() if imgs is None else imgs) if st.get("show_branding", True) else {}
    brand = br.layout(bounds, st, imgs)
    pl = None
    if st.get("show_pubs") and rows:
        on = st.get("overlay_types")
        enabled = [] if not st.get("overlay", True) else (ms.TYPE_KEYS if on is None else on)
        obstacles = [(b["x"], b["x"] + b["w"], b["u"] - b["h"], b["u"]) for b in brand]
        pl = layout(nucs, rows, region, enabled, float(st.get("pubs_font", 0.6)),
                    st.get("show_axes", True), obstacles, bool(st.get("pubs_fit", True)))
        if pl["spilled"]:
            brand = br.layout(bounds, st, imgs, pl["xmax"])
    return {"pubs": pl, "brand": brand, "shells": shells}
