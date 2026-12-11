"""Chart model shared by the SVG exporter and the browser view: colouring
modes, per-region colour scales, and the text shown in each box."""
from __future__ import annotations

import re

from . import nndc_colors as nc

# key: (button label, legend title, attribute on Nuclide, unit)
MODES = {
    "halflife": ("Half-life", "Half-life (s), NNDC NuDat 3 bins", None, "s"),
    "be_per_a": ("BE/A", "Binding energy per nucleon (keV), AME2026", "be_per_a_kev", "keV"),
    "mass_excess": ("Mass excess", "Mass excess (keV), AME2026", "mass_excess_kev", "keV"),
    "sp": ("S(p)", "S(p) (keV), AME2026 rct2", "sp_kev", "keV"),
    "sn": ("S(n)", "S(n) (keV), AME2026 rct2", "sn_kev", "keV"),
    "s2n": ("S(2n)", "S(2n) (keV), derived from AME2026 masses", "s2n_kev", "keV"),
}


# Spherical shell closures ("magic numbers"), the conventional set drawn on
# nuclide charts. Model/convention (shell model with spin-orbit coupling: M.G.
# Mayer, Phys. Rev. 75, 1969 (1949); O. Haxel, J.H.D. Jensen, H.E. Suess,
# Phys. Rev. 75, 1766 (1949)); they weaken or move far from stability.
MAGIC = (2, 8, 20, 28, 50, 82, 126)


def shell_lines(sel) -> list[dict]:
    """Double lines along magic rows and columns of the drawn nuclides, in chart
    units (x in N, u in Z to the box top): each magic-Z row gets lines on its lower
    and upper edge across its N range, each magic-N column on its left and right
    edge across its Z range."""
    rows, cols = {}, {}
    for n in sel:
        lo, hi = rows.get(n.Z, (10**6, -1))
        rows[n.Z] = (min(lo, n.N), max(hi, n.N))
        lo, hi = cols.get(n.N, (10**6, -1))
        cols[n.N] = (min(lo, n.Z), max(hi, n.Z))
    out = []
    for m in MAGIC:
        if m in rows:
            n0, n1 = rows[m]
            out += [{"kind": "Z", "magic": m, "x0": n0, "u0": u, "x1": n1 + 1, "u1": u} for u in (m, m + 1)]
        if m in cols:
            z0, z1 = cols[m]
            out += [{"kind": "N", "magic": m, "x0": x, "u0": z0, "x1": x, "u1": z1 + 1} for x in (m, m + 1)]
    return out


def value(nuc, mode):
    attr = MODES[mode][2]
    return None if attr is None else getattr(nuc, attr)


def in_region(nuc, region) -> bool:
    if not region:
        return True
    return (region.get("zmin", -1) <= nuc.Z <= region.get("zmax", 10**6)
            and region.get("nmin", -1) <= nuc.N <= region.get("nmax", 10**6))


