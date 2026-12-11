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
    rows = [{"nuclide": "80Sr", "type": k} for k in ("coulex", "inbeam", "laser", "scattering")]
    assert len(ms.validate(rows, sym, set(nucs))) == 4
    with pytest.raises(ValueError):       # "reaction" was merged into "scattering"
        ms.validate([{"nuclide": "80Sr", "type": "reaction"}], sym, set(nucs))


def test_type_toggles_filter_stripes_and_legend(loaded):
    nucs, prov, sym = loaded
    stripes = {(13, 13): ["mass", "dragon_pg"], (11, 10): ["decay"]}
    region = {"zmin": 8, "zmax": 14, "nmin": 8, "nmax": 16}
    text = svg.render(nucs, "halflife", {"overlay_types": ["dragon_pg"]}, region, stripes, provenance=prov)
    root = ET.fromstring(text)
    g = root.find(f".//{NS}g[@id='n26_13']")
    assert [r.get("fill") for r in g.findall(f"{NS}rect") if r.get("fill") != "none"] == ["#CC79A7"]
    assert root.find(f".//{NS}g[@id='n21_11']") is None     # its only type is off: plain box
    leg = "".join(root.find(f".//{NS}g[@id='legend']").itertext())
    assert "DRAGON proton radiative capture" in leg and "Mass measurement" not in leg
    none = svg.render(nucs, "halflife", {"overlay_types": []}, region, stripes, provenance=prov)
    assert "Measured at TRIUMF" not in none


def test_publications_legend(loaded):
    from nuclide_chart import pubs
    nucs, prov, sym = loaded
    rows = [
        {"nuclide": "26Al", "type": "mass", "facility": "TITAN", "year": "2020", "reference": "Ref A (2020)", "notes": ""},
        {"nuclide": "25Al", "type": "mass", "facility": "TITAN", "year": "2020", "reference": "Ref A (2020); Ref B (2019)", "notes": ""},
        {"nuclide": "21Na", "type": "dragon_pg", "facility": "DRAGON", "year": "2004", "reference": "X &amp; Y (2004)", "notes": ""},
    ]
    assert pubs.runs(pubs.beam_label("26Al")) == [["26", True], ["Al", False]]
    g = {k: [pubs.plain(e) for e in v] for k, v in pubs.entries(rows, sym, ms.TYPE_KEYS)}
    assert list(g) == ["mass", "dragon_pg"]
    assert g["mass"] == ["25Al  (TITAN) Ref B (2019)", "25Al, 26Al  (TITAN) Ref A (2020)"]   # by year; beams by Z, A
    assert g["dragon_pg"] == ["21Na  (DRAGON) X & Y (2004)"]                              # entity decoded, not split
    assert list(dict(pubs.entries(rows, sym, ["dragon_pg"]))) == ["dragon_pg"]
    L = pubs.layout(nucs, rows)
    texts = [i["text"] for i in L["items"]]
    assert texts[0] == "Mass measurement" and L["items"][0]["swatch"] == "mass"
    # every line lies in the empty upper-left: no nuclide box under its start
    for it in L["items"]:
        assert (int(it["u"]), int(it["x"])) not in nucs
    text = svg.render(nucs, "halflife", {"show_pubs": True}, None, ms.stripes(rows, sym), provenance=prov, rows=rows)
    root = ET.fromstring(text)
    pg = root.find(f".//{NS}g[@id='publications']")
    assert "Ref B (2019)" in "".join(pg.itertext())
    # mass numbers are smaller, raised tspans; the symbol drops back to the baseline
    t = next(t for t in pg.iter(f"{NS}text") if "".join(t.itertext()).startswith("25Al  "))
    sp = t.findall(f"{NS}tspan")
    f = float(pg.get("font-size"))
    assert sp[0].text == "25" and float(sp[0].get("font-size")) == round(0.62 * f, 3)
    rise = 0.32 * f
    assert float(sp[0].get("dy")) == pytest.approx(-rise, abs=1e-3)
    assert sp[1].text.startswith("Al  ") and sp[1].get("font-size") is None
    assert float(sp[1].get("dy")) == pytest.approx(rise, abs=1e-3)
    off = svg.render(nucs, "halflife", {}, None, ms.stripes(rows, sym), provenance=prov, rows=rows)
    assert "id=\"publications\"" not in off


