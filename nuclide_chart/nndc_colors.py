"""Colour scales of the NNDC NuDat 3 chart of nuclides, default palette.

Ported from NNDC's own JavaScript, read on 2026-12-10:
  https://www.nndc.bnl.gov/nudat3/mainjs/Colors.js?7572d42c
      `colors[0]`, `ranges[0]`, `compare[0]` and `getCellColor` (half-life);
      class `CellColor`: `scaleColorsP`, `scaleColorsN`, `setExtremes`,
      `getColor`, `setColorsAndSteps` (continuous quantities, default palette 0)
  https://www.nndc.bnl.gov/nudat3/mainjs/chart.js?7546c4fc
      `recolorScale`, `setMinMax` / `setAllMinMax`: the continuous scale runs
      from the minimum to the maximum value among the nuclides considered
      (NuDat: the visible ones). `logScaleFactor` returns undefined for S(n),
      S(p), S(2n) and BE/A, so those scales are linear.
See docs/nndc-colour-scale.md for the extracted tables and the behaviours kept
on purpose (e.g. a value of exactly 0 is drawn black, as in NuDat).

NuDat has no mass-excess colouring; this app applies the same continuous scale
to the mass excess (keV). That is this app's choice, not NNDC's.
"""
from __future__ import annotations

import math

UNKNOWN = "#e0e0e0"
STABLE = "#000000"

# Colors.js colors[0] / ranges[0] / compare[0] (half-life in seconds)
HALF_LIFE_COLORS = [
    "#000000", "#29006b", "#3152a5",
    "#0084a5", "#089a94", "#00a5c6",
    "#63c6de", "#63bdb5", "#52b552",
    "#adde63", "#d6ef39", "#e7f784",
    "#ffff10", "#ffff9c", "#ffe7c6",
    "#ffc6a5", "#f7bdde", "#ff9473",
    "#e0e0e0"]
HALF_LIFE_LABELS = [
    ">10+15", " 10+10", " 10+07",
    " 10+05", " 10+04", " 10+03",
    " 10+02", " 10+01", " 10+00",
    " 10-01", " 10-02", " 10-03",
    " 10-04", " 10-05", " 10-06",
    " 10-07", " 10-15", "<10-15",
    "Unknown"]
HALF_LIFE_COMPARE = [
    1E50, 1E15, 1E10, 1E7,
    1E5, 1E4, 1E3,
    1E2, 1E1, 1E0,
    1E-01, 1E-02, 1E-03,
    1E-04, 1E-05, 1E-06,
    1E-07, 1E-15, 1E-15, 0]

# CellColor.scaleColorsP / scaleColorsN (palette 0, "Standard")
SCALE_P = [(0, 102, 0), (0, 153, 0), (0, 255, 0), (153, 255, 0), (255, 255, 153),
           (255, 255, 51), (255, 255, 0), (255, 204, 0), (255, 153, 0), (255, 102, 0),
           (255, 0, 0), (204, 0, 0), (153, 0, 0)]
SCALE_N = [(102, 0, 102), (51, 0, 102), (0, 0, 102), (0, 0, 153), (0, 0, 204),
           (0, 0, 255), (0, 51, 255), (0, 102, 255), (0, 153, 255), (51, 204, 255),
           (102, 255, 255), (153, 255, 255), (204, 255, 255)]


def _hex(rgb) -> str:
    return "#%02x%02x%02x" % tuple(rgb)


def _jsround(x: float) -> int:
    """JavaScript Math.round (halves go up), not Python's banker's rounding."""
    return int(math.floor(x + 0.5))


def half_life_color(seconds: float | None, stable: bool = False) -> str:
    """Colors.js getCellColor, case "halflife", default mode."""
    if stable:
        return STABLE
    if not seconds:            # JS `if(!value)`: None or 0 -> unknown
        return UNKNOWN
    c, cmp = HALF_LIFE_COLORS, HALF_LIFE_COMPARE
    if seconds > cmp[0]:
        return c[0]
    if cmp[-2] > seconds > cmp[-1]:
        return c[-2]
    for i in range(len(c)):
        if cmp[i] > seconds >= cmp[i + 1]:
            return c[i]
    return UNKNOWN


def half_life_legend():
    """[(colour, label)] as NuDat's legend (lower edge of each bin, seconds)."""
    return list(zip(HALF_LIFE_COLORS, HALF_LIFE_LABELS))


class ContinuousScale:
    """CellColor.setExtremes / getColor for palette 0 with no log factor."""

    def __init__(self, zmin: float, zmax: float):
        self.zmin, self.zmax = zmin, zmax
        zi = zmin if zmin > 0 else 0.0
        self.zcp = [zi + i * (zmax - zi) / (len(SCALE_P) - 1) for i in range(len(SCALE_P))]
        zf = zmax if zmax < 0 else 0.0
        self.zcn = [zmin + i * (zf - zmin) / (len(SCALE_N) - 1) for i in range(len(SCALE_N))]

    @staticmethod
    def _interp(cols, zc, d):
        rgb = (0, 0, 0)
        for j in range(len(zc) - 1):          # NNDC's loop does not break
            if zc[j] <= d <= zc[j + 1]:
                t = []
                for k in range(3):
                    a1 = (cols[j + 1][k] - cols[j][k]) / (zc[j + 1] - zc[j])
                    a0 = cols[j][k] - a1 * zc[j]
                    t.append(_jsround(a1 * d + a0))
                rgb = tuple(t)
        return rgb

    def color(self, d: float | None) -> str:
        if d is None:
            return UNKNOWN
        P, N = SCALE_P, SCALE_N
        if d > 0:
            if d <= self.zmin:
                return _hex(P[0])
            if d >= self.zmax:
                return _hex(P[-1])
            if d > self.zcp[-1]:
                return _hex(P[-1])
            if d < self.zcp[0]:
                return _hex(P[0])
            return _hex(self._interp(P, self.zcp, d))
        if d < 0:
            if d <= self.zmin:
                return _hex(N[0])
            if d >= self.zmax:
                return _hex(N[-1])
            if d <= self.zcn[0]:
                return _hex(N[0])
            return _hex(self._interp(N, self.zcn, d))
        return _hex((0, 0, 0))                 # d == 0: NuDat draws black

    def legend(self, n: int = 22):
        """setColorsAndSteps: n evenly spaced values from max down to min."""
        step = (self.zmax - self.zmin) / (n - 1)
        out = []
        for j in range(n - 1, -1, -1):
            z = self.zmin + j * step
            out.append((self.color(z), z))
        return out


def font_color(hex_color: str) -> str:
    """Colors.js getFontColor: white text only on very dark cells."""
    rgb = int(hex_color[1:], 16)
    r, g, b = (rgb >> 16) & 255, (rgb >> 8) & 255, rgb & 255
    return "#ffffff" if 0.2126 * r + 0.7152 * g + 0.0722 * b < 40 else "#000000"
