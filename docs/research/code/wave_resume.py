import sys,warnings,time,json
warnings.filterwarnings("ignore"); sys.path.insert(0,"src")
import numpy as np,pandas as pd
from barstore.intel import lifecycle as W,setups as S,study as Y
from barstore.lab import engine as E
from barstore.opportunity import features as F
from barstore.system.detectors import Data
B="data/"; name=sys.argv[1]
D=Data(B+"testset",start="2012-06-01"); b=W.base(D.c,D.spy); x=W.category(name,D.c,D.v,b)
ok=F.eligible(D).to_numpy(bool)&D.o.notna().to_numpy()&(np.array(D.I)>="2014-01-01")[:,None]
C=D.c.where(D.o.notna()).to_numpy(); w={"open":D.o.to_numpy(),"high":D.h.to_numpy(),"low":D.l.to_numpy(),"close":C,"atr":np.full(C.shape,np.nan)}
cost=E.costs(D.dv.to_numpy()); f=lambda e:f"{e['mean']*100:+.2f}({e['low']*100:+.2f},{e['high']*100:+.2f}) p{e['p']:.3f}" if e else "-"
rng=np.random.default_rng(3)
def go(sig,side,stop,label,hold):
    z=E.simulate(w,sig&ok,side,"open",out=E.Exit(days=hold,stop_at=stop),cost=cost,borrow=E.BORROW)
    bad=(z["how"].eq("stopped trading").to_numpy()&D.lost[z["j"]])|(D.doubted[z["leave"]+1,z["j"]]>D.doubted[z["enter"]+1,z["j"]])
    z=z[z["full"].to_numpy()&~bad].reset_index(drop=True)
    q=pd.DataFrame({"d":D.I[z["t"]],"net":z["net"],"ex":z["net"]-E.against_average(z,w,ok,side,"open"),"cost":z["cost"]})
    r=Y.setup(q,hold)
    print(name,label,"buy" if side>0 else "short",len(q),f(r["learn"]["ex"]),f(r["check"]["ex"]),"all",f(r["all"]["ex"]),f"net {q.net.mean()*100:+.2f} cost {q.cost.mean()*100:.2f}",flush=True)
    return q
h=S.HOLD[name]; sd=b["sd"].to_numpy()
rand=rng.random(C.shape)<0.004
for side in (1,-1):
    go(rand,side,None,"RANDOM time",h); go(rand,side,C*(1-side*S.unit(sd,W.CATEGORIES[name][1])),"RANDOM stop",h)
for wave in (1,-1):
    for kind in ("ending","failed"):
        q=go(S.starts(x[wave]["stage"],S.TYPES[kind][1]),wave,None,"RESUME after "+kind,h)
        q.to_parquet(B+f"lab/resume_{name}_{wave}_{kind}.parquet")
        if kind=="ending": print("  by year",(q.groupby(q.d.str[:4]).ex.mean()*100).round(1).to_dict())
