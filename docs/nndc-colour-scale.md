# NNDC NuDat 3 colour scales: source and port

Read on 2026-12-10 from NNDC's own JavaScript, loaded by https://www.nndc.bnl.gov/nudat3/:

- `https://www.nndc.bnl.gov/nudat3/mainjs/Colors.js?7572d42c`, which defines `colors`, `ranges`, `compare`, `getCellColor`, class `CellColor` (`scaleColorsP`, `scaleColorsN`, `setExtremes`, `getColor`, `setColorsAndSteps`) and `getFontColor`.
- `https://www.nndc.bnl.gov/nudat3/mainjs/chart.js?7546c4fc`, which defines `recolorScale`, `setMinMax`, `setAllMinMax` and `logScaleFactor`.

The bin edges and colours therefore come from NNDC itself, not from memory or screenshots. The port is in `nuclide_chart/nndc_colors.py`. `tests/test_colors.py` compares it with output from NNDC's own functions, which were run in the NuDat 3 page on the same day. All 41 values agree.

## Half-life (seconds), default palette

A value v in seconds gets the colour of bin i when `compare[i] > v >= compare[i+1]`. NuDat labels each bin by its lower edge.

| Legend label | Range (s) | Colour |
|---|---|---|
| Stable | stable | `#000000` |
| >10+15 | ≥ 1e15 | `#000000` |
| 10+10 | [1e10, 1e15) | `#29006b` |
| 10+07 | [1e7, 1e10) | `#3152a5` |
| 10+05 | [1e5, 1e7) | `#0084a5` |
| 10+04 | [1e4, 1e5) | `#089a94` |
| 10+03 | [1e3, 1e4) | `#00a5c6` |
| 10+02 | [1e2, 1e3) | `#63c6de` |
| 10+01 | [1e1, 1e2) | `#63bdb5` |
| 10+00 | [1, 10) | `#52b552` |
| 10-01 | [0.1, 1) | `#adde63` |
| 10-02 | [0.01, 0.1) | `#d6ef39` |
| 10-03 | [1e-3, 0.01) | `#e7f784` |
| 10-04 | [1e-4, 1e-3) | `#ffff10` |
| 10-05 | [1e-5, 1e-4) | `#ffff9c` |
| 10-06 | [1e-6, 1e-5) | `#ffe7c6` |
| 10-07 | [1e-7, 1e-6) | `#ffc6a5` |
| 10-15 | [1e-15, 1e-7) | `#f7bdde` |
| <10-15 | (0, 1e-15) | `#ff9473` |
| Unknown | no value | `#e0e0e0` |

Half-lives ≥ 1e15 s get the same black as stable nuclides, as in NuDat.

## Continuous quantities (S(n), S(p), S(2n), BE/A), default palette 0

The scale is two-sided and piecewise linear in RGB.

- **Positive values** use 13 colours, evenly spaced from max(0, zmin) to zmax: (0,102,0), (0,153,0), (0,255,0), (153,255,0), (255,255,153), (255,255,51), (255,255,0), (255,204,0), (255,153,0), (255,102,0), (255,0,0), (204,0,0), (153,0,0). That runs from dark green through yellow to dark red.
- **Negative values** use 13 colours, evenly spaced from zmin to min(0, zmax): (102,0,102), (51,0,102), (0,0,102), (0,0,153), (0,0,204), (0,0,255), (0,51,255), (0,102,255), (0,153,255), (51,204,255), (102,255,255), (153,255,255), (204,255,255). That runs from purple through blue to pale cyan.
- **Range:** zmin and zmax are the smallest and largest values among the nuclides considered. NuDat uses the visible nuclides (`setMinMax`), so its colours change as you pan and zoom. This app uses the nuclides in the selected region (the whole chart by default), so the screen and the exported file match, unless the user sets the scale minimum and maximum. **A colour therefore equals NuDat's only when both use the same zmin and zmax.**
- **Linear scale:** `logScaleFactor` tests `mode in [array]`, which in JavaScript checks array indices, so it never matches and every one of these modes is linear.
- **Rounding:** channels are rounded with JavaScript `Math.round`, reproduced by `_jsround`.
- **Legend:** 22 evenly spaced values from max to min, plus Unknown (`setColorsAndSteps`).
- **A value of exactly 0 is drawn as unknown grey,** as on NuDat's chart. `getCellColor` starts with `if(!value)` and returns the unknown grey, so NuDat never passes 0 to `getColor`. (`getColor` itself would draw 0 black, because it handles only d > 0 and d < 0; the first version of this port did that. Critic EXP-0009 m1.) In AME2026 this affects:
  - S(n) of n;
  - S(n) of ³⁶Na and ³⁹Na, which rct2 prints as `-0#`, an estimated and unbound value;
  - S(p) of ¹H;
  - BE/A of n and ¹H.
- **Mass-excess mode (this app's own) is the exception:** ¹²C, whose Δ = 0 by the definition of u, gets the bottom of the positive scale instead of grey.
- **What was ported:** only the default palette (`setScaleColors(0)`) and the default half-life mode. NuDat's other palettes, including its "accessible" one, were not ported.

## What is this app's choice, not NNDC's

- **Mass excess:** NuDat has no mass-excess colouring. Mass mode applies the same continuous scale to the AME2026 mass excess in keV.
- **TRIUMF overlay colours:** these are the Okabe–Ito colour-universal-design set (B. Wong, Nat. Methods 8, 441 (2011), Fig. 2). Yellow and black are left out because NNDC uses them. To make measured boxes stand out, unmeasured boxes are blended toward white (fade 0.55 by default) and measured boxes get a black outline. Both can be adjusted.
- **Text colour:** text on a box follows NNDC `getFontColor`: white on very dark fills (luminance < 40), black otherwise.
