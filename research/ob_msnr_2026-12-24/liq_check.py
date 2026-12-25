import pickle, numpy as np, collections, json, sys
import summarise as SM
rows = pickle.load(open("obmsnr_rows.pkl", "rb"))
q = lambda k: f"{k[:4]}Q{(int(k[5:7]) - 1) // 3 + 1}"
out = {}
for v in ("Liquidity 1m live at 9:30", "Liquidity 3m live at 9:30", "Liquidity 5m live at 9:30", "Liquidity 15m live at 9:30"):
    R = [r for r in rows if r["var"] == v]; o = {}
    for Q in sorted({q(r["day"]) for r in R}):
        s = SM.tr_stats([r for r in R if q(r["day"]) == Q], "reclaim2.0"); o[Q] = (s.get("n"), s.get("meanR"), s.get("edgeR"))
    out[v] = o; print(v); [print("  ", k, x) for k, x in o.items()]
# cost sensitivity for the liquidity reclaim (re-run trades with 4 ticks slippage) on 5m and 1m levels
import assess as A, obmsnr_test as OT
