"""Read AME2026 and NUBASE2026 into one record per ground-state nuclide.

Sources (hash-pinned, registered in lab/knowledge/data-registry.yaml):
  ame2026-mass   mass.mas26.txt  W.J. Huang et al., Chin. Phys. C 50, 120002/120003 (2026)
  ame2026-rct2   rct2.mas26.txt  same evaluation; S(n), S(p)
  nubase2026     nubase.mas26.txt F.G. Kondev et al., Chin. Phys. C 50, 120001 (2026)

Kinds of quantity (charter rule 2):
  mass excess, BE/A, atomic mass, S(n), S(p)  -> evaluation (AME2026, as printed)
  half-life, J^pi, decay modes and branchings  -> evaluation (NUBASE2026, as printed)
  S(2n)                                        -> DERIVED here from AME2026 mass
      excesses, because rct1.mas26 (which tabulates S(2n)) is not on disk.
  half-life in seconds                          -> derived; 1 y = 365.2422 d is a
      MODEL ASSUMPTION (see YEAR_S), not read from the NUBASE2026 file.

Column positions were measured on the 2026 data rows, not taken from the header
format lines (the 2026 rows are narrower than those lines; critic EXP-0007 M1).
Every AME row is cross-checked against its whitespace tokens so a column shift
stops the program instead of producing wrong numbers.
"""
from __future__ import annotations

import hashlib
import math
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

SHA256 = {
    "ame2026-mass": "31b5d160f0680dc1df4eafa36f01bfcb7777d5144a7e37321244b42c330b2f39",
    "ame2026-rct2": "2a03bb7795d98a1dc209a01ed0a0e79bccc67fa5e9fbeef3dc78d2748a4a49ac",
    "nubase2026": "59844e2a4b4f4e54e467912fb76ad6d589b4866b5e4aad537b12ecdea8305c4b",
}
RELPATH = {
    "ame2026-mass": "ame2026/mass.mas26.txt",
    "ame2026-rct2": "ame2026-rct/rct2.mas26.txt",
    "nubase2026": "nubase2026/nubase.mas26.txt",
}
VERSIONS = {"ame2026-mass": "AME2026", "ame2026-rct2": "AME2026", "nubase2026": "NUBASE2026"}

# MODEL ASSUMPTION: Julian-style tropical year used to turn NUBASE "y" into s.
# Not stated in the NUBASE2026 ASCII file. The half-life colour bins are whole
# decades, so the choice matters only within ~1e-5 relative of a bin edge;
# tests/test_data.py checks that no nuclide changes bin between 365.2422 d and
# 365.25 d.
YEAR_S = 365.2422 * 86400.0
_UNIT_S = {
    "ys": 1e-24, "zs": 1e-21, "as": 1e-18, "fs": 1e-15, "ps": 1e-12, "ns": 1e-9,
    "us": 1e-6, "ms": 1e-3, "s": 1.0, "m": 60.0, "h": 3600.0, "d": 86400.0,
}
_YEAR_PREFIX = {"y": 1.0, "ky": 1e3, "My": 1e6, "Gy": 1e9, "Ty": 1e12, "Py": 1e15,
                "Ey": 1e18, "Zy": 1e21, "Yy": 1e24}

ELEMENTS_FALLBACK = None  # symbols come from the AME rows themselves


def find_data_dir() -> Path:
    """$NUCLIDE_CHART_DATA, else the first `lab/knowledge/data` found in a parent
    directory of this package (works from the main clone and from worktrees)."""
    env = os.environ.get("NUCLIDE_CHART_DATA")
    if env:
        return Path(env)
    for p in Path(__file__).resolve().parents:
        cand = p / "lab" / "knowledge" / "data"
        if (cand / RELPATH["ame2026-mass"]).exists():
            return cand
    raise FileNotFoundError(
        "AME2026/NUBASE2026 files not found; set NUCLIDE_CHART_DATA to the lab's knowledge/data directory")


