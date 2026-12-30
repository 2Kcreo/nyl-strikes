import match2 as M, match
from match import *
import io,contextlib
rows=[]
def load(sym):
    d=sorted((dt.datetime.fromtimestamp(b[0],ET).replace(tzinfo=None),b[1:5]) for b in json.load(open(R+f"research/livecheck/{sym}_5m.json")) if b[2] and b[3])
    return d
S={"QQQ":load("QQQ"),"QQQ (9:30-4 only)":[x for x in load("QQQ") if dt.time(9,30)<=x[0].time()<dt.time(16)],"NDX":load("NDX")}
for nm0,ser in S.items():
    TT=[x[0] for x in ser]
    for days in(10,40):
        acc={}
        for ds,h in HIS.items():
            g=json.load(open(D+f"gexdex/{ds}.json"));r=g["NDX" if nm0=="NDX" else "QQQ"]["ratio"]
            M.win=lambda a,b:[(t,[v*r for v in x]) for t,x in ser[bisect.bisect_left(TT,a):bisect.bisect_left(TT,b)]]
            pts=h["L"]+[(a+b)/2 for a,b in h["Z"]];ed=[x for z in h["Z"] for x in z]
            for k,v in M.cand(ds,days,False).items():
                v=np.array(sorted(v)) if v else np.array([0.])
                for nm,Q in(("lines",pts),("zone edges",ed)):
                    if not Q:continue
                    hit=lambda sh:sum(np.abs(v+sh-p).min()<=2 for p in Q); sh=[s*x for x in np.arange(7,66,1.) for s in(1,-1)]
                    a=acc.setdefault((k,nm),[0,0,np.zeros(len(sh))]);a[0]+=hit(0);a[1]+=len(Q);a[2]+=np.array([hit(x) for x in sh])
        for (k,nm),a in acc.items():rows.append(((a[0]-a[2].mean())/max(.7,a[2].std()),nm0,k,nm,days,100*a[0]/a[1],100*a[2].mean()/a[1],(a[2]>=a[0]).mean()))
rows.sort(reverse=True);print("tests",len(rows),"| with p<=0.01:",sum(r[-1]<=.01 for r in rows),"| expected by luck ~",round(len(rows)*.01))
for r in rows[:10]:print("z=%.1f %-18s %-32s %-10s %dd match %.1f%% shifted %.1f%% p=%.3f"%r)
