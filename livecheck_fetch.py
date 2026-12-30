"""Fetch recent intraday NQ=F, QQQ, ^NDX bars from Yahoo (1m for the last ~29 days in 7-day pieces, 2m for 60 days)
so the real-time published levels (Nov 16 - Dec 24 2026) can be checked against prices. Research only."""
import json, time, urllib.request, datetime as dt
from pathlib import Path
OUT = Path("research/livecheck"); OUT.mkdir(parents=True, exist_ok=True)
H = {"User-Agent": "Mozilla/5.0"}
def get(sym, interval, p1=None, p2=None, rng=None):
    q = f"interval={interval}&includePrePost=true" + (f"&range={rng}" if rng else f"&period1={p1}&period2={p2}")
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym.replace('^', '%5E')}?{q}"
    for i in range(4):
        try:
            r = json.loads(urllib.request.urlopen(urllib.request.Request(url, headers=H), timeout=30).read())
            res = r["chart"]["result"][0]; qd = res["indicators"]["quote"][0]
            return [[t, qd["open"][k], qd["high"][k], qd["low"][k], qd["close"][k], qd["volume"][k]] for k, t in enumerate(res.get("timestamp") or []) if qd["close"][k] is not None]
        except Exception as e:
            print(sym, interval, "try", i, e); time.sleep(3)
    return []
now = int(time.time())
for sym in ("NQ=F", "QQQ", "^NDX"):
    rows = {}
    for back in range(0, 29, 7):
        p2 = now - back * 86400; p1 = p2 - 7 * 86400
        for r in get(sym, "1m", p1, p2): rows[r[0]] = r
    old = OUT / f"{sym.replace('=', '').replace('^', '')}_1m.json"      # keep the older minutes Yahoo no longer serves
    if old.exists():
        for r in json.loads(old.read_text()): rows.setdefault(r[0], r)
    one = sorted(rows.values())
    two = get(sym, "2m", rng="60d")
    name = sym.replace("=", "").replace("^", "")
    (OUT / f"{name}_1m.json").write_text(json.dumps(one)); (OUT / f"{name}_2m.json").write_text(json.dumps(two))
    five = get(sym, "5m", rng="60d")
    if five: (OUT / f"{name}_5m.json").write_text(json.dumps(five))
    print(sym, "5m", len(five)); print(sym, "1m", len(one), dt.datetime.utcfromtimestamp(one[0][0]) if one else None, "2m", len(two), dt.datetime.utcfromtimestamp(two[0][0]) if two else None)
