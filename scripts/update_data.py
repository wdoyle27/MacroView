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
import re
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
    ("M2SL", "yoy", 1), ("DRTSCILM", "lvl", 1), ("DTB3", "lvl", 2), ("DFF", "lvl", 2),
]
DAILY = {"T5YIE", "T5YIFR", "DCOILWTICO", "DFEDTARU", "DGS2", "DGS10", "T10Y2Y",
         "BAMLH0A0HYM2", "DTWEXBGS", "SP500", "DTB3", "DFF"}
WEEKLY = {"ICSA", "CCSA", "MORTGAGE30US", "NFCI"}
QUARTERLY = {"ECIALLCIV", "A191RL1Q225SBEA", "GDPNOW", "DRTSCILM"}
# Recent daily/weekly lines the page uses for 1M-1Y views
KEEP_RECENT = {"T5YIE", "DCOILWTICO", "ICSA", "MORTGAGE30US", "DGS2", "DGS10", "T10Y2Y", "SP500", "DTB3"}
RAW = {}  # raw observations kept for meta.json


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
    if sid in RAW:
        return RAW[sid]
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
    RAW[sid] = out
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


MONTHS = {m: i + 1 for i, m in enumerate(["January", "February", "March", "April", "May", "June", "July",
                                             "August", "September", "October", "November", "December"])}


def fomc_meetings():
    """Scheduled FOMC meetings from the Federal Reserve Board's calendar page."""
    html = get("https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm")
    out = []
    for block in re.split(r'<div class="panel-heading">', html)[1:]:
        ym = re.search(r"(\d{4}) FOMC Meetings", block)
        if not ym:
            continue
        year = int(ym.group(1))
        pairs = re.findall(r'fomc-meeting__month[^"]*"><strong>([^<]+)</strong>.*?fomc-meeting__date[^"]*">([^<]+)<',
                           block, re.S)
        for month, days in pairs:
            months = [next((v for k, v in MONTHS.items() if k.startswith(x.strip()[:3].title())), 0)
                      for x in month.split("/")]
            nums = re.findall(r"\d+", days)
            if not nums or not months[0]:
                continue
            m1, m2 = months[0], months[-1]
            d1, d2 = int(nums[0]), int(nums[-1])
            y2 = year + 1 if m2 < m1 else year
            out.append({"start": f"{year}-{m1:02d}-{d1:02d}", "end": f"{y2}-{m2:02d}-{d2:02d}",
                        "sep": "*" in days, "unscheduled": "unscheduled" in days.lower()})
    out.sort(key=lambda x: x["start"])
    if len(out) < 8:
        raise ValueError("calendar parse found too few meetings")
    return out


def rate_changes():
    """Every change in the fed funds target (upper bound) since 2015, from FRED."""
    rows = [r for r in fetch("DFEDTARU") if r[1] is not None]
    return [[rows[i][0], rows[i - 1][1], rows[i][1]] for i in range(1, len(rows))
            if rows[i][1] != rows[i - 1][1] and rows[i][0] >= "2015-01-01"]


def fed_projections():
    """Median FOMC projections (Summary of Economic Projections) from FRED."""
    out = {}
    for sid in ["PCECTPIMD", "JCXFEMD", "UNRATEMD", "GDPC1MD", "FEDTARMD"]:
        out[sid] = [[d[:4], v] for d, v in fetch(sid) if v is not None][-4:]
    return out


NODES = {
    "root": "the next FOMC rate decision",
    "infl": "U.S. inflation overall",
    "infl_now": "current U.S. inflation readings (CPI, PCE, services)",
    "infl_exp": "U.S. inflation expectations (surveys and market breakevens)",
    "infl_cost": "U.S. cost pressures (wages, producer prices, oil and energy)",
    "jobs": "the U.S. labor market overall",
    "jobs_slack": "U.S. unemployment and labor-market slack",
    "jobs_demand": "U.S. hiring, job openings and layoffs",
    "jobs_growth": "U.S. growth momentum (GDP, consumer spending, industry)",
}


def ai_notes(meta):
    """Optional: short current-events notes per tree node, written by Claude with web search.
    Runs only when ANTHROPIC_API_KEY is set."""
    akey = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not akey:
        return None
    nxt = next((m for m in meta["meetings"] if m["end"] >= date.today().isoformat()), None)
    prompt = (
        "You maintain a U.S. macro dashboard. Today is " + date.today().isoformat() + ". "
        + ("The next FOMC meeting ends " + nxt["end"] + ". " if nxt else "")
        + "Search the web for the most important news of the last 30 days for each topic below, "
        "then return ONLY a JSON object with these keys: " + ", ".join(NODES) + ". "
        "Each value is an object {\"note\": one or two plain sentences in your own words (no quotes from articles), "
        "\"sources\": [{\"title\": ..., \"url\": ...}] up to 2}. Topics: "
        + "; ".join(f"{k} = {v}" for k, v in NODES.items())
    )
    body = json.dumps({
        "model": os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-5-5"),
        "max_tokens": 4000,
        "tools": [{"type": "web_search_20250305", "name": "web_search", "max_uses": 8}],
        "messages": [{"role": "user", "content": prompt}],
    }).encode()
    req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=body, headers={
        "x-api-key": akey, "anthropic-version": "2023-06-01", "content-type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as r:
        resp = json.loads(r.read().decode())
    text = "".join(b.get("text", "") for b in resp.get("content", []) if b.get("type") == "text")
    a, b = text.find("{"), text.rfind("}")
    notes = json.loads(text[a:b + 1])
    clean = {}
    for k in NODES:
        n = notes.get(k) or {}
        srcs = [s for s in (n.get("sources") or []) if str(s.get("url", "")).startswith("http")][:2]
        if n.get("note"):
            clean[k] = {"note": str(n["note"])[:400], "sources": srcs}
    return {"generated": date.today().isoformat(), "model": resp.get("model"), "notes": clean}


def write_meta():
    path = os.path.join(ROOT, "meta.json")
    meta = json.load(open(path)) if os.path.exists(path) else {}
    for key, fn in [("meetings", fomc_meetings), ("changes", rate_changes), ("sep", fed_projections)]:
        try:
            meta[key] = fn()
        except Exception as e:
            print(f"  meta {key} kept from last run: {e}")
    meta["generated"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    json.dump(meta, open(path, "w"), separators=(",", ":"))
    try:
        notes = ai_notes(meta)
        if notes:
            json.dump(notes, open(os.path.join(ROOT, "notes.json"), "w"), indent=1)
            print(f"  notes.json: {len(notes['notes'])} topics")
    except Exception as e:
        print(f"  notes kept from last run: {e}")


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
    write_meta()
    print(f"wrote {len(out)} lines; {len(failed)} series kept from last run")
    for f in failed:
        print("  failed", f)
    # fail the job only if most series broke (e.g. FRED is down)
    sys.exit(1 if len(failed) > len(SPEC) // 2 else 0)


if __name__ == "__main__":
    main()
