from recipes import *
import rz
SL=[s*x for x in np.arange(6,61,2.) for s in(1,-1)]
def run(DD,five,keys):
    acc={k:[] for k in keys}
    for d in DD:
        i=days.index(d)
        if i<2: continue
        rz_w=w
        try:
            o=w(at(d,9,25),at(d,9,30),True); 
            if not o: continue
            F=recipes_5(d,o[-1][1][3])
        except Exception as e: continue
        bs=w(at(d,9,30),at(d,16),five); tr=turns(bs)
        if len(bs)<60: continue
        lo,hi=min(b[2] for _,b in bs),max(b[1] for _,b in bs)
        for k in keys:
            v=np.array(sorted(F[k])); h=lambda sh:sum(np.abs(v+sh-p).min()<=3 for p,_,_ in tr); dd=lambda sh:sum(np.abs(v+sh-e).min()<=3 for e in(lo,hi))
            acc[k].append((h(0),len(tr),np.mean([h(s) for s in SL]),dd(0),np.mean([dd(s) for s in SL])))
    return acc
def recipes_5(d,O):
    on=w(at(d-dt.timedelta(days=1),18),at(d,9,30),True); on=on if len(on)>50 else w(at(d,0),at(d,9,30),True); oH,oL=hl(on); i=days.index(d); C=w(at(days[i-1],9,30),at(days[i-1],16),True)[-1][1][3]
    return {"Overnight fibs":[oL+q*(oH-oL) for q in f32(0)],"Overnight fibs inside+1 range":[oL+(k+q)*(oH-oL) for k in(-1,0,1) for q in FIB],"Std-dev steps 0.5":[x for k in np.arange(0,6.5,.5) for x in(oH+k*(oH-oL),oL-k*(oH-oL))],"Percent from close 0.08%":[C*(1+k*.0008) for k in range(-40,41)]}
keys=["Overnight fibs","Overnight fibs inside+1 range","Std-dev steps 0.5","Percent from close 0.08%"]
rnd=random.Random(5)
for nm,DD in(("UNSEEN Oct 20-Nov 16",[d for d in days if d<=dt.date(2026,11,16)]),("seen Nov 17-Dec 30",[d for d in days if d>=dt.date(2026,11,17)])):
    a=run(DD,True,keys); print(nm)
    for k,v in a.items():
        f=lambda v:100*(sum(x[0] for x in v)-sum(x[2] for x in v))/sum(x[1] for x in v); bt=sorted(f(rnd.choices(v,k=len(v))) for _ in range(3000)); n=sum(x[1] for x in v)
        print("  %-32s days %d turns %d ticked %.1f%% slid %.1f%% edge %+.1f (%+.1f..%+.1f) day hi/lo %.0f%% vs %.0f%%"%(k,len(v),n,100*sum(x[0] for x in v)/n,100*sum(x[2] for x in v)/n,f(v),bt[150],bt[2850],100*sum(x[3] for x in v)/2/len(v),100*sum(x[4] for x in v)/2/len(v)))
# how density alone makes "top ticks": random grids with his spacing
print("\nRANDOM zones, no math at all: chance the day's high or low lands within 3 pts of one")
DD=[d for d in days if d>=dt.date(2026,10,21)]; ext=[]
for d in DD:
    bs=w(at(d,9,30),at(d,16),True)
    if len(bs)>=60: ext.append((max(b[1] for _,b in bs),min(b[2] for _,b in bs),len(turns(bs))))
for gap in(100,50,35,22.4,15):
    r=np.random.default_rng(1); one=[];any_=[];cnt=[]
    for _ in range(300):
        for h,l,n in ext:
            x=np.cumsum(r.uniform(.7*gap,1.3*gap,int(1400/gap)))+l-300; a=np.abs(x-h).min()<=3; b=np.abs(x-l).min()<=3; one+=[a,b]; any_.append(a or b)
    print("  a zone every %.0f pts: high or low ticked on %.0f%% of days; each turn %.0f%%"%(gap,100*np.mean(any_),100*np.mean(one)))
print("turns of 40+ pts per day (median):",np.median([n for *_,n in ext]))
