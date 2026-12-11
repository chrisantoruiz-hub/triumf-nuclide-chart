# triumf-nuclide-chart

A chart of the nuclides (Z vs N) drawn from **AME2026** and **NUBASE2026**, using the colour scheme of the NNDC NuDat 3 chart. It includes an overlay for isotopes measured at TRIUMF and exports vector SVG for large-format printing.

Part of the lab suite. The lab charter's scientific-integrity rules apply: `../lab/CLAUDE.md`.

## Run

```bash
git clone https://github.com/chrisantoruiz-hub/triumf-nuclide-chart.git
cd triumf-nuclide-chart
# get the three data files first (next section), then:
python3 -m nuclide_chart                 # opens http://127.0.0.1:8767/
python3 -m nuclide_chart --no-browser --port 8767 --measurements data/triumf_measurements.csv
```

The app needs Python ≥ 3.10 and the standard library only. Tests need `pytest`.

### Getting the data

The app does not ship the evaluation files. Download these three from the IAEA mirror of the Atomic Mass Data Center into one folder, with this layout:

```
<data>/ame2026/mass.mas26.txt        https://www-nds.iaea.org/amdc/ame2026/mass.mas26.txt
<data>/ame2026-rct/rct2.mas26.txt    https://www-nds.iaea.org/amdc/ame2026/rct2.mas26.txt
<data>/nubase2026/nubase.mas26.txt   https://www-nds.iaea.org/amdc/ame2026/nubase.mas26.txt
```

Then point the app at that folder:

```bash
export NUCLIDE_CHART_DATA=/path/to/<data>
```

Without `NUCLIDE_CHART_DATA`, the app looks for a `lab/knowledge/data` folder in a parent directory, which is where the author's lab environment keeps them. All three files are sha256-pinned (`nuclide_chart/data.py`, `SHA256`), and the app refuses to start if a hash does not match, so a later revision of a file is detected rather than silently used.

Please cite the evaluations when you use the chart:
- AME2026: W.J. Huang et al., Chin. Phys. C 50, 120002 and 120003 (2026), doi:10.1088/1674-1137/aebcec.
- NUBASE2026: F.G. Kondev et al., Chin. Phys. C 50, 120001 (2026), doi:10.1088/1674-1137/aebced.

## Features

- **Colour by** half-life, BE/A, mass excess, S(p), S(n) or S(2n), using NNDC NuDat 3 colours. They are ported from NNDC's own `Colors.js` and checked against its output: see `docs/nndc-colour-scale.md`.
- **Zoom and box detail:** scroll to zoom and drag to pan. At about 22 px per box the nuclide label appears. At about 90 px the box adds J^π, half-life (or "Stable" with abundance), decay modes with branchings, and atomic mass in u. Click a box for every value with its uncertainty.
- **TRIUMF overlay:** a nuclide with one study type is filled in that colour. Several types split the box into horizontal stripes in a fixed order:
  1. mass measurement;
  2. decay spectroscopy;
  3. DRAGON proton radiative capture;
  4. DRAGON alpha radiative capture;
  5. nucleon transfer at TIGRESS or EMMA;
  6. IRIS scattering or transfer;
  7. Coulomb excitation;
  8. in-beam spectroscopy and lifetimes (fusion-evaporation, DSAM, TIP);
  9. laser spectroscopy or atom traps (incl. TRINAT and the Fr trapping facility);
  10. elastic/inelastic scattering or reactions (incl. TUDA, EMMA and DRAGON heavy-ion).

  Each type has its own checkbox, and "Overlay all" switches every type on or off. A nuclide whose types are all switched off is drawn as unmeasured. Unmeasured boxes fade toward white so the overlay stands out. "TRIUMF measurements…" opens a table dialog with one row per study.
