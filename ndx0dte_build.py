"""Live 0DTE NDX volume by strike (Vexity-style interval map), 2 years, research only.
Per day: NDXP options expiring that day, 1-minute bars (option_history_ohlc) -> volume per strike per 3-minute
bucket, calls and puts separately. Saves research/ndx0dte/<day>.csv.gz with columns b (bucket 0-129 from 9:30), k, cv, pv.
Usage: python ndx0dte_build.py 2024-11-18 2026-11-17
"""
import sys, json, datetime as dt
from pathlib import Path
import pandas as pd
import ivlong

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "research" / "ivlong_ndx"
OUT = ROOT / "research" / "ndx0dte"; OUT.mkdir(parents=True, exist_ok=True)


def one(day):
    f = OUT / f"{day}.csv.gz"
    if f.exists(): return "exists"
    b = ivlong.call("option_history_ohlc", symbol="NDXP", expiration=day, date=day, interval="1m", strike_range=70)
    if b is None: return "no 0DTE bars"
    b = b[b.volume > 0].copy()
    ts = pd.to_datetime(b.timestamp); b["m"] = (ts.dt.hour * 60 + ts.dt.minute) - (9 * 60 + 30)
    b = b[(b.m >= 0) & (b.m < 390)]
    b["b"] = b.m // 3
    b["call"] = b.right.astype(str).str.upper().str.startswith("C")
    g = b.groupby(["b", "strike", "call"]).volume.sum().unstack("call", fill_value=0)
    g = g.rename(columns={True: "cv", False: "pv"}).reset_index().rename(columns={"strike": "k"})
    for c in ("cv", "pv"):
        if c not in g: g[c] = 0
    g[["b", "k", "cv", "pv"]].astype({"b": int, "cv": int, "pv": int}).to_csv(f, index=False, compression="gzip")
    return f"ok rows={len(g)} strikes={g.k.nunique()} vol={int(g.cv.sum() + g.pv.sum())}"


def main():
    a, z = dt.date.fromisoformat(sys.argv[1]), dt.date.fromisoformat(sys.argv[2])
    d = a
    while d <= z:
        if d.weekday() < 5 and (SRC / f"{d}.json").exists():
            try: print(d, one(d), flush=True)
            except Exception as e: print(d, "FAILED", type(e).__name__, str(e)[:200], flush=True)
        d += dt.timedelta(days=1)


if __name__ == "__main__":
    main()
