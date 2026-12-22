"""Per-day summaries from Creo's NQ tape (full Globex day 18:00-17:00): 2-pt volume profile, 4-pt delta profile (true
aggressor delta), day high/low, RTH 1-minute closes, IB / Asia / London / overnight highs and lows."""
import numpy as np, pandas as pd, pickle, sys, os
from multiprocessing import Pool
TAPE = "/mnt/user-data/uploads/research/nq_tape_cache/"
def one(day):
    f = f"/home/claude/tape/cache/{day}.pkl"
    if os.path.exists(f): return day
    try: t = pd.read_parquet(TAPE + day + ".parquet")
    except Exception: return None
    ts = t.ts.dt.tz_convert("America/New_York")
    hm = (ts.dt.hour * 60 + ts.dt.minute).to_numpy()
    sec = ((ts.dt.hour * 3600 + ts.dt.minute * 60 + ts.dt.second) - 9.5 * 3600).to_numpy().astype(int)
    p = t.price.to_numpy(); v = t["size"].to_numpy(); d = np.where(t.buy.to_numpy(), v, -v)
    overnight = (hm >= 18 * 60) | (hm < 9 * 60 + 30)
    k2 = np.floor(p / 2.0).astype(np.int64); k4 = np.floor(p / 4.0).astype(np.int64)
    vol = pd.Series(v).groupby(k2).sum().to_dict()
    dv = pd.Series(v).groupby(k4).sum().to_dict(); dd = pd.Series(d).groupby(k4).sum().to_dict()
    rth = (sec >= 0) & (sec < 23400)
    rvol = pd.Series(v[rth]).groupby(k2[rth]).sum().to_dict() if rth.any() else {}
    out = dict(day=day, hi=p.max(), lo=p.min(), vol=vol, rvol=rvol, dvol=dv, dlt=dd, n_rth=int(rth.sum()),
               rhi=p[rth].max() if rth.any() else None, rlo=p[rth].min() if rth.any() else None)
    if rth.sum() > 20000:
        mi = sec[rth] // 60
        cl = pd.Series(p[rth]).groupby(mi).last().reindex(range(390)).ffill().bfill().to_numpy()
        hi1 = pd.Series(p[rth]).groupby(mi).max().reindex(range(390)).ffill().bfill().to_numpy()
        lo1 = pd.Series(p[rth]).groupby(mi).min().reindex(range(390)).ffill().bfill().to_numpy()
        ib = rth & (sec < 3600)
        asia = (hm >= 18 * 60) | (hm < 2 * 60); lon = (hm >= 2 * 60) & (hm < 8 * 60)
        out.update(close=cl, hi1=hi1, lo1=lo1, open=cl[0], ib=(p[ib].max(), p[ib].min()),
                   on=(p[overnight].max(), p[overnight].min()) if overnight.any() else None,
                   asia=(p[asia].max(), p[asia].min()) if asia.any() else None,
                   lon=(p[lon].max(), p[lon].min()) if lon.any() else None)
    # full Globex day, 1-minute closes from 18:00 (minute 0) to 17:00 (minute 1379)
    gm = ((hm - 18 * 60) % 1440)
    gser = pd.Series(p).groupby(gm).last().reindex(range(1380))
    out["gclose"] = gser.ffill().bfill().to_numpy()
    out["ghi"] = pd.Series(p).groupby(gm).max().reindex(range(1380)).ffill().bfill().to_numpy()
    out["glo"] = pd.Series(p).groupby(gm).min().reindex(range(1380)).ffill().bfill().to_numpy()
    out["gcount"] = pd.Series(p).groupby(gm).size().reindex(range(1380)).fillna(0).to_numpy()
    pickle.dump(out, open(f, "wb"))
    return day
if __name__ == "__main__":
    days = sorted(x[:10] for x in os.listdir(TAPE) if x.endswith(".parquet") and x >= "2024-11-01")
    with Pool(2) as pool:
        for n, r in enumerate(pool.imap_unordered(one, days, chunksize=4)):
            if n % 100 == 0: print(n, flush=True)
    print("built", len(os.listdir("/home/claude/tape/cache")))
