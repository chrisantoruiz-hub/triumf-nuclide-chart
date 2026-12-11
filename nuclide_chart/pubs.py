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


def layout(nucs: dict, rows: list[dict], region=None, enabled=None, font: float = 0.35,
           show_axes: bool = True, top: float | None = None) -> dict:
    """Place the legend. ``font`` is the text height in box units.

    Returns {"items": [{"x", "u", "text", "bold", "swatch"}], "font", "xmax"}; ``swatch``
    is a type key on header lines (draw a square of side ``font`` left of the text).
    ``xmax`` is the right edge of the last column, in N units."""
    sym = {n.el: n.Z for n in nucs.values() if n.Z > 0}
    enabled = ms.TYPE_KEYS if enabled is None else enabled
    sel = [n for n in nucs.values() if ch.in_region(n, region)]
    if not sel:
        return {"items": [], "font": font, "xmax": None}
    groups = entries(rows, sym, enabled, region, nucs)
    labels = dict((k, l) for k, l, _ in ms.TYPES)
    lh = LINE_H * font
    col_w = COL_CHARS * CHAR_W * font
    gap = 0.8
    zmin, zmax = min(n.Z for n in sel), max(n.Z for n in sel)
    nmin, nmax = min(n.N for n in sel), max(n.N for n in sel)
    first_n: dict = {}                    # first N of each Z row (the drip line)
    for n in sel:
        first_n[n.Z] = min(first_n.get(n.Z, 10**6), n.N)
    reach = 2.0 if show_axes else 0.3     # element symbols sit left of each row

    # Lines to place: header (bold, swatch) then wrapped entries, a blank between groups.
    lines = []
    for gi, (k, ents) in enumerate(groups):
        if gi:
            lines.append(("", False, None))
        lines.append((labels[k], True, k))
        for e in ents:
            for j, w in enumerate(textwrap.wrap(e, COL_CHARS, subsequent_indent="    ")):
                lines.append((w, False, None))

    if top is None:                       # baseline of the first line is one line below this
        top = zmax + 1 - 0.4

    def column_bottom(x):
        """Lowest free u for a column starting at x (rows whose first box or element
        symbol reaches into [x, x + col_w] block it)."""
        if x > nmax + 1:
            return zmin
        hit = [Z for Z, n0 in first_n.items() if n0 - reach <= x + col_w]
        return (max(hit) + 1 + 0.3) if hit else zmin

    items = []
    x = nmin - (reach if show_axes else 0) + 0.2
    i = 0
    xmax = None
    right = nmax + 2.5                    # first column position right of the chart
    while i < len(lines):
        bottom = column_bottom(x)
        n_fit = int((top - bottom) / lh)
        if n_fit < 4:
            if x < right:                 # the free triangle narrows to the right: leave it
                x = right
                continue
            n_fit = max(n_fit, 1)         # region shorter than 4 lines: place anyway
        u = top
        placed = 0
        while i < len(lines) and placed < n_fit:
            text, bold, sw = lines[i]
            if bold and placed and placed > n_fit - 3:   # keep a header with its first entries
                break
            if not text and placed == 0:      # no blank line at a column top
                i += 1
                continue
            u -= lh
            if text:
                items.append({"x": round(x, 4), "u": round(u, 4), "text": plain(text), "runs": runs(text),
                              "bold": bold, "swatch": sw})
            placed += 1
            i += 1
        xmax = x + col_w
        x += col_w + gap
    return {"items": items, "font": font, "xmax": xmax}


def decorations(nucs: dict, rows: list[dict], region, st: dict, imgs: dict | None = None) -> dict:
    """Everything drawn in the chart's empty space, in chart units:
    {"pubs": layout() or None, "brand": branding items}. The logo takes the top-left
    corner, the publications legend starts below it, and the tagline sits at the
    bottom right, right of any legend columns that run past the chart."""
    sel = [n for n in nucs.values() if ch.in_region(n, region)]
    if not sel:
        return {"pubs": None, "brand": []}
    bounds = (min(n.Z for n in sel), max(n.Z for n in sel), min(n.N for n in sel), max(n.N for n in sel))
    imgs = (br.available() if imgs is None else imgs) if st.get("show_branding", True) else {}
    logo = br.layout(bounds, st, {k: v for k, v in imgs.items() if k == "logo"})
    pl = None
    if st.get("show_pubs") and rows:
        on = st.get("overlay_types")
        enabled = [] if not st.get("overlay", True) else (ms.TYPE_KEYS if on is None else on)
        lb = br.logo_bottom(logo)
        top = None if lb is None else min(bounds[1] + 1 - 0.4, lb - 0.6)
        pl = layout(nucs, rows, region, enabled, float(st.get("pubs_font", 0.35)),
                    st.get("show_axes", True), top)
    tag = br.layout(bounds, st, {k: v for k, v in imgs.items() if k == "tagline"},
                    pl["xmax"] if pl and pl["items"] else None)
    return {"pubs": pl, "brand": logo + tag}