def check_hashes(data_dir: Path) -> dict:
    out = {}
    for key, rel in RELPATH.items():
        path = data_dir / rel
        got = hashlib.sha256(path.read_bytes()).hexdigest()
        if got != SHA256[key]:
            raise ValueError(f"sha256 mismatch for {path}: {got} (expected {SHA256[key]})")
        out[key] = {"version": VERSIONS[key], "sha256": got, "path": str(path)}
    return out


def _num(s: str):
    """AME/NUBASE number -> (value, estimated). '#' replaces the decimal point
    (AME) or follows the number (NUBASE). '*' or blank -> (None, False)."""
    s = s.strip()
    if not s or s == "*":
        return None, False
    est = "#" in s
    if est and "." not in s:
        i = s.index("#")
        s = s[:i] + ("." + s[i + 1:] if i < len(s) - 1 else "")
    else:
        s = s.replace("#", "")
    return float(s), est


@dataclass
class Decay:
    mode: str          # NUBASE mode text, e.g. "B-", "B-n", "A", "IS" (abundance)
    op: str            # "=", "~", "<", ">", "?" ...
    value: str         # as printed, e.g. "86.3" ("" if none)
    unc: str           # as printed, e.g. "9" ("" if none)


@dataclass
class Nuclide:
    Z: int
    N: int
    A: int
    el: str
    mass_excess_kev: float | None = None
    mass_excess_unc_kev: float | None = None
    mass_excess_est: bool = False
    be_per_a_kev: float | None = None
    be_per_a_unc_kev: float | None = None
    be_per_a_est: bool = False
    atomic_mass_uu: float | None = None      # micro-u, as printed by AME
    atomic_mass_unc_uu: float | None = None
    atomic_mass_est: bool = False
    sn_kev: float | None = None
    sn_unc_kev: float | None = None
    sn_est: bool = False
    sp_kev: float | None = None
    sp_unc_kev: float | None = None
    sp_est: bool = False
    s2n_kev: float | None = None             # DERIVED from mass excesses
    s2n_unc_kev: float | None = None
    s2n_est: bool = False
    half_life_text: str = ""                 # as printed, e.g. "717" ; "stbl"
    half_life_unit: str = ""                 # e.g. "ky"
    half_life_unc: str = ""
    half_life_s: float | None = None
    half_life_qual: str = ""                 # ">", "<", "~" or ""
    half_life_est: bool = False
    stable: bool = False
    jpi: str = ""
    decays: list = field(default_factory=list)

    @property
    def key(self) -> str:
        return f"{self.A}_{self.Z}"


def read_ame_mass(path: Path) -> dict:
    """{(Z, N): dict} from mass.mas26.txt.

    Fixed-width slices (0-based, measured on the 2026 rows): N [4:9], Z [9:14],
    A [14:19], El [20:23], mass excess [28:42], its uncertainty [42:54]. BE/A and
    the atomic mass are taken from the whitespace tokens: BE/A and its uncertainty
    follow the mass-excess pair; the atomic mass is the last three tokens
    ("15 994914.61902 0.00044" = 15 994914.61902(44) micro-u for 16O;
    the first token is the integer part in u)."""
    lines = path.read_text().splitlines()
    start = next(i for i, l in enumerate(lines) if l.startswith("1N-Z")) + 2
    out = {}
    for l in lines[start:]:
        if len(l) < 54 or not l[1:4].strip():
            continue
        t = l[1:].split()
        rest = t[5:]
        k = 0 if rest[0].replace("#", "").replace(".", "").lstrip("-").isdigit() else 1
        if (l[4:9].strip(), l[9:14].strip(), l[14:19].strip(), l[28:42].strip(), l[42:54].strip()) != \
                (t[1], t[2], t[3], rest[k], rest[k + 1]):
            raise ValueError(f"AME row does not fit the expected columns: {l[:70]!r}")
        N, Z, A = int(l[4:9]), int(l[9:14]), int(l[14:19])
        if N + Z != A:
            raise ValueError(f"N+Z != A in AME row {l[:40]!r}")
        me, me_est = _num(l[28:42])
        dme, dme_est = _num(l[42:54])
        be, be_est = _num(rest[k + 2])
        dbe, _ = _num(rest[k + 3])
        am_int, am_frac, am_unc = t[-3], t[-2], t[-1]
        if not am_int.isdigit() or abs(int(am_int) - A) > 1:
            raise ValueError(f"atomic-mass integer part is not within 1 of A in {l[:70]!r}")
        frac, frac_est = _num(am_frac)
        dam, dam_est = _num(am_unc)
        out[(Z, N)] = dict(
            A=A, el=l[20:23].strip(),
            mass_excess_kev=me, mass_excess_unc_kev=dme, mass_excess_est=me_est or dme_est,
            be_per_a_kev=be, be_per_a_unc_kev=dbe, be_per_a_est=be_est,
            atomic_mass_uu=int(am_int) * 1e6 + frac, atomic_mass_unc_uu=dam,
            atomic_mass_est=frac_est or dam_est,
        )
    return out