- **Refereed journals only:** a checkbox in the TRIUMF overlay section keeps only papers in refereed journals, on screen and in exports. Conference proceedings (EPJ Web Conf., J. Phys. Conf. Ser., AIP volumes, JPS Conf. Proc., Physics Procedia, EPJ A Supplement), APS meeting abstracts and Hyperfine Interactions are dropped. A study with no journal paper loses its stripe, and the publications legend lists only journal papers. The journal list is `REFEREED_JOURNALS` in `measurements.py`.
- **Publications legend:** the "Publications legend" button lists the publications behind the overlay in the chart's two empty triangles: above the proton drip line (top left) first, then below the neutron drip line (bottom right). They are grouped by study type, one line per paper with its beam isotopes, e.g. "²⁴Ne, ²⁵Ne, ²⁶Ne (TITAN) Nucl. Phys. A 1033, 122636 (2023)". It lists only the types switched on and only nuclides in the selected region. With "Fit text to the empty space" (on by default) the text is the largest size at which everything fits; for the full chart that is about 0.9 of a box, or about 17 pt on A0 landscape. With it off, or when the region leaves too little room, the "Publications font" style setting is used and columns that do not fit go to the right of the chart. Text widths are estimated (no font metrics in the standard library); in Helvetica the longest line uses about 90% of its column. The legend is included in SVG and PNG exports.
- **Closed shells:** double lines along the rows Z = 2, 8, 20, 28, 50, 82 and the columns N = 2, 8, 20, 28, 50, 82, 126 (the conventional spherical magic numbers), on screen and in exports. A checkbox under the colour legend turns them off; line width and colour are style settings.
- **Logo and tagline (optional):** if `branding/logo.png` and `branding/tagline.png` exist, the logo is drawn at the top left of the chart and the tagline at the bottom right, on screen and in exports. They can be switched off under Export and resized under Style. The `branding/` folder is not in git, so a fresh clone draws neither. In an SVG export these two images are embedded PNGs; everything else stays vector.
- **Persistence:** the measurement list is kept in `data/triumf_measurements.csv` with columns `nuclide,type,facility,year,reference,notes`. The `nuclide` is the beam isotope, and `reference` may hold several papers separated by "; ". Rows are sorted on save to keep git diffs small, and lines starting with `#` are ignored. Type keys are `mass`, `decay`, `dragon_pg`, `dragon_ag`, `transfer`, `iris`, `coulex`, `inbeam`, `laser` and `scattering`.
- **Style** (collapsed by default): box line width and colour, label, detail and axis font sizes (as fractions of the box), fade, outline width and colour, number of decay lines, mass decimals, publications font, closed-shell line width and colour, logo and tagline widths, and overlay colours. Settings are saved in the browser.
- **Region and scale** (collapsed by default): set Z/N limits and, optionally, a fixed scale minimum and maximum. You can also hide '#' (systematics) values.
- **Export:**
  - **SVG** is true vector: one `<rect>` per box and real `<text>`, sized in mm from the "box size" setting. A full chart at 25 mm per box is 4.5 m × 3.1 m and about 2 MB. Data hashes, app commit and options are embedded in `<metadata>`.
  - **PNG** is rendered at a chosen dpi in the browser, up to the browser's canvas limit of about 16k px per side.
  - **Command line:**

    ```bash
    python3 -m nuclide_chart export --mode halflife --box-mm 25 --out chart.svg [--region 0,30,0,40]
    ```

    This also writes `chart.svg.manifest.json`, a run manifest with the same fields as `labkit.provenance`.

## Data and what kind of number each one is

| Quantity | Source | Kind |
|---|---|---|
| Mass excess, BE/A, atomic mass | `mass.mas26.txt` (AME2026, Huang et al., Chin. Phys. C 50, 120002/120003 (2026)) | evaluation |
| S(n), S(p) | `rct2.mas26.txt` (AME2026) | evaluation |
| S(2n) | Δ(Z,N−2) + 2Δn − Δ(Z,N) from AME2026 masses | **derived**: `rct1.mas26` (where AME tabulates S(2n)) is not on disk. Uncertainties are combined in quadrature without AME's covariances, so they are approximate |
| Half-life, J^π, decay modes and branchings, abundance | `nubase.mas26.txt` (NUBASE2026, Kondev et al., Chin. Phys. C 50, 120001 (2026)) | evaluation, shown as printed |
| Half-life in seconds | NUBASE value × unit | derived; **1 y = 365.2422 d is a model assumption**. A test shows no nuclide changes colour bin if 365.25 d is used instead |