def test_branding_placement(loaded, tmp_path):
    import struct
    from nuclide_chart import branding as br
    nucs, prov, sym = loaded

    def png(name, w, h):    # header only is enough for available(); data_uri reads bytes
        (tmp_path / f"{name}.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"\0\0\0\rIHDR" + struct.pack(">II", w, h))
    png("logo", 600, 100)
    png("tagline", 300, 100)
    imgs = br.available(tmp_path)
    assert imgs["logo"]["w"] == 600 and imgs["tagline"]["h"] == 100
    region = {"zmin": 8, "zmax": 14, "nmin": 8, "nmax": 16}
    items = br.layout((8, 14, 8, 16), {"logo_width": 6, "tagline_width": 3}, imgs)
    logo, tag = items
    assert (logo["u"], logo["h"]) == (15, 1.0)                  # top edge at the chart top, aspect kept
    assert (tag["x"] + tag["w"], tag["u"] - tag["h"]) == (17, 8)  # bottom-right corner of the chart
    root = ET.fromstring(svg.render(nucs, "halflife", {"logo_width": 6, "tagline_width": 3}, region, {},
                                    provenance=prov, branding=imgs))
    assert {i.get("id") for i in root.iter(f"{NS}image")} == {"logo", "tagline"}
    assert root.find(f".//{NS}image") is not None
    plain = ET.fromstring(svg.render(nucs, "halflife", {}, region, {}, provenance=prov))
    assert plain.find(f".//{NS}image") is None


def test_closed_shells(loaded):
    from nuclide_chart import chart as ch
    nucs, prov, sym = loaded
    sel = list(nucs.values())
    L = ch.shell_lines(sel)
    # each magic number present as a row and/or column gives two lines
    z50 = [l for l in L if l["kind"] == "Z" and l["magic"] == 50]
    row = [n.N for n in sel if n.Z == 50]
    assert sorted(l["u0"] for l in z50) == [50, 51]
    assert all(l["x0"] == min(row) and l["x1"] == max(row) + 1 for l in z50)
    n126 = [l for l in L if l["kind"] == "N" and l["magic"] == 126]
    col = [n.Z for n in sel if n.N == 126]
    assert sorted(l["x0"] for l in n126) == [126, 127]
    assert all(l["u0"] == min(col) and l["u1"] == max(col) + 1 for l in n126)
    assert not [l for l in L if l["kind"] == "Z" and l["magic"] == 126]   # no Z = 126 nuclides
    region = {"zmin": 45, "zmax": 55, "nmin": 60, "nmax": 85}
    root = ET.fromstring(svg.render(nucs, "halflife", {}, region, {}, provenance=prov))
    mags = {l.get("data-magic") for l in root.find(f".//{NS}g[@id='shells']")}
    assert mags == {"Z=50", "N=82"}
    off = svg.render(nucs, "halflife", {"show_shells": False}, region, {}, provenance=prov)
    assert 'id="shells"' not in off


def test_publications_fill_both_empty_triangles(loaded):
    from nuclide_chart import pubs
    nucs, prov, sym = loaded
    from pathlib import Path
    rows = ms.validate(ms.read(Path(__file__).parent.parent / "data" / "triumf_measurements.csv"), sym, set(nucs))
    fixed = pubs.layout(nucs, rows, font=0.6)
    fitted = pubs.layout(nucs, rows, fit=True)
    assert not fitted["spilled"] and fitted["font"] > fixed["font"]
    assert len({i["text"] for i in fitted["items"]}) > 0
    # some columns sit below the neutron drip line (low Z, large N)
    assert any(i["u"] < 30 and i["x"] > 30 for i in fitted["items"])
    # estimated text extents never cover a nuclide box (the layout's own width estimate)
    f = fitted["font"]
    for it in fitted["items"]:
        x0, x1 = it["x"], it["x"] + len(it["text"]) * pubs.CHAR_W * f + (1.2 * f if it["swatch"] else 0)
        u0, u1 = it["u"] - 0.25 * f, it["u"] + 0.8 * f
        for Z in range(int(u0), int(u1) + 1):
            for N in range(int(x0), int(x1) + 1):
                if (Z, N) in nucs:
                    assert not (N < x1 and N + 1 > x0 and Z < u1 and Z + 1 > u0), (it["text"], Z, N)


def test_refereed_only(loaded):
    nucs, prov, sym = loaded
    assert ms.is_refereed("Phys. Rev. C 85, 024317 (2012)")
    assert not ms.is_refereed("EPJ Web Conf. 66, 02030 (2014)")
    assert not ms.is_refereed("APS DNP abstract 27, GD.002 (2004)")
    assert not ms.is_refereed("J. Phys. Conf. Ser. 312, 072006 (2011)")
    assert ms.is_refereed("J. Phys. B 44, 215004 (2011)")
    rows = [
        {"nuclide": "26Al", "type": "mass", "facility": "TITAN", "year": "2020",
         "reference": "EPJ Web Conf. 1, 1 (2019); Phys. Rev. C 2, 2 (2020)", "notes": ""},
        {"nuclide": "21Na", "type": "decay", "facility": "GRIFFIN", "year": "2004",
         "reference": "APS DNP abstract 27, GD.002 (2004)", "notes": ""},
    ]
    rr = ms.refereed_rows(rows)
    assert [r["nuclide"] for r in rr] == ["26Al"] and rr[0]["reference"] == "Phys. Rev. C 2, 2 (2020)"
    region = {"zmin": 8, "zmax": 14, "nmin": 8, "nmax": 16}
    st = ms.stripes(rows, sym)
    on = ET.fromstring(svg.render(nucs, "halflife", {"refereed_only": True}, region, st, provenance=prov, rows=rows))
    assert on.find(f".//{NS}g[@id='n26_13']") is not None      # keeps its journal paper
    assert on.find(f".//{NS}g[@id='n21_11']") is None          # abstract only: no stripe
    off = ET.fromstring(svg.render(nucs, "halflife", {}, region, st, provenance=prov, rows=rows))
    assert off.find(f".//{NS}g[@id='n21_11']") is not None
