"""Measurement file round trip, stripe logic, and SVG structure (vector only)."""
import re
import xml.etree.ElementTree as ET

import pytest

from nuclide_chart import data as dt
from nuclide_chart import measurements as ms
from nuclide_chart import svg

NS = "{http://www.w3.org/2000/svg}"


@pytest.fixture(scope="module")
def loaded():
    nucs, prov = dt.load()
    sym = {n.el: n.Z for n in nucs.values() if n.Z > 0}
    return nucs, prov, sym


def test_parse_nuclide(loaded):
    _, _, sym = loaded
    assert ms.parse_nuclide("26Al", sym) == (13, 13)
    assert ms.parse_nuclide("1n", sym) == (0, 1)
    assert ms.parse_nuclide("15N", sym) == (7, 8)
    assert ms.parse_nuclide("21na", sym) == (11, 10)
    with pytest.raises(ValueError):
        ms.parse_nuclide("Al26", sym)
    with pytest.raises(ValueError):
        ms.parse_nuclide("26Xx", sym)


def test_validate_rejects_bad_rows(loaded):
    nucs, _, sym = loaded
    with pytest.raises(ValueError, match="row 2"):
        ms.validate([{"nuclide": "26Al", "type": "mass"}, {"nuclide": "26Al", "type": "nope"}], sym, set(nucs))
    with pytest.raises(ValueError, match="not in AME2026"):
        ms.validate([{"nuclide": "400U", "type": "mass"}], sym, set(nucs))


def test_round_trip_and_stripes(tmp_path, loaded):
    nucs, _, sym = loaded
    rows = [
        {"nuclide": "26Al", "type": "dragon_pg", "facility": "DRAGON", "notes": "a, with comma"},
        {"nuclide": "26Al", "type": "mass", "facility": "TITAN"},
        {"nuclide": "26Al", "type": "mass", "facility": "TITAN", "year": "2nd run"},
        {"nuclide": "21Na", "type": "decay"},
    ]
    p = tmp_path / "m.csv"
    ms.write(p, ms.validate(rows, sym, set(nucs)))
    back = ms.read(p)
    assert len(back) == 4
    assert any(r["notes"] == "a, with comma" for r in back)
    st = ms.stripes(back, sym)
    assert st[(13, 13)] == ["mass", "dragon_pg"]       # distinct types, fixed order
    assert st[(11, 10)] == ["decay"]


def test_svg_is_vector_with_stripes(loaded):
    nucs, prov, sym = loaded
    stripes = {(13, 13): ["mass", "dragon_pg", "iris"], (11, 10): ["decay"]}
    region = {"zmin": 8, "zmax": 14, "nmin": 8, "nmax": 16}
    text = svg.render(nucs, "halflife", {"box_mm": 25}, region, stripes, provenance=prov)
    root = ET.fromstring(text)
    assert root.tag == NS + "svg"
    assert re.fullmatch(r"[\d.]+mm", root.get("width"))
    assert root.find(f".//{NS}image") is None          # nothing rasterised
    g = root.find(f".//{NS}g[@id='n26_13']")
    rects = [r for r in g.findall(f"{NS}rect") if r.get("fill") != "none"]
    assert [r.get("fill") for r in rects] == ["#D55E00", "#CC79A7", "#56B4E9"]
    ys = [float(r.get("y")) for r in rects]
    hs = {round(float(r.get("height")), 3) for r in rects}
    assert hs == {round(25 / 3, 3)} and ys == sorted(ys)   # horizontal stripes, equal heights
    single = root.find(f".//{NS}g[@id='n21_11']")
    assert len([r for r in single.findall(f"{NS}rect") if r.get("fill") != "none"]) == 1
    meta = root.find(f"{NS}metadata").text
    assert "31b5d160f0680dc1" in meta and "59844e2a4b4f4e54" in meta


@pytest.mark.parametrize("mode", ["halflife", "be_per_a", "mass_excess", "sp", "sn", "s2n"])
def test_all_modes_render(loaded, mode):
    nucs, prov, _ = loaded
    text = svg.render(nucs, mode, {"detail": 0}, None, {}, provenance=prov)
    ET.fromstring(text)
    assert text.count("<rect") >= len(nucs)


def test_fade_rounds_like_js_math_round():
    """app.js `blend` uses Math.round (halves up). Example from critic
    EXP-0009 m2: #3152a5 at fade 0.55 has B = 165 + 90*0.55 = 214.5 -> 215."""
    assert svg._blend("#3152a5", 0.55)[-2:] == "d7"      # 215


def test_types_table(loaded):
    """Keys unique, colours valid and distinct; the original six keep their order and colours."""
    nucs, _, sym = loaded
    keys = [k for k, _, _ in ms.TYPES]
    colors = [c.upper() for _, _, c in ms.TYPES]
    assert len(set(keys)) == len(keys)
    assert len(set(colors)) == len(colors)
    assert all(re.fullmatch(r"#[0-9A-F]{6}", c) for c in colors)
    assert keys[:6] == ["mass", "decay", "dragon_pg", "dragon_ag", "transfer", "iris"]
    assert colors[:6] == ["#D55E00", "#0072B2", "#CC79A7", "#E69F00", "#009E73", "#56B4E9"]
    rows = [{"nuclide": "80Sr", "type": k} for k in ("coulex", "inbeam", "laser", "scattering", "reaction")]
    assert len(ms.validate(rows, sym, set(nucs))) == 5
