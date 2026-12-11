"""python3 -m nuclide_chart                 -> local web UI
python3 -m nuclide_chart export ...       -> SVG file + run manifest (see --help)"""
import argparse
import datetime as _dt
import hashlib
import json
import platform
import sys
from pathlib import Path

from . import chart as ch
from . import branding as br
from . import data as dt
from . import measurements as ms
from . import server, svg


def export(argv):
    ap = argparse.ArgumentParser(prog="python3 -m nuclide_chart export",
                                 description="Write the chart as vector SVG plus <out>.manifest.json")
    ap.add_argument("--mode", default="halflife", choices=list(ch.MODES))
    ap.add_argument("--out", required=True)
    ap.add_argument("--region", default="", help="zmin,zmax,nmin,nmax (blank = whole chart)")
    ap.add_argument("--style", default="", help="JSON file with style overrides (keys of DEFAULT_STYLE)")
    ap.add_argument("--box-mm", type=float, default=None)
    ap.add_argument("--vmin", type=float, default=None)
    ap.add_argument("--vmax", type=float, default=None)
    ap.add_argument("--measurements", default=str(server.DEFAULT_MEAS))
    ap.add_argument("--no-overlay", action="store_true")
    ap.add_argument("--data-dir", default=None)
    a = ap.parse_args(argv)
    nucs, prov = dt.load(a.data_dir)
    prov["app_git"] = server.git_state(server.REPO)
    sym = {n.el: n.Z for n in nucs.values() if n.Z > 0}
    rows = ms.validate(ms.read(Path(a.measurements)), sym, set(nucs))
    style = json.loads(Path(a.style).read_text()) if a.style else {}
    if a.box_mm:
        style["box_mm"] = a.box_mm
    if a.no_overlay:
        style["overlay"] = False
    region = None
    if a.region:
        z0, z1, n0, n1 = (int(x) for x in a.region.split(","))
        region = {"zmin": z0, "zmax": z1, "nmin": n0, "nmax": n1}
    text = svg.render(nucs, a.mode, style, region, ms.stripes(rows, sym), a.vmin, a.vmax, prov, rows, br.available())
    out = Path(a.out)
    out.write_text(text)
    # Same fields as labkit.provenance.manifest (charter rule 7); labkit itself
    # is not imported so the app keeps to the standard library.
    man = {
        "created_utc": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"),
        "git": prov["app_git"], "python": sys.version.split()[0], "platform": platform.platform(),
        "packages": {}, "seed": None,
        "params": {"mode": a.mode, "region": region, "style": style, "vmin": a.vmin, "vmax": a.vmax,
                   "measurements": {"path": a.measurements, "rows": len(rows),
                                    "sha256": hashlib.sha256(Path(a.measurements).read_bytes()).hexdigest()
                                    if Path(a.measurements).exists() else None}},
        "data_versions": {k: v for k, v in prov.items() if k != "app_git"},
        "outputs": {str(out): hashlib.sha256(out.read_bytes()).hexdigest()},
    }
    Path(str(out) + ".manifest.json").write_text(json.dumps(man, indent=2, sort_keys=True, default=str) + "\n")
    print(f"wrote {out} ({out.stat().st_size / 1e6:.2f} MB) and {out}.manifest.json")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "export":
        export(sys.argv[2:])
    else:
        server.main()
