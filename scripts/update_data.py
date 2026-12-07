"""Rebuild data.txt for MacroView from FRED.

Run daily by .github/workflows/update.yml. Uses the FRED API when the
FRED_API_KEY environment variable is set, otherwise FRED's public CSV
download. If a series fails to download, its previous line in data.txt
is kept, so one bad request never blanks a chart.

Line format (read by index.html):
  ID|YYYY-MM|m or q|v,v,...            monthly or quarterly values from 2006
  ID_r|YYYY-MM-DD|gaps|v,v,...         recent daily/weekly values; gaps are
                                       day steps between points in base 36
"""
import csv
import io
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data.txt")
KEY = os.environ.get("FRED_API_KEY", "").strip()

# (series id, transform, decimals)
SPEC = [
    ("PCEPI", "yoy", 1), ("PCEPILFE", "yoy", 1), ("CPIAUCSL", "yoy", 1), ("CPILFESL", "yoy", 1),
    ("CUSR0000SASL2RS", "yoy", 1), ("PPIFIS", "yoy", 1), ("CES0500000003", "yoy", 1),
    ("ECIALLCIV", "yoyq", 1), ("MICH", "lvl", 1), ("T5YIE", "lvl", 2), ("T5YIFR", "lvl", 2),
    ("DCOILWTICO", "lvl", 1),
    ("UNRATE", "lvl", 1), ("U6RATE", "lvl", 1), ("PAYEMS", "diff", 0), ("CIVPART", "lvl", 1),
    ("LNS12300060", "lvl", 1), ("JTSJOL", "k", 2), ("JTSQUR", "lvl", 1), ("ICSA", "k", 0),
    ("CCSA", "k", 0), ("SAHMREALTIME", "lvl", 2),
    ("A191RL1Q225SBEA", "lvl", 1), ("GDPNOW", "lvl", 1), ("INDPRO", "yoy", 1), ("TCU", "lvl", 1),
    ("RSAFS", "yoy", 1), ("PCEC96", "yoy", 1), ("DSPIC96", "yoy", 1), ("PSAVERT", "lvl", 1),
    ("UMCSENT", "lvl", 1),
    ("HOUST", "lvl", 0), ("PERMIT", "lvl", 0), ("MORTGAGE30US", "lvl", 2), ("HPIPONM226S", "yoy", 1),
    ("DFEDTARU", "lvl", 2), ("DGS2", "lvl", 2), ("DGS10", "lvl", 2), ("T10Y2Y", "lvl", 2),
    ("BAMLH0A0HYM2", "lvl", 2), ("NFCI", "lvl", 2), ("DTWEXBGS", "lvl", 1), ("SP500", "lvl", 0),
    ("M2SL", "yoy", 1), ("DRTSCILM", "lvl", 1),
]
DAILY = {"T5YIE", "T5YIFR", "DCOILWTICO", "DFEDTARU", "DGS2", "DGS10", "T10Y2Y",
         "BAMLH0A0HYM2", "DTWEXBGS", "SP500"}
WEEKLY = {"ICSA", "CCSA", "MORTGAGE30US", "NFCI"}
QUARTERLY = {"ECIALLCIV", "A191RL1Q225SBEA", "GDPNOW", "DRTSCILM"}
# Recent daily/weekly lines the page uses for 1M-1Y views
KEEP_RECENT = {"T5YIE", "DCOILWTICO", "ICSA", "MORTGAGE30US", "DGS2", "DGS10", "T10Y2Y", "SP500"}


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "MacroView/1.0 (github.com/wdoyle27/MacroView)"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read().decode("utf-8")
        except Exception as e:  # retry transient failures
            if attempt == 2:
                raise
            time.sleep(3 * (attempt + 1))


def fetch(sid):
    """Return [(YYYY-MM-DD, float or None)] from 2004 onward."""
    if KEY:
        q = urllib.parse.urlencode({"series_id": sid, "api_key": KEY, "file_type": "json",
                                    "observation_start": "2004-01-01"})
        obs = json.loads(get("https://api.stlouisfed.org/fred/series/observations?" + q))["observations"]
        rows = [(o["date"], o["value"]) for o in obs]
    else:
        text = get(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}&cosd=2004-01-01")
        rows = [tuple(r[:2]) for r in list(csv.reader(io.StringIO(text)))[1:] if len(r) >= 2]
    out = []
    for d, v in rows:
        try:
            out.append((d, float(v)))
        except ValueError:
            out.append((d, None))
    return out


def rnd(x, dp):
    if x is None:
        return ""
    s = f"{round(x, dp):.{dp}f}"
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def b36(n):
    digits = "0123456789abcdefghijklmnopqrstuvwxyz"
    return digits[n] if 0 <= n < 36 else "z"


def build(sid, tr, dp):
    rows = fetch(sid)
    if not rows:
        raise ValueError("no observations")
    scale = 1 / 1000 if tr == "k" else 1
    m = rows
    if sid in DAILY or sid in WEEKLY:  # monthly averages
        acc = {}
        for d, v in rows:
            if v is not None:
                acc.setdefault(d[:7] + "-01", []).append(v)
        m = [(k, sum(acc[k]) / len(acc[k])) for k in sorted(acc)]
    vals = []
    for i, (d, v) in enumerate(m):
        if tr in ("yoy", "yoyq"):
            lag = 12 if tr == "yoy" else 4
            p = m[i - lag] if i >= lag else None
            vals.append(100 * (v / p[1] - 1) if p and p[1] not in (None, 0) and v is not None else None)
        elif tr == "diff":
            p = m[i - 1] if i >= 1 else None
            vals.append(v - p[1] if p and p[1] is not None and v is not None else None)
        else:
            vals.append(None if v is None else v * scale)
    start = next(i for i, r in enumerate(m) if r[0] >= "2006-01-01")
    m, vals = m[start:], vals[start:]
    lines = [f"{sid}|{m[0][0][:7]}|{'q' if sid in QUARTERLY else 'm'}|" + ",".join(rnd(v, dp) for v in vals)]
    if sid in KEEP_RECENT:
        rec = [r for r in rows if r[1] is not None][-260 if sid in DAILY else -60:]
        gaps = "".join(b36((date.fromisoformat(rec[i][0]) - date.fromisoformat(rec[i - 1][0])).days)
                       for i in range(1, len(rec)))
        lines.append(f"{sid}_r|{rec[0][0]}|{gaps}|" + ",".join(rnd(r[1] * scale, dp) for r in rec))
    return lines


def main():
    old = {}
    if os.path.exists(OUT):
        for line in open(OUT, encoding="utf-8").read().splitlines():
            if line:
                old[line.split("|", 1)[0]] = line
    out, failed = [], []
    for sid, tr, dp in SPEC:
        try:
            out += build(sid, tr, dp)
        except Exception as e:
            failed.append(f"{sid}: {e}")
            out += [old[k] for k in (sid, sid + "_r") if k in old]
        time.sleep(0.3)
    open(OUT, "w", encoding="utf-8").write("\n".join(out) + "\n")
    print(f"wrote {len(out)} lines; {len(failed)} series kept from last run")
    for f in failed:
        print("  failed", f)
    # fail the job only if most series broke (e.g. FRED is down)
    sys.exit(1 if len(failed) > len(SPEC) // 2 else 0)


if __name__ == "__main__":
    main()
