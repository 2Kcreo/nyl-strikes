from match import *
def cand(ds,days,adj):
    now=dt.datetime.fromisoformat(ds+"T09:30"); post=ds>="2026-12-14"
    W=[]
    for t,b in win(now-dt.timedelta(days=days),now):
        k=1.0100 if adj and post and t<dt.datetime(2026,12,13,18) else 1.0
        W.append((t,[x*k for x in b]))
    F={}
    def tfc(tf):
        o={}
        for t,b in W:
            s=t-dt.timedelta(hours=18);k=(s.date(),(s.hour*60+s.minute)//tf) if tf<10000 else (s.isocalendar()[:2],0)
            x=o.setdefault(k,[b[0],b[1],b[2],b[3]]);x[1]=max(x[1],b[1]);x[2]=min(x[2],b[2]);x[3]=b[3]
        return list(o.values())
    for tf,nm in((60,"1h"),(90,"90m"),(120,"2h"),(240,"4h"),(1440,"daily"),(10080,"weekly")):
        C=tfc(tf);F[f"{nm} opens"]=[c[0] for c in C];F[f"{nm} closes"]=[c[3] for c in C];F[f"{nm} highs"]=[c[1] for c in C];F[f"{nm} lows"]=[c[2] for c in C]
        F[f"{nm} 50% of candle"]=[(c[1]+c[2])/2 for c in C]
        a=[];m=[]
        for i in range(1,len(C)-1):
            for lo,hi in((C[i-1][1],C[i+1][2]),(C[i+1][1],C[i-1][2])):
                if hi>lo:a+=[lo,hi];m.append((lo+hi)/2)
        F[f"{nm} FVG edges"]=a;F[f"{nm} FVG middles"]=m
        F[f"{nm} MSNR flips"]=[C[i][3] for i in range(len(C)-1) if (C[i][3]>C[i][0])!=(C[i+1][3]>C[i+1][0])]
        F[f"{nm} swing points"]=[C[i][1] for i in range(1,len(C)-1) if C[i][1]>max(C[i-1][1],C[i+1][1])]+[C[i][2] for i in range(1,len(C)-1) if C[i][2]<min(C[i-1][2],C[i+1][2])]
    for hm in("00:00","02:00","03:00","08:30","09:30","10:00","13:30","14:00","16:00","18:00"):
        F[f"{hm} opens"]=[b[0] for t,b in W if t.strftime("%H:%M")==hm]
    g=[];gm=[];pr=None
    for t,b in W:
        if pr and (t-pr[0]).total_seconds()>1500:g+=[pr[1][3],b[0]];gm.append((pr[1][3]+b[0])/2)
        pr=(t,b)
    F["Overnight / weekend gaps (edges)"]=g;F["Overnight / weekend gaps (middle)"]=gm
    # RTH opening gaps (16:00/16:15 close -> 9:30)
    r=[];p=None
    for t,b in W:
        h=t.strftime("%H:%M")
        if h=="09:30" and p:r+=[p,b[0]]
        if h=="16:10":p=b[3]
    F["RTH gaps (16:15 close to 9:30)"]=r
    return F
rows=[]
for days in(10,40):
  for adj in(False,True):
    acc={}
    for ds,h in HIS.items():
        pts=h["L"]+[(a+b)/2 for a,b in h["Z"]];ed=[x for z in h["Z"] for x in z]
        for k,v in cand(ds,days,adj).items():
            v=np.array(sorted(v)) if v else np.array([0.])
            for nm,S in(("lines",pts),("zone edges",ed)):
                if not S:continue
                hit=lambda sh:sum(np.abs(v+sh-p).min()<=1.5 for p in S)
                sh=[s*x for x in np.arange(6,66,1.) for s in(1,-1)]
                a=acc.setdefault((k,nm),[0,0,np.zeros(len(sh))]);a[0]+=hit(0);a[1]+=len(S);a[2]+=np.array([hit(x) for x in sh])
    for (k,nm),a in acc.items(): rows.append(((a[0]-a[2].mean())/max(.7,a[2].std()),k,nm,days,adj,100*a[0]/a[1],100*a[2].mean()/a[1],(a[2]>=a[0]).mean()))
rows.sort(reverse=True);print("tests run",len(rows))
for z,k,nm,d,ad,r,m,p in rows[:18]:print(f"z={z:4.1f} {k:32s} {nm:10s} last {d}d roll-adjusted={ad}  match {r:5.1f}% shifted {m:5.1f}%  p={p:.3f}")
