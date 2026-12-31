"""1-minute Nasdaq-100 CFD bars -> data/bars_<year>.npz (kept in the Actions cache only, never committed)."""
import lzma, struct, sys, time, os, datetime as dt, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor
import numpy as np
SYM = "USATECHIDXUSD"; OUT = "data"; os.makedirs(OUT, exist_ok=True)
def get(d):
    u = f"https://datafeed.dukascopy.com/datafeed/{SYM}/{d.year}/{d.month-1:02d}/{d.day:02d}/BID_candles_min_1.bi5"
    for i in range(4):
        try:
            raw = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=20).read()
            if not raw: return []
            b = lzma.decompress(raw); base = int(dt.datetime(d.year, d.month, d.day, tzinfo=dt.timezone.utc).timestamp())
            return [(base + t, o / 1000, h / 1000, l / 1000, c / 1000, v) for t, o, c, l, h, v in struct.iter_unpack(">IIIIIf", b) if v > 0]
        except urllib.error.HTTPError as e:
            if e.code == 404: return []
            time.sleep(1 + 2 * i)
        except Exception: time.sleep(1 + 2 * i)
    print("gave up", d, flush=True); return None
T0 = time.time(); BUDGET = float(os.environ.get("FETCH_MIN", "30")) * 60
t1 = time.time(); one = get(dt.date(2024, 6, 12)); print("probe: 1 day in %.1fs, bars %s" % (time.time() - t1, None if one is None else len(one)), one[:1] if one else "", flush=True)
if not one: sys.exit("the price site is not answering")
end = dt.date.today()
for y in range(end.year, 2012, -1):
    f = f"{OUT}/bars_{y}.npz"
    if os.path.exists(f) and y < end.year: print(y, "cached"); continue
    if time.time() - T0 > BUDGET: print(y, "skipped: out of time"); continue
    t1 = time.time(); days = [dt.date(y, 1, 1) + dt.timedelta(days=i) for i in range(366)]; days = [d for d in days if d.year == y and d < end and d.weekday() != 5]
    with ThreadPoolExecutor(12) as ex: R = list(ex.map(get, days))
    bad = sum(r is None for r in R); rows = [x for r in R if r for x in r]
    print(y, "days", len(days), "bars", len(rows), "failed", bad, "in %.0fs" % (time.time() - t1), rows[0][:5] if rows else "", flush=True)
    if rows and bad <= 5: np.savez_compressed(f, a=np.array(rows, float))
