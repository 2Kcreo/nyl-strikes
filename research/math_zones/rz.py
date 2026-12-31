# Decided before looking at results. Bars: 2-min NQ (Nov 16-Dec 30). Turn = zigzag high/low with a 40-pt reversal.
# "Ticked" = the turn's extreme is within 3 pts of a zone's middle. Control = same zones slid by 6..60 pts (keeps the same number and spacing).
import sys; sys.path.insert(0,"/home/claude/gd")
from cal import *
import bisect,random
S=sorted((dt.datetime.strptime(k,"%Y-%m-%d %H:%M"),v) for k,v in B["2m"].items()); T=[x[0] for x in S]
S5=sorted((dt.datetime.strptime(k,"%Y-%m-%d %H:%M"),v) for k,v in B["5m"].items()); T5=[x[0] for x in S5]
def w(a,b,five=False):
    s,t=(S5,T5) if five else (S,T); return s[bisect.bisect_left(t,a):bisect.bisect_left(t,b)]
def at(d,h,m=0): return dt.datetime.combine(d,dt.time(h,m))
def turns(bs,R=40):
    out=[];d=0;hi=lo=None
    for t,b in bs:
        if hi is None: hi=(b[1],t);lo=(b[2],t)
        if b[1]>hi[0]: hi=(b[1],t)
        if b[2]<lo[0]: lo=(b[2],t)
        if d>=0 and hi[0]-b[2]>=R and t>hi[1]: out.append((hi[0],'H',hi[1]));d=-1;lo=(b[2],t);hi=(b[1],t)
        elif d<=0 and b[1]-lo[0]>=R and t>lo[1]: out.append((lo[0],'L',lo[1]));d=1;hi=(b[1],t);lo=(b[2],t)
    return out
days=sorted({t.date() for t in T5 if t.weekday()<5 and dt.time(9,30)<=t.time()<dt.time(16)})
HIS=[28199.4,28170.6,28150.8,28130.9,28106.1,28081.6,28057.0,28036.3,28007.6,27988.1,27959.0,27939.3,27923.5,27903.9,27885.2]
