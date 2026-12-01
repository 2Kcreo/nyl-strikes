"""Probe: which ThetaData option trade endpoints work, and how big one day of QQQ 0-1 DTE trades is."""
import os, time, inspect, datetime as dt, feeds
t = feeds.Theta(lambda: os.environ.get("THETADATA_API_KEY", ""))
c = t._c()
names = [n for n in dir(c) if n.startswith(("option_history", "option_snapshot", "stock_history", "index_history"))]
print("METHODS", names)
for fn in ["option_history_trade_quote", "option_history_trade", "option_history_trade_greeks_first_order",
           "option_history_greeks_first_order", "option_history_trade_greeks", "option_history_ohlc", "stock_history_ohlc"]:
    if not hasattr(c, fn): print("MISSING", fn); continue
    print("SIG", fn, inspect.signature(getattr(c, fn)))
    kw = dict(symbol="QQQ", expiration="*", date=dt.date(2026, 11, 20), max_dte=1, strike_range=30)
    if fn.startswith("stock"): kw = dict(symbol="QQQ", date=dt.date(2026, 11, 20), interval="1m")
    if fn in ("option_history_ohlc", "option_history_greeks_first_order"): kw["interval"] = "1m"; kw.pop("max_dte", None)
    s = time.time()
    try:
        df = t._df(fn, **{k: v for k, v in kw.items() if k in inspect.signature(getattr(c, fn)).parameters})
        print("OK", fn, round(time.time() - s, 1), "s", None if df is None else df.shape)
        if df is not None and len(df): print(df.head(3).to_string()[:1500]); print(list(df.columns))
    except Exception as e:
        print("FAIL", fn, round(time.time() - s, 1), type(e).__name__, str(e)[:300])