`#` marks values from systematics, exactly as AME and NUBASE print them.

## How to read the colours (known limits; critic EXP-0009)

- **Limits and estimates are coloured like measured values.** A half-life printed as a limit or an approximation (in NUBASE2026: 11 `>`, 3 `<`, 5 `~`) gets the colour of its printed number. The 468 `#` (systematics) half-lives are coloured like measured ones unless "Colour '#' (systematics) values" is switched off; the same switch applies to estimated masses and separation energies. The qualifier and `#` are always shown in the box text and in the click-for-details panel. Whether NuDat treats these differently is not established.
- **A value of exactly 0 is drawn grey (unknown), as on NuDat's chart.** This affects:
  - S(n) of n;
  - S(n) of ³⁶Na and ³⁹Na, printed by AME as `-0#`, an estimated and unbound value;
  - S(p) of ¹H;
  - BE/A of n and ¹H.

  In mass-excess mode, ¹²C (Δ = 0) gets the bottom of the positive scale instead.
- **The continuous-scale range comes from the selected region** (the whole chart by default), not from what is on screen as in NuDat. Colours equal NuDat's only for the same range. Only NuDat's default palette is ported.
- **The TRIUMF overlay replaces the data colour on measured boxes:**
  - with the overlay on, a measured box shows only its stripes, not its half-life or S(n) colour;
  - box text colour (black or white) follows the first stripe;
  - the overlay legend swatches are unfaded, while unmeasured boxes are faded toward white by the "Fade unmeasured" setting.

  Turn the overlay off to see the data colours of measured boxes. Only NUBASE ground states (i = 0) are drawn: 3723 nuclides. 32F and 33F are marked "non-exist" in NUBASE2026 and are not drawn. Isomers are not drawn.

No conversion between u and MeV is needed: the atomic mass is AME's printed value in µu.

## Tests

```bash
python3 -m pytest -q
```

Expected values come from outside the code (charter rule 10):

- `tests/test_data.py`: masses, BE/A, atomic masses, S(n), S(p), half-lives, J^π and decay branchings for a handful of nuclides. The values were read by eye from the AME2026 and NUBASE2026 files, and the raw rows are quoted in the test. S(2n) is checked against a hand calculation from the quoted mass rows. The test also checks the whole table for consistency:
  - S(n) and S(p) recomputed from `mass.mas26` agree with `rct2.mas26` within print rounding (5007 pairs);
  - the atomic-mass column equals A·u + Δ.
- `tests/test_colors.py`: the colour port against outputs of NNDC's own JavaScript.
- `tests/test_measurements_svg.py`: CSV round trip, stripe order, and that the SVG is vector with equal horizontal stripes. It also covers the study-type table, filtering by switched-on types, the publications legend (grouping, ordering, placement and fitted size in both empty triangles), the closed-shell lines, and where the logo and tagline go.

## Layout

`nuclide_chart/data.py` parsers · `nndc_colors.py` NNDC scales · `chart.py` modes and box text · `measurements.py` CSV store · `pubs.py` publications legend layout · `branding.py` logo and tagline · `svg.py` vector renderer · `server.py` HTTP API · `static/` canvas UI · `docs/` notes.

## License

The code is released under the MIT License (see `LICENSE`). The license covers this repository only. The AME2026 and NUBASE2026 evaluation files are not included; get them from the Atomic Mass Data Center and cite them as described above. The NuDat 3 colour scales are reproduced from NNDC's published JavaScript, with the source given in `docs/nndc-colour-scale.md`.
