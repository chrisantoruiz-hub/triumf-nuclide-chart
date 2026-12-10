"""Parsing tests. Expected values were read by eye from the source files
(charter rule 10), not produced by this code. Each block quotes the raw row
(line number in the file, as of the sha256-pinned versions in data.SHA256).
"""
import math

import pytest

from nuclide_chart import data as dt


@pytest.fixture(scope="module")
def nucs():
    n, _ = dt.load()
    return n


def nuc(nucs, Z, A):
    return nucs[(Z, A - Z)]


# ---------------------------------------------------------- AME2026 masses --
# mass.mas26.txt
# 113:   0    8    8   16 O         -4737.00240    0.00041   7976.207    0.000 B- -15412.184    5.364  15 994914.61902    0.00044
# 154:  -1   10   11   21 Na        -2184.863      0.042     7765.558    0.002 B- -13088.714    0.756  20 997654.453      0.045
# 200:   0   13   13   26 Al       -12210.136      0.066     8149.765    0.003 B-  -5069.136    0.085  25 986891.880      0.071
# 1204:   0   50   50  100 Sn    -  -57147.859    240.010     8251.623    2.400 B- -19897#     466#     99 938649.252    257.661
# 3360:  54  146   92  238 U         47308.370      0.015     7570.124    0.000 B-   -145.085    0.466 238 050787.621      0.015
AME = [
    # Z, A, mass excess, unc (keV), BE/A, unc (keV), atomic mass, unc (micro-u)
    (8, 16, -4737.00240, 0.00041, 7976.207, 0.000, 15994914.61902, 0.00044),
    (11, 21, -2184.863, 0.042, 7765.558, 0.002, 20997654.453, 0.045),
    (13, 26, -12210.136, 0.066, 8149.765, 0.003, 25986891.880, 0.071),
    (50, 100, -57147.859, 240.010, 8251.623, 2.400, 99938649.252, 257.661),
    (92, 238, 47308.370, 0.015, 7570.124, 0.000, 238050787.621, 0.015),
]


@pytest.mark.parametrize("Z,A,me,dme,be,dbe,am,dam", AME)
def test_ame_mass_row(nucs, Z, A, me, dme, be, dbe, am, dam):
    n = nuc(nucs, Z, A)
    assert n.mass_excess_kev == pytest.approx(me, abs=1e-9)
    assert n.mass_excess_unc_kev == pytest.approx(dme, abs=1e-9)
    assert n.be_per_a_kev == pytest.approx(be, abs=1e-9)
    assert n.be_per_a_unc_kev == pytest.approx(dbe, abs=1e-9)
    assert n.atomic_mass_uu == pytest.approx(am, abs=1e-6)
    assert n.atomic_mass_unc_uu == pytest.approx(dam, abs=1e-9)
    assert not n.mass_excess_est


# ------------------------------------------------- AME2026 S(n), S(p), rct2 --
# rct2.mas26.txt
# 114:  16 O    8   15663.94    0.49  12127.41    0.00      *
# 138:  19 Na  11   20311.35   22.61   -322.82   10.54      *
# 155:  21 Na  11   17106.71    1.11   2431.90    0.04      *
# 201:  26 Al  13   11365.48    0.07   6306.33    0.06      *
# 608:  60 Co  27    7491.92    0.07   8274.46    0.38 -21634.
# 1205: 100 Sn  50   17198#    555#     3015.43  240.11      *
# 3361: 238 U   92    6153.43    0.62   7516.23   12.45  -2136
RCT = [
    # Z, A, S(n), dS(n), S(n) estimated, S(p), dS(p)
    (8, 16, 15663.94, 0.49, False, 12127.41, 0.00),
    (11, 19, 20311.35, 22.61, False, -322.82, 10.54),
    (11, 21, 17106.71, 1.11, False, 2431.90, 0.04),
    (13, 26, 11365.48, 0.07, False, 6306.33, 0.06),
    (27, 60, 7491.92, 0.07, False, 8274.46, 0.38),
    (50, 100, 17198.0, 555.0, True, 3015.43, 240.11),
    (92, 238, 6153.43, 0.62, False, 7516.23, 12.45),
]


@pytest.mark.parametrize("Z,A,sn,dsn,sn_est,sp,dsp", RCT)
def test_rct2_row(nucs, Z, A, sn, dsn, sn_est, sp, dsp):
    n = nuc(nucs, Z, A)
    assert n.sn_kev == pytest.approx(sn, abs=1e-9)
    assert n.sn_unc_kev == pytest.approx(dsn, abs=1e-9)
    assert n.sn_est is sn_est
    assert n.sp_kev == pytest.approx(sp, abs=1e-9)
    assert n.sp_unc_kev == pytest.approx(dsp, abs=1e-9)


