import json,datetime as dt,numpy as np
from zoneinfo import ZoneInfo
ET=ZoneInfo("America/New_York"); R="/home/claude/nyl-strikes/"
B={}
for tf in("1m","2m","5m"):
    s=int(tf[0])*60
    B[tf]={dt.datetime.fromtimestamp(b[0],ET).strftime("%Y-%m-%d %H:%M"):b[1:5] for b in json.load(open(R+f"research/livecheck/NQF_{tf}.json")) if b[0]%s==0 and b[2] and b[3]}
def agg(day,hhmm,n):
    t=dt.datetime.strptime(f"{day} {hhmm}","%Y-%m-%d %H:%M"); r=[B["1m"].get((t+dt.timedelta(minutes=i)).strftime("%Y-%m-%d %H:%M")) for i in range(n)]; r=[x for x in r if x]
    return (r[0][0],max(x[1] for x in r),min(x[2] for x in r),r[-1][3]) if r else None
def fit(pts):                       # [(y_px, price)]
    y=np.array([p[0] for p in pts],float);p=np.array([p[1] for p in pts]);A=np.vstack([y,np.ones_like(y)]).T;c,_,_,_=np.linalg.lstsq(A,p,rcond=None);return c,p-A@c
def locate(day,feats,x0,dx,tfs=(1,2,3,5,15),t0="00:00",t1="23:55"):
    """feats [(x,y,'h'|'l')] -> best (tf, time of x0 bar, coef, max residual)"""
    best=[]
    base=dt.datetime.strptime(day+" "+t0,"%Y-%m-%d %H:%M"); n=int((dt.datetime.strptime(day+" "+t1,"%Y-%m-%d %H:%M")-base).total_seconds()/60)
    for tf in tfs:
        src=B["5m"] if tf%5==0 else B["1m"]; st=5 if tf%5==0 else 1
        for m in range(0,n,tf):
            s=base+dt.timedelta(minutes=m); P=[]
            for x,y,k in feats:
                i=round((x-x0)/dx); t=s+dt.timedelta(minutes=i*tf)
                rr=[src.get((t+dt.timedelta(minutes=q)).strftime("%Y-%m-%d %H:%M")) for q in range(0,tf,st)]; rr=[r for r in rr if r]
                if not rr: P=None;break
                P.append((y,max(r[1] for r in rr) if k=="h" else min(r[2] for r in rr)))
            if P:
                c,r=fit(P)
                if c[0]<0: best.append((float(np.sqrt((r**2).mean())),tf,s.strftime("%H:%M"),c,r))
    best.sort(key=lambda z:z[0]); return best[:3]
def locate2(day,feats,x0,dxs,tf=1,t0="07:00",t1="14:00",tol=1):
    best=[];base=dt.datetime.strptime(day+" "+t0,"%Y-%m-%d %H:%M"); n=int((dt.datetime.strptime(day+" "+t1,"%Y-%m-%d %H:%M")-base).total_seconds()/60)
    for dx in dxs:
        for m in range(0,n,tf):
            s=base+dt.timedelta(minutes=m);P=[]
            for x,y,k in feats:
                t=s+dt.timedelta(minutes=round((x-x0)/dx)*tf)
                rr=[B["1m"].get((t+dt.timedelta(minutes=q)).strftime("%Y-%m-%d %H:%M")) for q in range(-tol*tf,(tol+1)*tf)];rr=[r for r in rr if r]
                if not rr:P=None;break
                P.append((y,max(r[1] for r in rr) if k=="h" else min(r[2] for r in rr)))
            if P:
                c,r=fit(P)
                if c[0]<0:best.append((float(np.sqrt((r**2).mean())),tf,s.strftime("%H:%M")+" dx%.2f"%dx,c,r))
    best.sort(key=lambda z:z[0]);return best[:3]
