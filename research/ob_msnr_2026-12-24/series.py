"""Continuous NQ 1-minute bars across all tape days (only minutes with trades), with ET wall-clock minute stamps."""
import pickle, numpy as np, datetime as dt, os
C = "/home/claude/tape/cache/"
DAYS = sorted(f[:10] for f in os.listdir(C))
T, O, H, L, Cl, DI, MI = [], [], [], [], [], [], []
EP = dt.datetime(2020, 1, 1)
for di, d in enumerate(DAYS):
    x = pickle.load(open(C + d + ".pkl", "rb"))
    if "gclose" not in x: continue
    base = (dt.datetime.fromisoformat(d) - dt.timedelta(days=1)).replace(hour=18) - EP
    b0 = int(base.total_seconds() // 60)
    gc, gh, gl, n = x["gclose"], x["ghi"], x["glo"], x["gcount"]
    for m in range(1380):
        if n[m] <= 0: continue
        T.append(b0 + m); H.append(gh[m]); L.append(gl[m]); Cl.append(gc[m]); DI.append(di); MI.append(m)
T, H, L, Cl, DI, MI = map(np.array, (T, H, L, Cl, DI, MI))
O = np.concatenate([[Cl[0]], Cl[:-1]])           # 1-min open ~ previous close (continuous futures)
np.savez("series.npz", T=T, O=O, H=H, L=L, C=Cl, DI=DI, MI=MI, DAYS=np.array(DAYS))
print(len(T), "bars", DAYS[0], DAYS[-1])
