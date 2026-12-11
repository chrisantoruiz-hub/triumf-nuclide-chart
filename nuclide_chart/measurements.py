"""TRIUMF measured-isotope list: a versionable CSV that the app's dialog edits.

One row per study. Columns:
  nuclide    e.g. 26Al, 21Na, 1n (mass number then element symbol)
  type       one of TYPES below
  facility   free text (e.g. DRAGON, TITAN, GRIFFIN, TRINAT, TIGRESS, EMMA, IRIS)
  year       free text, optional
  reference  DOI / arXiv / experiment number, optional
  notes      free text, optional
Several rows may name the same nuclide; each distinct type becomes one stripe.
"""
from __future__ import annotations

import csv
import html
import io
import os
import re
import tempfile
from pathlib import Path

FIELDS = ["nuclide", "type", "facility", "year", "reference", "notes"]

# Order = stripe order, top to bottom. Default colours: Okabe & Ito
# colour-universal-design palette (also in B. Wong, Nat. Methods 8, 441 (2011),
# Fig. 2), chosen to stay distinguishable under the common colour-vision
# deficiencies. Yellow and black are left out because NNDC uses them.
#
# The four types after "iris" were added (a fifth, "other reactions", was later
# merged into "scattering") when the TRIUMF publication list
# (2000-2026) was entered. Okabe & Ito has no colours left, so they use Paul
# Tol's colour-blind-safe "muted" scheme (P. Tol, "Colour Schemes", SRON
# technical note SRON/EPS/TN/09-002, 2021), again leaving out its yellow-like
# sand. All colours can be changed in the app.
TYPES = [
    ("mass", "Mass measurement", "#D55E00"),
    ("decay", "Decay spectroscopy", "#0072B2"),
    ("dragon_pg", "DRAGON proton radiative capture", "#CC79A7"),
    ("dragon_ag", "DRAGON alpha radiative capture", "#E69F00"),
    ("transfer", "Nucleon transfer at TIGRESS or EMMA", "#009E73"),
    ("iris", "IRIS scattering or transfer", "#56B4E9"),
    ("coulex", "Coulomb excitation", "#332288"),
    ("inbeam", "In-beam spectroscopy / lifetimes (fusion-evap., DSAM, TIP)", "#882255"),
    ("laser", "Laser spectroscopy or atom traps", "#999933"),
    ("scattering", "Elastic/inelastic scattering or reactions", "#44AA99"),
]
TYPE_KEYS = [t[0] for t in TYPES]

_NUC_RE = re.compile(r"^\s*(\d+)\s*([A-Za-z]{1,3})\s*$")


def parse_nuclide(text: str, symbol_to_z: dict) -> tuple[int, int]:
    """'26Al' -> (Z, N). Raises ValueError for unknown symbols."""
    m = _NUC_RE.match(text)
    if not m:
        raise ValueError(f"nuclide {text!r}: write mass number then symbol, e.g. 26Al")
    A, raw = int(m.group(1)), m.group(2)
    if raw == "n":                       # lower-case n is the neutron ("1n"); "15N" is nitrogen
        return 0, A
    sym = raw[0].upper() + raw[1:].lower()
    if sym not in symbol_to_z:
        raise ValueError(f"nuclide {text!r}: unknown element symbol {sym!r}")
    Z = symbol_to_z[sym]
    return Z, A - Z


def validate(rows: list[dict], symbol_to_z: dict, known: set | None = None) -> list[dict]:
    """Normalise rows; raise ValueError listing every bad row."""
    out, errors = [], []
    for i, r in enumerate(rows, 1):
        r = {k: str(r.get(k, "") or "").strip() for k in FIELDS}
        if not r["nuclide"] and not r["type"]:
            continue
        try:
            Z, N = parse_nuclide(r["nuclide"], symbol_to_z)
            if known is not None and (Z, N) not in known:
                raise ValueError(f"nuclide {r['nuclide']!r} is not in AME2026/NUBASE2026")
            if r["type"] not in TYPE_KEYS:
                raise ValueError(f"type {r['type']!r} is not one of {', '.join(TYPE_KEYS)}")
        except ValueError as e:
            errors.append(f"row {i}: {e}")
            continue
        out.append(r)
    if errors:
        raise ValueError("; ".join(errors))
    return out


def read(path: Path) -> list[dict]:
    path = Path(path)
    if not path.exists():
        return []
    with path.open(newline="") as f:
        lines = [l for l in f if not l.lstrip().startswith("#")]
    rd = csv.DictReader(io.StringIO("".join(lines)))
    if rd.fieldnames and [h.strip() for h in rd.fieldnames] != FIELDS:
        raise ValueError(f"{path}: header must be {','.join(FIELDS)}")
    return [{k: (v or "").strip() for k, v in r.items() if k} for r in rd]


def write(path: Path, rows: list[dict]) -> None:
    """Write sorted rows atomically (stable order keeps git diffs small)."""
    path = Path(path)
    rows = sorted(rows, key=lambda r: (r["nuclide"], TYPE_KEYS.index(r["type"]), r["facility"],
                                       r["year"], r["reference"], r["notes"]))
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=FIELDS, lineterminator="\n")
    w.writeheader()
    for r in rows:
        w.writerow({k: r.get(k, "") for k in FIELDS})
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".meas-", suffix=".csv")
    with os.fdopen(fd, "w") as f:
        f.write(buf.getvalue())
    os.replace(tmp, path)


# Refereed journals, matched by the start of each citation (the reference field
# holds one or more papers joined by "; "). Conference proceedings (EPJ Web
# Conf., J. Phys. Conf. Ser., AIP volumes, JPS Conf. Proc., Physics Procedia,
# EPJ A Supplement), meeting abstracts (APS) and Hyperfine Interactions (mostly
# conference papers) are not on the list. A PI decision; edit here to change it.
REFEREED_JOURNALS = (
    "Phys. Rev. C ", "Phys. Rev. Lett. ", "Phys. Lett. B ", "Eur. Phys. J. A ", "Nucl. Phys. A ",
    "Nucl. Instrum. Methods A ", "Nucl. Instrum. Methods B ", "Physical Review A ", "J. Phys. G ", "J. Phys. B ",
    "Nature ", "New Journal of Physics ", "Astrophys. J. ", "Annalen Phys. ", "Frontiers in Physics ",
    "Physics of Particles and Nuclei ",
)


def split_refs(reference: str) -> list[str]:
    """Papers in a reference field ('; '-joined); HTML entities decoded first."""
    return [p.strip() for p in html.unescape(reference).split("; ") if p.strip()]


def is_refereed(ref: str) -> bool:
    return ref.strip().startswith(REFEREED_JOURNALS)


def refereed_rows(rows: list[dict]) -> list[dict]:
    """Rows with their references cut to refereed journal papers; rows left with
    none are dropped (so their stripe disappears too)."""
    out = []
    for r in rows:
        refs = [p for p in split_refs(r["reference"]) if is_refereed(p)]
        if refs:
            out.append({**r, "reference": "; ".join(refs)})
    return out


def stripes(rows: list[dict], symbol_to_z: dict) -> dict:
    """{(Z, N): [type, ...]} distinct types per nuclide, in TYPES order."""
    out: dict = {}
    for r in rows:
        Z, N = parse_nuclide(r["nuclide"], symbol_to_z)
        out.setdefault((Z, N), set()).add(r["type"])
    return {k: [t for t in TYPE_KEYS if t in v] for k, v in out.items()}
