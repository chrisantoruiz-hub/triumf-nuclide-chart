"""Local web UI: stdlib HTTP server + one static page (canvas view).

  python3 -m nuclide_chart [--port 8767] [--measurements data/triumf_measurements.csv]
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import chart as ch
from . import data as dt
from . import branding as br
from . import measurements as ms
from . import pubs as pb
from . import svg

PKG = Path(__file__).resolve().parent
REPO = PKG.parent
STATIC = PKG / "static"
DEFAULT_MEAS = REPO / "data" / "triumf_measurements.csv"
_CTYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
           ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml"}


def git_state(repo: Path) -> dict:
    def run(*a):
        return subprocess.run(["git", "-C", str(repo), *a], capture_output=True, text=True).stdout.strip()
    try:
        return {"commit": run("rev-parse", "HEAD"), "branch": run("rev-parse", "--abbrev-ref", "HEAD"),
                "dirty": bool(run("status", "--porcelain"))}
    except OSError:
        return {"commit": None, "dirty": None}


class App:
    def __init__(self, meas_path: Path, data_dir=None):
        self.nucs, self.prov = dt.load(data_dir)
        self.prov["app_git"] = git_state(REPO)
        self.meas_path = Path(meas_path)
        self.sym = {n.el: n.Z for n in self.nucs.values() if n.Z > 0}
        self.lock = threading.Lock()
        self.rows = ms.validate(ms.read(self.meas_path), self.sym, set(self.nucs))

    def stripes(self, refereed_only=False):
        return ms.stripes(ms.refereed_rows(self.rows) if refereed_only else self.rows, self.sym)

    def stripe_json(self):
        key = lambda d: {f"{z}_{n}": t for (z, n), t in d.items()}
        return {"stripes": key(self.stripes()), "stripes_refereed": key(self.stripes(True))}

    def nuclide_json(self):
        out = []
        for n in self.nucs.values():
            t = ch.box_text(n, max_decay_lines=None)
            out.append({
                "Z": n.Z, "N": n.N, "A": n.A, "sym": t["sym"],
                "jpi": ch.jpi_text(n), "hl": ch.half_life_text(n), "hl_est": n.half_life_est,
                "abund": ch.abundance(n), "decays": ch.decay_lines(n, None),
                "mass_uu": n.atomic_mass_uu, "mass_unc_uu": n.atomic_mass_unc_uu, "mass_est": n.atomic_mass_est,
                "me": n.mass_excess_kev, "me_unc": n.mass_excess_unc_kev, "me_est": n.mass_excess_est,
                "bea": n.be_per_a_kev, "bea_unc": n.be_per_a_unc_kev, "bea_est": n.be_per_a_est,
                "sn": n.sn_kev, "sn_unc": n.sn_unc_kev, "sn_est": n.sn_est,
                "sp": n.sp_kev, "sp_unc": n.sp_unc_kev, "sp_est": n.sp_est,
                "s2n": n.s2n_kev, "s2n_unc": n.s2n_unc_kev, "s2n_est": n.s2n_est,
            })
        return out


def _region(q):
    r = {}
    for k in ("zmin", "zmax", "nmin", "nmax"):
        v = q.get(k, [""])[0]
        if v != "":
            r[k] = int(v)
    return r or None


def _opt_float(q, k):
    v = q.get(k, [""])[0]
    return float(v) if v != "" else None


def make_handler(app: App):
    class H(BaseHTTPRequestHandler):
        def log_message(self, fmt, *a):
            sys.stderr.write("%s %s\n" % (self.address_string(), fmt % a))

        def _send(self, code, body, ctype="application/json", extra=None):
            if isinstance(body, (dict, list)):
                body = json.dumps(body, default=str)
            if isinstance(body, str):
                body = body.encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _body(self):
            n = int(self.headers.get("Content-Length", 0))
            return json.loads(self.rfile.read(n) or b"{}")

        def do_GET(self):
            u = urlparse(self.path)
            q = parse_qs(u.query)
            try:
                if u.path in ("/", "/index.html"):
                    return self._static("index.html")
                if u.path.startswith("/static/"):
                    return self._static(u.path[len("/static/"):])
                if u.path == "/api/meta":
                    return self._send(200, {
                        "modes": {k: {"label": v[0], "title": v[1], "unit": v[3]} for k, v in ch.MODES.items()},
                        "types": [{"key": k, "label": l, "color": c} for k, l, c in ms.TYPES],
                        "style": svg.DEFAULT_STYLE, "provenance": app.prov,
                        "measurements_file": str(app.meas_path),
                        "branding": {k: {"w": v["w"], "h": v["h"]} for k, v in br.available().items()}})
                if u.path == "/api/nuclides":
                    return self._send(200, app.nuclide_json())
                if u.path == "/api/colors":
                    mode = q.get("mode", ["halflife"])[0]
                    if mode not in ch.MODES:
                        return self._send(400, {"error": f"unknown mode {mode}"})
                    cols, legend = ch.colours(app.nucs, mode, _region(q), _opt_float(q, "vmin"),
                                              _opt_float(q, "vmax"), q.get("est", ["1"])[0] == "1")
                    return self._send(200, {"colors": {f"{z}_{n}": c for (z, n), c in cols.items()},
                                            "legend": legend})
                if u.path == "/api/layout":
                    st = json.loads(q.get("style", ["{}"])[0])
                    st = {**svg.DEFAULT_STYLE, **st}
                    with app.lock:
                        rows = list(app.rows)
                    return self._send(200, pb.decorations(app.nucs, rows, _region(q), st, br.available()))
                if u.path.startswith("/brand/"):
                    imgs = br.available()
                    name = u.path[len("/brand/"):].removesuffix(".png")
                    if name not in imgs:
                        return self._send(404, {"error": "not found"})
                    return self._send(200, imgs[name]["path"].read_bytes(), "image/png")
                if u.path == "/api/measurements":
                    with app.lock:
                        return self._send(200, {"rows": app.rows, "path": str(app.meas_path), **app.stripe_json()})
                return self._send(404, {"error": "not found"})
            except Exception as e:  # report, don't crash the server
                return self._send(500, {"error": f"{type(e).__name__}: {e}"})

        def do_PUT(self):
            if urlparse(self.path).path != "/api/measurements":
                return self._send(404, {"error": "not found"})
            try:
                rows = ms.validate(self._body().get("rows", []), app.sym, set(app.nucs))
            except ValueError as e:
                return self._send(400, {"error": str(e)})
            with app.lock:
                ms.write(app.meas_path, rows)
                app.rows = ms.validate(ms.read(app.meas_path), app.sym, set(app.nucs))
                return self._send(200, {"rows": app.rows, "path": str(app.meas_path), **app.stripe_json()})

        def do_POST(self):
            if urlparse(self.path).path != "/api/export.svg":
                return self._send(404, {"error": "not found"})
            try:
                b = self._body()
                mode = b.get("mode", "halflife")
                if mode not in ch.MODES:
                    raise ValueError(f"unknown mode {mode}")
                with app.lock:
                    stripes = app.stripes()
                    rows = list(app.rows)
                text = svg.render(app.nucs, mode, b.get("style"), b.get("region") or None, stripes,
                                  b.get("vmin"), b.get("vmax"), app.prov, rows, br.available())
            except ValueError as e:
                return self._send(400, {"error": str(e)})
            return self._send(200, text, "image/svg+xml",
                              {"Content-Disposition": f'attachment; filename="nuclide-chart-{mode}.svg"'})

        def _static(self, name):
            p = (STATIC / name).resolve()
            if STATIC not in p.parents or not p.is_file():
                return self._send(404, {"error": "not found"})
            return self._send(200, p.read_bytes(), _CTYPES.get(p.suffix, "application/octet-stream"))

    return H


def main(argv=None):
    ap = argparse.ArgumentParser(description="Chart of nuclides (AME2026 + NUBASE2026), local web UI")
    ap.add_argument("--port", type=int, default=8767)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--measurements", default=str(DEFAULT_MEAS), help="TRIUMF measurement CSV")
    ap.add_argument("--data-dir", default=None, help="lab knowledge/data directory")
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args(argv)
    app = App(Path(a.measurements), a.data_dir)
    srv = ThreadingHTTPServer((a.host, a.port), make_handler(app))
    url = f"http://{a.host}:{a.port}/"
    print(f"nuclide-chart: {len(app.nucs)} nuclides; measurements {app.meas_path}; {url}", flush=True)
    if not a.no_browser:
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