def test_rct2_not_calculable():
    # rct2 1173:  98 Sn  50       *               599#    643#        *
    rec = dt.read_ame_rct2(dt.find_data_dir() / dt.RELPATH["ame2026-rct2"])[(50, 48)]
    assert rec["sn"] == (None, None, False)
    assert rec["sp"] == (599.0, 643.0, True)


# ---------------------------------------------- S(2n), derived from masses --
# mass.mas26.txt
#   1:  0  1    1    0    1  n         8071.31807    0.00044 ...
# 100:  -2    6    8   14 O          8007.781      0.025 ...
# 182:  -2   11   13   24 Al          -48.810      0.228 ...
# 580:   4   31   27   58 Co       -59846.730      1.163 ...
# 607:   6   33   27   60 Co   -n  -61649.879      0.431 ...
# S(2n) = Delta(A-2) + 2 Delta(n) - Delta(A), by hand from those numbers:
S2N = [
    (8, 16, 8007.781 + 2 * 8071.31807 - (-4737.00240)),     # 28887.41954
    (13, 26, -48.810 + 2 * 8071.31807 - (-12210.136)),       # 28303.96214
    (27, 60, -59846.730 + 2 * 8071.31807 - (-61649.879)),    # 17945.78514
]


@pytest.mark.parametrize("Z,A,s2n", S2N)
def test_s2n_derived(nucs, Z, A, s2n):
    assert nuc(nucs, Z, A).s2n_kev == pytest.approx(s2n, abs=1e-6)


def test_masses_reproduce_rct2_separation_energies(nucs):
    """Non-LLM consistency check over the whole table: S(n) and S(p) recomputed
    from mass.mas26 mass excesses agree with rct2.mas26 (printed to 0.01 keV)
    for every nuclide whose inputs are all experimental."""
    dn = nucs[(0, 1)].mass_excess_kev
    dh = nucs[(1, 0)].mass_excess_kev
    checked = 0
    for (Z, N), n in nucs.items():
        for attr, other, light in (("sn", (Z, N - 1), dn), ("sp", (Z - 1, N), dh)):
            v = getattr(n, attr + "_kev")
            o = nucs.get(other)
            if v is None or o is None or getattr(n, attr + "_est") or n.mass_excess_est or o.mass_excess_est:
                continue
            calc = o.mass_excess_kev + light - n.mass_excess_kev
            # bound: rct2 rounding 0.005 + two mass excesses printed to at
            # least 3 decimals (0.0005 each); worst case found 0.0059 keV (188Au S(p))
            assert abs(calc - v) <= 0.0061, (Z, N, attr, calc, v)
            checked += 1
    assert checked > 4000


def test_atomic_mass_consistent_with_mass_excess(nucs):
    """Non-LLM check: AME's atomic-mass column equals A u + Delta for
    experimental values. u from CODATA 2018 (lab ADR-0005); the tolerance
    (0.5 micro-u) also covers CODATA 2022 (open question Q8, 1.3 eV/u)."""
    u_kev = 931494.10242
    for n in nucs.values():
        if n.mass_excess_est:
            continue
        assert abs(n.atomic_mass_uu - (n.A * 1e6 + n.mass_excess_kev / u_kev * 1e6)) < 0.5, (n.Z, n.N)


