"""The colour port against NNDC's own code. Expected colours were produced by
NNDC's JavaScript itself, run in the NuDat 3 page (https://www.nndc.bnl.gov/nudat3/,
Colors.js?7572d42c) on 2026-12-10: `getCellColor("halflife", v)` in the default
colour mode, and `cellColors.setScaleColors(0); cellColors.setExtremes(lo, hi);
cellColors.getColor(v)`. They are an independent implementation's output,
not this code's."""
import pytest

from nuclide_chart import nndc_colors as nc

NNDC_HALF_LIFE = [
    (1e16, "#000000"), (2.26e13, "#29006b"), (3e9, "#3152a5"), (1.66e8, "#3152a5"),
    (608.84, "#63c6de"), (22.455, "#63bdb5"), (1.17, "#52b552"), (0.00875, "#e7f784"),
    (5e-7, "#ffc6a5"), (1e-12, "#f7bdde"), (5e-16, "#ff9473"), (1e-15, "#f7bdde"),
    (1e-7, "#ffc6a5"), (1e15, "#000000"), (1e-6, "#ffe7c6"),
]


@pytest.mark.parametrize("v,c", NNDC_HALF_LIFE)
def test_half_life_matches_nndc(v, c):
    assert nc.half_life_color(v) == c


def test_stable_and_unknown():
    assert nc.half_life_color(None, stable=True) == "#000000"   # NNDC returns '#000'
    assert nc.half_life_color(None) == "#e0e0e0"


NNDC_SCALE = {
    (-5000, 20000): [(-5000, "#660066"), (-4000, "#00007a"), (-2500, "#0033ff"), (-1234.5, "#35ceff"),
                     (-1, "#ccffff"), (0, "#000000"), (1, "#006600"), (1000, "#008500"),
                     (1666.67, "#009900"), (7491.92, "#ffff66"), (12345.6, "#ffb700"),
                     (19999, "#990000"), (20000, "#990000"), (25000, "#990000")],
    (1000, 8800): [(1000, "#006600"), (1500, "#008d00"), (4155.382, "#ffff42"), (7570.124, "#f90000"),
                   (7976.207, "#da0000"), (8800, "#990000"), (900, "#006600")],
    (-60000, -1000): [(-60000, "#660066"), (-30000, "#0038ff"), (-12210.136, "#58f1ff"),
                      (-1000, "#ccffff"), (-500, "#ccffff")],
}


@pytest.mark.parametrize("ext", list(NNDC_SCALE))
def test_continuous_scale_matches_nndc(ext):
    sc = nc.ContinuousScale(*ext)
    for v, c in NNDC_SCALE[ext]:
        assert sc.get_color(v) == c, (ext, v)   # cellColors.getColor, no getCellColor guard


def test_font_color():
    assert nc.font_color("#000000") == "#ffffff"
    assert nc.font_color("#ffff10") == "#000000"


def test_zero_follows_getcellcolor_guard():
    """Colors.js getCellColor starts with `if(!value)` and returns the unknown
    grey, so NuDat never sends 0 to getColor (critic EXP-0009 m1). Raw
    getColor(0) stays black, as in the NNDC table above."""
    sc = nc.ContinuousScale(-5000, 20000)
    assert sc.color(0) == nc.UNKNOWN
    assert sc.color(-0.0) == nc.UNKNOWN
    assert sc.get_color(0) == "#000000"
    assert sc.color(0, "scale") == "#006600"      # bottom of NNDC scaleColorsP
