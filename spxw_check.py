"""One small check: does this ThetaData plan return SPXW / SPX options? Prints counts and times only. Saves nothing."""
import datetime as dt, numpy as np, pandas as pd, ivlong
def ask(label, fn, **kw):
    try: d = ivlong.call(fn, tries=2, **kw)
    except Exception as e: print(f"{label}: FAILED ({type(e).__name__}: {str(e)[:80]})"); return None
    if d is None: print(f"{label}: no data"); return None
    t = pd.to_datetime(d.timestamp) if "timestamp" in d else None
    ks = sorted(d.strike.unique()) if "strike" in d else []
    print(f"{label}: OK rows={len(d)} strikes={len(ks)} ({ks[0] if len(ks) else '-'}..{ks[-1] if len(ks) else '-'}) expiries={sorted(set(map(str, d.expiration)))[:4] if 'expiration' in d else '-'}"
          + (f" time {t.min()} -> {t.max()}" if t is not None else ""))
    return d
for day in (dt.date(2026, 12, 23), dt.date(2026, 8, 5), dt.date(2024, 11, 18)):
    q = ask(f"{day} SPXW quotes 1m", "option_history_quote", symbol="SPXW", expiration="*", date=day, interval="1m", max_dte=0, strike_range=5)
    ask(f"{day} SPXW OHLC/volume 1m", "option_history_ohlc", symbol="SPXW", expiration=day, date=day, interval="1m", strike_range=5)
    o = ask(f"{day} SPXW open interest", "option_history_open_interest", symbol="SPXW", expiration="*", date=day, max_dte=1, strike_range=20)
    if o is not None: print("   open interest total", int(o.open_interest.sum()), "| zero rows", int((o.open_interest == 0).sum()))
    if q is not None:      # SPX price from put-call parity on the same-day options (no index plan needed)
        q = q[(q.bid > 0) & (q.ask > 0)].copy(); q["mid"] = (q.bid + q.ask) / 2; q["c"] = q.right.astype(str).str.upper().str[0]
        p = q.pivot_table(index=["timestamp", "strike"], columns="c", values="mid").dropna().reset_index()
        p["S"] = p.strike + p.C - p.P; p["gap"] = (p.C - p.P).abs()
        s = p.sort_values("gap").groupby("timestamp").S.agg(lambda v: v.head(5).median()); sd = p.sort_values("gap").groupby("timestamp").S.agg(lambda v: v.head(5).std())
        print(f"   SPX from parity: minutes={len(s)} first={s.iloc[0]:.2f} 15:59={s[s.index.astype(str).str.contains('15:59')].tolist()} typical disagreement between strikes={sd.median():.2f} pts")
ask("2026-12-17 SPX (AM monthly) open interest", "option_history_open_interest", symbol="SPX", expiration="*", date=dt.date(2026, 12, 17), max_dte=2, strike_range=5)
ask("2026-12-23 NDXP quotes 1m (control, known to work)", "option_history_quote", symbol="NDXP", expiration="*", date=dt.date(2026, 12, 23), interval="1m", max_dte=0, strike_range=3)
