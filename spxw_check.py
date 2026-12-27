"""Rerun of the parity part only: SPX price from same-day SPXW quotes. Prints numbers only."""
import datetime as dt, numpy as np, pandas as pd, ivlong
for day in (dt.date(2026, 12, 23), dt.date(2026, 12, 24)):
    q = ivlong.call("option_history_quote", tries=2, symbol="SPXW", expiration=day, date=day, interval="1m", strike_range=30)
    if q is None: print(day, "no data"); continue
    print(day, "SPX rows", len(q), "strikes", q.strike.min(), q.strike.max(), "expiries", sorted(set(map(str, q.expiration))))
    q = q[(q.bid > 0) & (q.ask > 0)].copy(); q["mid"] = (q.bid + q.ask) / 2; q["c"] = q.right.astype(str).str.upper().str[0]
    p = q.pivot_table(index=["timestamp", "strike"], columns="c", values="mid").dropna().reset_index()
    p["S"] = p.strike + p.C - p.P; p["gap"] = (p.C - p.P).abs(); p = p.sort_values("gap")
    g = p.groupby("timestamp").S; s = g.agg(lambda v: v.head(5).median()); sd = g.agg(lambda v: v.head(5).std())
    pick = {t: [round(float(v), 2) for v in s[s.index.astype(str).str.contains(" " + t)]] for t in ("09:31", "10:00", "11:00", "12:00", "12:59", "13:00", "13:14", "15:00", "15:59", "16:00")}
    print("  SPX parity", pick, "| spread between strikes: median", round(float(sd.median()), 3), "worst", round(float(sd.max()), 2), "| minutes", len(s))
