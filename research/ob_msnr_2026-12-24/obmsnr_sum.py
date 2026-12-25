import pickle, json, numpy as np, collections
import summarise as SM
rows = pickle.load(open("obmsnr_rows.pkl", "rb"))
by = collections.OrderedDict()
for r in rows: by.setdefault(r["var"], []).append(r)
days = sorted({r["day"] for r in rows}); MID = days[len(days) // 2]
out = {"period": [days[0], days[-1]], "days": len(days), "split": MID, "results": {}}
for v, R in by.items():
    o = {"zones_per_day": round(np.mean([r["nz"] for r in R]), 1)}
    for t in (15, 30):
        o[f"level_t{t}"] = SM.lv_lift(R, t)
    for k in ("reject2.0", "reclaim2.0", "sweep2.0"):
        if k not in R[0]: continue
        o[k] = SM.tr_stats(R, k)
        o[k + "_halves"] = [SM.tr_stats([r for r in R if r["day"] < MID], k).get("edgeR"), SM.tr_stats([r for r in R if r["day"] >= MID], k).get("edgeR")]
    out["results"][v] = o
    l15 = o["level_t15"]; l30 = o["level_t30"]
    print(f"\n## {v}  zones/day {o['zones_per_day']}")
    if l15: print(f"   level lift t15 {l15['lift']:+.3f} {l15['ci']}  t30 {l30['lift']:+.3f} {l30['ci']}")
    for k in ("reject2.0", "reclaim2.0", "sweep2.0"):
        if k in o and o[k].get("n"):
            s = o[k]; print(f"   {k}: n {s['n']} win {s['win']}% meanR {s['meanR']:+.3f} {s['meanR_ci']} ${s['usd_per_trade']} | random {s['randomR']:+.3f} edge {s['edgeR']:+.3f} {s['edge_ci']} halves {o[k+'_halves']}")
json.dump(out, open("obmsnr_results.json", "w"), indent=1, default=float)
