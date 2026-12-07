# MacroView

A one-page dashboard of the U.S. economy: an overall health score, a call on the Fed's next move, standardized sector scores, and about 45 scroll-animated charts of official data (BLS, BEA, Federal Reserve, Census, Treasury, Dept. of Labor, FHFA, EIA), all pulled from [FRED](https://fred.stlouisfed.org/).

## How it updates

`.github/workflows/update.yml` runs `scripts/update_data.py` every weekday morning and evening. The script downloads each series from FRED, computes the year-over-year rates and monthly changes, and rewrites `data.txt`. If anything changed, the workflow commits it and GitHub Pages republishes the site. You can also run it by hand from the **Actions** tab → **Update data** → **Run workflow**.

If a series fails to download, its previous values are kept, so one bad request never blanks a chart.

## Setup

1. **Settings → Pages**: Source = *Deploy from a branch*, Branch = `main`, folder `/ (root)`. The site appears at `https://wdoyle27.github.io/MacroView/`.
2. **Settings → Secrets and variables → Actions → New repository secret**: name `FRED_API_KEY`, value = your free key from <https://fred.stlouisfed.org/docs/api/api_key.html>. Without a key, the script falls back to FRED's public CSV download.
3. **Settings → Actions → General → Workflow permissions**: *Read and write permissions* (lets the workflow commit `data.txt`).

## What does not update by itself

- **The Fed call, the wording of its reasons, the 2026 decision timeline and the 6–12 month outlook** are written in `index.html`. The numbers inside the reasons come from live data, but the call itself should be revisited after each FOMC meeting.
- **ISM Manufacturing PMI** (used in the Growth pillar of the overall score) is not on FRED; it is set as `ISM=` in `index.html`.

## Files

| File | What it is |
|---|---|
| `index.html` | The page: layout, charts, scoring, the Fed call |
| `data.txt` | All series, one line each, rewritten by the script |
| `scripts/update_data.py` | Downloads and transforms the FRED series |
| `.github/workflows/update.yml` | The daily schedule |

## Run locally

```sh
python scripts/update_data.py      # optional: export FRED_API_KEY=... first
python -m http.server 8000          # then open http://localhost:8000
```
