# triumf-nuclide-chart

Part of the lab environment; scientific integrity rules: @../lab/CLAUDE.md (charter). Work in a worktree: `git -C ../triumf-nuclide-chart worktree add -b agent/<task> ../.worktrees/chart/<task> main`, or use `../lab/tools/worktree.sh chart <task>` once `chart` is listed in `../lab/.claude/hooks/repos.json`. **PUBLIC** on GitHub (chrisantoruiz-hub/triumf-nuclide-chart); private copy on gitlab.triumf.ca/ruiz/triumf-nuclide-chart. (A different, older `nuclide-chart` repo also exists on both; it is unrelated.) Never commit data files, TRIUMF-internal material or credentials; ask the PI before any commit or push.

Chart of nuclides from AME2026 + NUBASE2026 with NNDC NuDat 3 colours, a TRIUMF measurement overlay, and SVG/PNG export. Stdlib Python HTTP server (`nuclide_chart/server.py`) + one canvas page (`nuclide_chart/static/`).

## Run and test
- `python3 -m nuclide_chart --no-browser --port 8767` → http://127.0.0.1:8767/ (launch.json entry `nuclide-chart`)
- `python3 -m nuclide_chart export --mode halflife --box-mm 25 --out chart.svg` (also writes a run manifest)
- `python3 -m pytest -q`

## Invariants
- Data files: `../lab/knowledge/data/{ame2026,ame2026-rct,nubase2026}`, sha256-pinned in `data.SHA256` (same hashes as `lab/knowledge/data-registry.yaml`). Don't copy the files into this repo. Changing a data version needs an ADR and PI approval.
- Column slices were measured on the 2026 rows, not taken from the header format lines. AME rows are cross-checked against their whitespace tokens, so any shift raises an error.
- Colours: `nndc_colors.py` is a line-by-line port of NNDC `Colors.js` (see `docs/nndc-colour-scale.md`). Expected colours in `tests/test_colors.py` came from NNDC's own code; don't regenerate them from this code.
- Test golden values came from the data files read by eye (raw rows quoted in the tests). Changing them requires a cited source and PI approval.
- S(2n) is derived, not read (rct1.mas26 is not on disk). 1 y = 365.2422 d is a model assumption. Keep both labelled in the UI and docs.
- Colour logic and box text live in Python. `static/app.js` only draws what the server sends, mirroring `svg.py` for stripes and fade.
- `data/triumf_measurements.csv` holds real TRIUMF studies entered by the PI. Never add rows that are not from the PI or a cited source.
