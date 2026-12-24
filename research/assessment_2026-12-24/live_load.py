import json, datetime as dt, numpy as np, collections
from zoneinfo import ZoneInfo
ET = ZoneInfo("America/New_York"); P = "/home/claude/nyl-strikes/research/livecheck/"
def load(name):
    m = {}
    for iv in ("2m", "1m"):                       # 1m overrides 2m where both exist
        for t, o, h, l, c, v in json.load(open(P + f"{name}_{iv}.json")):
            z = dt.datetime.fromtimestamp(t, ET); m[(z.date().isoformat(), z.hour * 60 + z.minute, iv)] = (o, h, l, c, v)
    by = collections.defaultdict(dict)
    for (d, mi, iv), r in m.items():
        if iv == "1m" or mi not in by[d]: by[d][mi] = r if iv == "1m" else by[d].get(mi, r)
    return by
NQ, QQ, NX = load("NQF"), load("QQQ"), load("NDX")
if __name__ == "__main__":
    for d in sorted(NQ):
        if d < "2026-11-16": continue
        n = NQ[d]; q = QQ.get(d, {}); has1 = any(k for k in n) 
        print(d, "NQ bars", len(n), "RTH", sum(570 <= k < 960 for k in n), "QQQ pre 9:00-9:29", sum(540 <= k < 570 for k in q), "QQQ RTH", sum(570 <= k < 960 for k in q))