# ------------------------------------------------------------- NUBASE2026 --
# nubase.mas26.txt
# 100:011 0030   11Li    40728.3        0.6                                   8.75  ms 0.06   3/2-*         11               B-=100;B-n=86.3 9;B-2n=4.1 4;B-3n=1.9 2;B-A=1.7 3;B-d=0.0130 13;B-t=0.0093 8
# 157:016 0080   16O     -4737.002395   0.000412                            stbl              0+            92               IS=99.757 11
# 214:021 0110   21Na    -2184.86       0.04                                 22.4550 s 0.0054 3/2+*         15               B+=100
# 281:026 0130   26Al   -12210.14       0.07                                717     ky 17     5+*           16               B+=100
# 870:060 0270   60Co   -61649.9        0.4                                   5.2713 y 0.0008 5+*           12               B-=100
# 1804:100 0500   100Sn  -57150        240                                     1.17   s 0.07   0+            21               B+=100;B+p=0.5 3
# 5031:208 0820   208Pb  -21749.925      0.013                               stbl       >2.6Zy 0+            07               IS=52.4 70;A=100
# 5560:238 0920   238U    47308.370      0.015                                 4.469 Gy 0.005  0+            14               IS=99.2742 10;A=100;SF=5.45e-5 7;2B-=2.2e-10 7
NUB = [
    # Z, A, half-life text, unit, stable, J^pi, decays [(mode, op, value, unc)]
    (3, 11, "8.75", "ms", False, "3/2-*",
     [("B-", "=", "100", ""), ("B-n", "=", "86.3", "9"), ("B-2n", "=", "4.1", "4"), ("B-3n", "=", "1.9", "2"),
      ("B-A", "=", "1.7", "3"), ("B-d", "=", "0.0130", "13"), ("B-t", "=", "0.0093", "8")]),
    (8, 16, "stbl", "", True, "0+", [("IS", "=", "99.757", "11")]),
    (11, 21, "22.4550", "s", False, "3/2+*", [("B+", "=", "100", "")]),
    (13, 26, "717", "ky", False, "5+*", [("B+", "=", "100", "")]),
    (27, 60, "5.2713", "y", False, "5+*", [("B-", "=", "100", "")]),
    (50, 100, "1.17", "s", False, "0+", [("B+", "=", "100", ""), ("B+p", "=", "0.5", "3")]),
    (82, 208, "stbl", "", True, "0+", [("IS", "=", "52.4", "70"), ("A", "=", "100", "")]),
    (92, 238, "4.469", "Gy", False, "0+",
     [("IS", "=", "99.2742", "10"), ("A", "=", "100", ""), ("SF", "=", "5.45e-5", "7"), ("2B-", "=", "2.2e-10", "7")]),
]


@pytest.mark.parametrize("Z,A,hl,unit,stable,jpi,decays", NUB)
def test_nubase_row(nucs, Z, A, hl, unit, stable, jpi, decays):
    n = nuc(nucs, Z, A)
    assert n.half_life_text == hl
    assert n.half_life_unit == unit
    assert n.stable is stable
    assert n.jpi == jpi
    assert [(d.mode, d.op, d.value, d.unc) for d in n.decays] == decays


def test_half_life_seconds(nucs):
    # unit conversions by hand: 8.75 ms; 22.4550 s; 717 ky and 5.2713 y with
    # 1 y = 365.2422 d (model assumption, see data.YEAR_S)
    y = 365.2422 * 86400
    assert nuc(nucs, 3, 11).half_life_s == pytest.approx(8.75e-3, rel=1e-12)
    assert nuc(nucs, 11, 21).half_life_s == pytest.approx(22.4550, rel=1e-12)
    assert nuc(nucs, 13, 26).half_life_s == pytest.approx(717e3 * y, rel=1e-12)
    assert nuc(nucs, 27, 60).half_life_s == pytest.approx(5.2713 * y, rel=1e-12)
    assert nuc(nucs, 92, 238).half_life_s == pytest.approx(4.469e9 * y, rel=1e-12)


def test_counts(nucs):
    # data-registry note: 3725 NUBASE2026 ground-state rows, of which 32F and
    # 33F are "non-exist"; AME2026 has 3723 nuclides.
    assert len(nucs) == 3723
    assert (9, 23) not in nucs and (9, 24) not in nucs


def test_year_length_does_not_move_any_half_life_bin(nucs):
    """The 1 y = 365.2422 d assumption cannot change any colour: no nuclide
    changes NNDC half-life bin if 365.25 d is used instead."""
    from nuclide_chart import nndc_colors as nc
    k = 365.25 / 365.2422
    for n in nucs.values():
        if n.half_life_s and n.half_life_unit.endswith("y"):
            assert nc.half_life_color(n.half_life_s) == nc.half_life_color(n.half_life_s * k), (n.Z, n.N)


def test_zero_values_drawn_as_nudat_does(nucs):
    """A value of exactly 0 is NuDat's unknown grey (getCellColor guard), except
    in this app's own mass-excess mode. rct2.mas26 prints S(n) of 36Na and 39Na
    as "-0#" (estimated, unbound); S(n) of the neutron and BE/A of n and 1H are
    0 (critic EXP-0009 m1)."""
    from nuclide_chart import chart as ch, nndc_colors as nc
    sn, _ = ch.colours(nucs, "sn")
    be, _ = ch.colours(nucs, "be_per_a")
    me, _ = ch.colours(nucs, "mass_excess")
    for zn in [(11, 25), (11, 28), (0, 1)]:        # 36Na, 39Na, n
        assert sn[zn] == nc.UNKNOWN, zn
    assert be[(0, 1)] == nc.UNKNOWN and be[(1, 0)] == nc.UNKNOWN
    assert me[(6, 6)] not in (nc.UNKNOWN, "#000000")   # 12C, Delta = 0