def read_ame_rct2(path: Path) -> dict:
    """{(Z, N): dict} with S(n), S(p) from rct2.mas26.txt.

    Fixed-width slices (0-based, measured on the 2026 rows, which print 2
    decimals and are narrower than the header's f12.4,f10.4): A [1:4], El [5:8],
    Z [8:11], S(n) [12:22], dS(n) [22:30], S(p) [30:40], dS(p) [40:48].
    '*' = not calculable."""
    lines = path.read_text().splitlines()
    start = next(i for i, l in enumerate(lines) if l.startswith("1 A  elt")) + 2
    out = {}
    for l in lines[start:]:
        if len(l) < 20 or not l[1:4].strip().isdigit():
            continue
        A, Z = int(l[1:4]), int(l[8:11])
        rec = {}
        for name, a, b, c in (("sn", 12, 22, 30), ("sp", 30, 40, 48)):
            vtxt, utxt = l[a:b], l[b:c]
            if vtxt.strip() == "*":
                if utxt.strip():
                    raise ValueError(f"rct2: '*' with an uncertainty in {l[:60]!r}")
                rec[name] = (None, None, False)
                continue
            v, e1 = _num(vtxt)
            u, e2 = _num(utxt)
            if v is None or u is None:
                raise ValueError(f"rct2 row does not fit the expected columns: {l[:60]!r}")
            rec[name] = (v, u, e1 or e2)
        out[(Z, A - Z)] = rec
    return out


_HL_RE = re.compile(r"^([<>~]?)\s*([0-9.]+)(#?)$")
_BR_RE = re.compile(r"^(.+?)\s*(<=|>=|=|~|<|>|\?)\s*(.*)$")


def read_nubase(path: Path) -> dict:
    """{(Z, N): dict} for NUBASE2026 ground states (i = 0) that exist.

    Columns (1-based, from the file header, valid for the 2026 rows): A 1-3,
    ZZZi 5-8, half-life 70-78, unit 79-80, dT 82-88, J^pi 89-102, BR 120-209.
    Rows marked "non-exist" (32F, 33F) are skipped."""
    out = {}
    for l in path.read_text().splitlines():
        if l.startswith("#") or len(l) < 42 or l[7] != "0":
            continue
        if "non-exist" in l[42:65]:
            continue
        A, Z = int(l[0:3]), int(l[4:7])
        hl = l[69:78].strip()
        rec = dict(hl_text=hl, hl_unit=l[78:80].strip(), hl_unc=l[81:88].strip(),
                   jpi=l[88:102].strip(), decays=[])
        br = l[119:209].strip() if len(l) > 119 else ""
        for part in filter(None, (p.strip() for p in br.split(";"))):
            m = _BR_RE.match(part)
            if not m:
                rec["decays"].append(Decay(part, "", "", ""))
                continue
            mode, op, tail = m.groups()
            vals = tail.split()
            rec["decays"].append(Decay(mode.strip(), op, vals[0] if vals else "",
                                       vals[1] if len(vals) > 1 else ""))
        if (Z, A - Z) in out:
            raise ValueError(f"duplicate NUBASE ground state {A} {Z}")
        out[(Z, A - Z)] = rec
    return out


