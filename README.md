# MacroView

A one-page dashboard of the U.S. economy: an overall health score, a computed call on the Fed's next move, standardized sector scores, about 47 scroll-animated charts of official data, and a **decision tree** that shows how inflation and employment indicators add up to the Fed call.

**Live site:** https://wdoyle27.github.io/MacroView/ (after GitHub Pages is turned on, see Setup)

## Where the data comes from

| Source | What | How |
|---|---|---|
| FRED (St. Louis Fed) | ~47 series from BLS, BEA, Federal Reserve Board, Census, Treasury, Dept. of Labor, FHFA, EIA, Atlanta and Chicago Fed | `fredgraph.csv`, or the FRED API when `FRED_API_KEY` is set |
| federalreserve.gov | FOMC meeting calendar (past and scheduled meetings) | parsed from the calendar page |
| FRED `DFEDTARU` | Every rate decision since 2015 (dates the target changed) | computed |
| FRED SEP series | FOMC median projections (PCE, core PCE, unemployment, GDP, fed funds) | `PCECTPIMD`, `JCXFEMD`, `UNRATEMD`, `GDPC1MD`, `FEDTARMD` |
| Claude API + web search (optional) | One- or two-sentence "latest news" notes on each tree branch, with source links | runs only if `ANTHROPIC_API_KEY` is set |

ISM's PMI is not used: ISM does not allow its PMI to be republished without permission. The Growth part of the overall score uses the Fed's industrial production series instead.

## How it updates

`.github/workflows/update.yml` runs `scripts/update_data.py` every weekday morning (after 8:30 AM ET releases) and evening. The script rewrites `data.txt`, `meta.json` and (optionally) `notes.json`; if anything changed, the workflow commits and GitHub Pages republishes. Run it by hand from **Actions → Update data → Run workflow**.

If a source fails, its previous values are kept, so one bad request never blanks the page.

Everything on the page is recomputed from those files when it loads: the scores, the decision tree, the Fed call, the 6–12 month outlook, the Fed decision timeline and the story-chart annotations.

## The decision tree

```
Fed decision
├── Inflation (55%)
│   ├── Current inflation      core PCE, PCE, CPI, core CPI, services ex-shelter
│   ├── Inflation expectations household 1-yr, 5-yr breakeven, 5y5y forward
│   └── Cost pressures         wages, ECI, PPI, oil (12-mo change)
└── Unemployment & jobs (45%)
    ├── Labor slack            unemployment, U-6, Sahm rule, prime-age employment
    ├── Hiring & layoffs       payrolls (3-mo avg), openings, claims, quits
    └── Growth momentum        GDP, GDPNow, retail sales, industrial production, sentiment
```

Each indicator gets a pressure from −1 (argues for a cut) to +1 (argues for a hike):
`clip(direction × (value − reference) / scale)`. Branches average their children. The call adds a stance adjustment based on the real policy rate (fed funds midpoint minus core PCE vs. a 1% neutral):

```
score = 0.55 × inflation + 0.45 × jobs + stance
≥ +0.70 hike 50 · ≥ +0.20 hike 25 · otherwise hold · ≤ −0.20 cut 25 · ≤ −0.70 cut 50
```

References and scales live in the `TREE` object in `index.html`. The T-bill signal (3-month bill minus effective fed funds) is shown as a market check, not an input.

## Setup

1. **Settings → Pages**: Source = *Deploy from a branch*, Branch = `main`, folder `/ (root)`, Save.
2. **Settings → Actions → General → Workflow permissions**: *Read and write permissions*, Save.
3. *(Recommended)* **Settings → Secrets and variables → Actions → New repository secret**: `FRED_API_KEY` = your free key from <https://fred.stlouisfed.org/docs/api/api_key.html>.
4. *(Optional, costs API credits)* secret `ANTHROPIC_API_KEY` to turn on the news notes. Each run makes one Claude request with up to 8 web searches.

## Files

| File | What it is |
|---|---|
| `index.html` | The page: layout, charts, scores, decision tree, Fed call |
| `data.txt` | All series, one line each |
| `meta.json` | FOMC calendar, rate decisions, FOMC projections, last update time |
| `notes.json` | Optional AI news notes for the tree |
| `scripts/update_data.py` | Downloads and transforms everything |
| `.github/workflows/update.yml` | The schedule |

## Run locally

```sh
python scripts/update_data.py      # optional: export FRED_API_KEY=... first
python -m http.server 8000          # then open http://localhost:8000
```