def colours(nucs: dict, mode: str, region=None, vmin=None, vmax=None,
            include_estimated=True):
    """({(Z, N): hex}, legend) for the nuclides inside `region`.

    Continuous modes: the scale runs from the minimum to the maximum value in
    the region, as NuDat does for the visible nuclides (chart.js setMinMax),
    unless vmin/vmax are given. With include_estimated=False, values marked '#'
    (systematics) are drawn as unknown."""
    sel = [n for n in nucs.values() if in_region(n, region)]
    if mode == "halflife":
        out = {}
        for n in sel:
            s = n.half_life_s if (include_estimated or not n.half_life_est) else None
            out[(n.Z, n.N)] = nc.half_life_color(s, n.stable)
        legend = [{"color": c, "label": l.strip()} for c, l in nc.half_life_legend()]
        legend.insert(0, {"color": nc.STABLE, "label": "Stable"})
        return out, {"kind": "bins", "title": MODES[mode][1], "items": legend}
    attr = MODES[mode][2]
    est_attr = attr.replace("_kev", "_est")

    def val(n):
        v = getattr(n, attr)
        if v is not None and not include_estimated and getattr(n, est_attr, False):
            return None
        return v

    vals = [v for v in (val(n) for n in sel) if v is not None]
    if not vals:
        return {(n.Z, n.N): nc.UNKNOWN for n in sel}, {"kind": "bins", "title": MODES[mode][1],
                                                     "items": [{"color": nc.UNKNOWN, "label": "Unknown"}]}
    lo = min(vals) if vmin is None else float(vmin)
    hi = max(vals) if vmax is None else float(vmax)
    sc = nc.ContinuousScale(lo, hi)
    # NuDat's getCellColor draws 0 as unknown. Mass excess is this app's own
    # mode, where 0 (12C, by definition of u) is an ordinary value.
    zero = "scale" if mode == "mass_excess" else "unknown"
    out = {(n.Z, n.N): sc.color(val(n), zero) for n in sel}
    items = [{"color": c, "label": f"{z:.4g}"} for c, z in sc.legend()]
    items.append({"color": nc.UNKNOWN, "label": "Unknown"})
    return out, {"kind": "scale", "title": MODES[mode][1], "items": items, "min": lo, "max": hi}


# ---------------------------------------------------------------- box text --

def pretty_mode(mode: str) -> str:
    """NUBASE decay-mode code -> display text (B- -> β−, B+ -> β+, A -> α)."""
    s = mode.replace("B-", "β−").replace("B+", "β+")
    s = re.sub(r"A(?![a-z])", "α", s)
    return s


_OPS = {"=": "", "~": "≈", "<": "<", ">": ">", "<=": "≤", ">=": "≥"}


def decay_lines(nuc, max_lines=4):
    out = []
    for d in nuc.decays:
        if d.mode == "IS":
            continue
        m = pretty_mode(d.mode)
        if d.op == "?":
            out.append(f"{m} ?")
            continue
        unc = f"({d.unc})" if d.unc else ""
        out.append(f"{m} {_OPS.get(d.op, d.op)}{d.value}{unc}%".replace("  ", " "))
    if max_lines is not None and len(out) > max_lines:
        out = out[:max_lines - 1] + ["…"]
    return out


def abundance(nuc):
    for d in nuc.decays:
        if d.mode == "IS":
            unc = f"({d.unc})" if d.unc else ""
            return f"{d.value}{unc}%"
    return ""


def half_life_text(nuc):
    if nuc.stable:
        # NUBASE prints a half-life lower limit for some "stbl" nuclides in the
        # dT column, e.g. 208Pb ">2.6Zy"; show it rather than drop it.
        lim = nuc.half_life_unc.replace(" ", "")
        return f"Stable (T½ {lim})" if lim else "Stable"
    if not nuc.half_life_text:
        return ""
    t = nuc.half_life_text.replace(" ", "")
    return f"{t} {nuc.half_life_unit}".strip()


def jpi_text(nuc):
    return nuc.jpi.replace("*", "").strip()


def mass_text(nuc, decimals=6):
    if nuc.atomic_mass_uu is None:
        return ""
    s = f"{nuc.atomic_mass_uu / 1e6:.{decimals}f}"
    return s + ("#" if nuc.atomic_mass_est else "") + " u"


def box_text(nuc, max_decay_lines=4, mass_decimals=6):
    """{'A', 'sym', 'lines': [...]} detail text for one box (top to bottom)."""
    lines = []
    j = jpi_text(nuc)
    if j:
        lines.append(j)
    hl = half_life_text(nuc)
    if hl:
        lines.append(hl)
    ab = abundance(nuc)
    if ab:
        lines.append(ab)
    lines += decay_lines(nuc, max_decay_lines)
    m = mass_text(nuc, mass_decimals)
    if m:
        lines.append(m)
    sym = "n" if nuc.Z == 0 else nuc.el
    return {"A": str(nuc.A), "sym": sym, "lines": lines}
