"""Optional logo (top left) and tagline (bottom right) drawn on the chart.

The images are PNG files in ``<repo>/branding/`` (``logo.png``, ``tagline.png``),
kept out of git (see .gitignore); without them nothing is drawn. Positions are
in the same chart units as the publications legend (``x`` in N, ``u`` in Z to
the box top), so the canvas and the SVG export place them alike. Note that the
SVG embeds the PNGs, so these two elements are raster, unlike the rest.
"""
from __future__ import annotations

import base64
import struct
from pathlib import Path

DIR = Path(__file__).resolve().parent.parent / "branding"
NAMES = ("logo", "tagline")


def available(directory: Path = DIR) -> dict:
    """{name: {"path", "w", "h"}} for PNGs present (size from the IHDR chunk)."""
    out = {}
    for name in NAMES:
        p = Path(directory) / f"{name}.png"
        if not p.is_file():
            continue
        head = p.read_bytes()[:24]
        if head[:8] != b"\x89PNG\r\n\x1a\n" or head[12:16] != b"IHDR":
            continue
        w, h = struct.unpack(">II", head[16:24])
        out[name] = {"path": p, "w": w, "h": h}
    return out


def data_uri(info: dict) -> str:
    return "data:image/png;base64," + base64.b64encode(Path(info["path"]).read_bytes()).decode("ascii")


def layout(bounds: tuple, st: dict, imgs: dict, right_edge: float | None = None) -> list[dict]:
    """bounds = (zmin, zmax, nmin, nmax) of the drawn region; st needs logo_width and
    tagline_width (box units). The logo's top-left sits at the chart's top-left
    corner (left of the element-symbol column); the tagline's bottom-right at the
    chart's bottom-right, or at ``right_edge`` if legend columns extend further."""
    zmin, zmax, nmin, nmax = bounds
    out = []
    if "logo" in imgs and st.get("logo_width", 0) > 0:
        i = imgs["logo"]
        w = float(st["logo_width"])
        out.append({"name": "logo", "x": nmin - 1.8, "u": zmax + 1, "w": w, "h": w * i["h"] / i["w"]})
    if "tagline" in imgs and st.get("tagline_width", 0) > 0:
        i = imgs["tagline"]
        w = float(st["tagline_width"])
        h = w * i["h"] / i["w"]
        r = max(nmax + 1, right_edge or 0)
        out.append({"name": "tagline", "x": r - w, "u": zmin + h, "w": w, "h": h})
    return out


def logo_bottom(items: list[dict]) -> float | None:
    """u of the logo's lower edge (the publications legend starts below it)."""
    for it in items:
        if it["name"] == "logo":
            return it["u"] - it["h"]
    return None
