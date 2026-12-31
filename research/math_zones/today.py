from rz import *
d=dt.date(2026,12,30)
for nm,a,b in(("9:30-10:46 (his picture)",at(d,9,30),at(d,10,46)),("9:30-16:00",at(d,9,30),at(d,16))):
    bs=w(a,b);tr=[x for x in turns(bs) if 27882<x[0]<28203]
    dist=lambda p,sh=0:min(abs(p-(z+sh)) for z in HIS)
    print(nm,"turns",[(round(p,2),k,t.strftime("%H:%M"),round(dist(p),1)) for p,k,t in tr])
    hit=sum(dist(p)<=3 for p,k,t in tr); sl=[sum(dist(p,s*x)<=3 for p,k,t in tr) for x in np.arange(4,25,.5) for s in(1,-1)]
    print("  ticked",hit,"of",len(tr),"| slid copies average %.1f, best %d, share of slides that do as well or better %.0f%%"%(np.mean(sl),max(sl),100*np.mean(np.array(sl)>=hit)))
g=np.arange(27885,28199,.25);print("share of ALL prices within 3 pts of a zone: %.0f%%, within 5 pts: %.0f%%"%(100*np.mean([min(abs(p-z) for z in HIS)<=3 for p in g]),100*np.mean([min(abs(p-z) for z in HIS)<=5 for p in g])))