def half_life_seconds(text: str, unit: str):
    """NUBASE half-life field -> (seconds | None, qualifier, estimated, stable)."""
    if text == "stbl":
        return None, "", False, True
    if not text:
        return None, "", False, False
    m = _HL_RE.match(text.replace(" ", ""))
    if not m:
        raise ValueError(f"unparsed NUBASE half-life {text!r}")
    qual, num, est = m.groups()
    v = float(num)
    if unit in _UNIT_S:
        s = v * _UNIT_S[unit]
    elif unit in _YEAR_PREFIX:
        s = v * _YEAR_PREFIX[unit] * YEAR_S
    else:
        raise ValueError(f"unknown NUBASE half-life unit {unit!r}")
    return s, qual, bool(est), False


def load(data_dir: Path | None = None) -> tuple[dict, dict]:
    """Return ({(Z, N): Nuclide}, provenance). Nuclides are the NUBASE2026
    ground states that exist; all have an AME2026 entry (checked)."""
    data_dir = Path(data_dir) if data_dir else find_data_dir()
    prov = check_hashes(data_dir)
    ame = read_ame_mass(data_dir / RELPATH["ame2026-mass"])
    rct = read_ame_rct2(data_dir / RELPATH["ame2026-rct2"])
    nub = read_nubase(data_dir / RELPATH["nubase2026"])
    missing = set(nub) - set(ame)
    if missing:
        raise ValueError(f"NUBASE ground states without AME2026 masses: {sorted(missing)[:5]}")
    neutron = ame[(0, 1)]
    out = {}
    for (Z, N), nb in nub.items():
        a = ame[(Z, N)]
        nuc = Nuclide(Z=Z, N=N, A=a["A"], el=a["el"])
        for k in ("mass_excess_kev", "mass_excess_unc_kev", "mass_excess_est", "be_per_a_kev",
                  "be_per_a_unc_kev", "be_per_a_est", "atomic_mass_uu", "atomic_mass_unc_uu",
                  "atomic_mass_est"):
            setattr(nuc, k, a[k])
        r = rct.get((Z, N))
        if r:
            nuc.sn_kev, nuc.sn_unc_kev, nuc.sn_est = r["sn"]
            nuc.sp_kev, nuc.sp_unc_kev, nuc.sp_est = r["sp"]
        # DERIVED: S(2n)(Z,N) = Delta(Z,N-2) + 2 Delta(n) - Delta(Z,N).
        # Uncertainty in quadrature, IGNORING the AME covariances (AME's own
        # S(2n) in rct1.mas26 includes them), so it is approximate.
        b = ame.get((Z, N - 2))
        if b is not None and N >= 2:
            nuc.s2n_kev = b["mass_excess_kev"] + 2 * neutron["mass_excess_kev"] - a["mass_excess_kev"]
            nuc.s2n_unc_kev = math.sqrt(b["mass_excess_unc_kev"] ** 2 + a["mass_excess_unc_kev"] ** 2
                                        + (2 * neutron["mass_excess_unc_kev"]) ** 2)
            nuc.s2n_est = a["mass_excess_est"] or b["mass_excess_est"]
        nuc.half_life_text, nuc.half_life_unit, nuc.half_life_unc = nb["hl_text"], nb["hl_unit"], nb["hl_unc"]
        (nuc.half_life_s, nuc.half_life_qual, nuc.half_life_est,
         nuc.stable) = half_life_seconds(nb["hl_text"], nb["hl_unit"])
        nuc.jpi = nb["jpi"]
        nuc.decays = nb["decays"]
        out[(Z, N)] = nuc
    prov["derived"] = {
        "s2n": "Delta(Z,N-2) + 2 Delta(n) - Delta(Z,N) from ame2026-mass; uncertainties in quadrature without AME covariances",
        "half_life_s": "1 y = 365.2422 d (model assumption, not read from NUBASE2026)",
    }
    return out, prov
