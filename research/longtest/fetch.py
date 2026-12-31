"""1-minute Nasdaq-100 CFD bars -> data/m_<year>_<month>.npz (Actions cache only, never committed). Slow and polite: 2 connections."""
import lzma, struct, sys, time, os, glob, datetime as dt, urllib.request, urllib.error, collections
from concurrent.futures import ThreadPoolExecutor
import numpy as np
SYM = "USATECHIDXUSD"; OUT = "data"; os.makedirs(OUT, exist_ok=True); STAT = collections.Counter(); TIM = []
def get(d):
    u = f"https://datafeed.dukascopy.com/datafeed/{SYM}/{d.year}/{d.month-1:02d}/{d.day:02d}/BID_candles_min_1.bi5"
    for i in range(5):
        t1 = time.time()
        try:
            raw = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=25).read(); TIM.append(time.time() - t1); STAT["ok"] += 1; time.sleep(.3)
            if not raw: return []
            b = lzma.decompress(raw); base = int(dt.datetime(d.year, d.month, d.day, tzinfo=dt.timezone.utc).timestamp())
            return [(base + t, o / 1000, h / 1000, l / 1000, c / 1000, v) for t, o, c, l, h, v in struct.iter_unpack(">IIIIIf", b) if v > 0]
        except urllib.error.HTTPError as e:
            STAT[e.code] += 1
            if e.code == 404: return []
            time.sleep(4 * (i + 1))
        except Exception as e: STAT[type(e).__name__] += 1; time.sleep(4 * (i + 1))
    return None
T0 = time.time(); BUDGET = float(os.environ.get("FETCH_MIN", "60")) * 60
# unseen years first (Oct 2024 backwards), then Aug-Dec 2026, then the already-seen stretch
M = [(y, m) for y in range(2024, 2015, -1) for m in range(12, 0, -1) if (y, m) <= (2024, 10)] + [(2026, m) for m in range(8, 13)] + [(y, m) for y in (2024, 2025, 2026) for m in range(1, 13) if (2024, 11) <= (y, m) <= (2026, 7)]
for y, m in M:
    f = f"{OUT}/m_{y}_{m:02d}.npz"
    if os.path.exists(f): continue
    if time.time() - T0 > BUDGET: print("out of time at", y, m); break
    days = [dt.date(y, m, 1) + dt.timedelta(days=i) for i in range(31)]; days = [d for d in days if d.month == m and d < dt.date.today() and d.weekday() != 5]
    with ThreadPoolExecutor(2) as ex: R = list(ex.map(get, days))
    bad = sum(r is None for r in R); rows = [x for r in R if r for x in r]
    print(y, m, "bars", len(rows), "failed", bad, "elapsed %.0fs" % (time.time() - T0), dict(STAT), "median %.1fs" % (np.median(TIM) if TIM else -1), flush=True)
    if rows and bad <= 1: np.savez_compressed(f, a=np.array(rows, float))
    if len(TIM) == 0 and time.time() - T0 > 400: sys.exit("the price site is not answering")
print("months saved", len(glob.glob(OUT + "/m_*.npz")))
