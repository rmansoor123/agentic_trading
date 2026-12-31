import sys,warnings
warnings.filterwarnings("ignore"); sys.path.insert(0,"src")
import numpy as np,pandas as pd
from barstore.intel import lifecycle as W,setups as S,study as Y
from barstore.lab import engine as E,evidence as V
from barstore.opportunity import features as F
from barstore.system.detectors import Data
B="data/"
D=Data(B+"testset",start="2001-06-01",end="2013-12-31"); b=W.base(D.c,D.spy)
ok=F.eligible(D).to_numpy(bool)&D.o.notna().to_numpy()&(np.array(D.I)>="2003-01-01")[:,None]
C=D.c.where(D.o.notna()).to_numpy(); w={"open":D.o.to_numpy(),"high":D.h.to_numpy(),"low":D.l.to_numpy(),"close":C,"atr":np.full(C.shape,np.nan)}
cost=E.costs(D.dv.to_numpy()); f=lambda e:f"{e['mean']*100:+.2f}({e['low']*100:+.2f},{e['high']*100:+.2f}) p{e['p']:.3f}" if e else "-"
print("stocks that could be traded, per year",{y:int(ok[[i for i,d in enumerate(D.I) if d[:4]==str(y)]].any(0).sum()) for y in range(2003,2014)})
for name in ("medium","long"):
    x=W.category(name,D.c,D.v,b)
    for wave in (1,-1):
        z=E.simulate(w,S.starts(x[wave]["stage"],W.DECAY)&ok,wave,"open",out=E.Exit(days=S.HOLD[name]),cost=cost,borrow=E.BORROW)
        bad=(z["how"].eq("stopped trading").to_numpy()&D.lost[z["j"]])|(D.doubted[z["leave"]+1,z["j"]]>D.doubted[z["enter"]+1,z["j"]])
        z=z[z["full"].to_numpy()&~bad].reset_index(drop=True)
        q=pd.DataFrame({"d":D.I[z["t"]],"net":z["net"],"ex":z["net"]-E.against_average(z,w,ok,wave,"open")})
        q.to_parquet(B+f"lab/held_{name}_{wave}.parquet")
        print("HELD BACK",name,"buy" if wave>0 else "short",len(q),f(Y.sure(q.ex,q.d,S.HOLD[name])),f"net {q.net.mean()*100:+.2f} win {(q.net>0).mean():.2f}",(q.groupby(q.d.str[:4]).ex.mean()*100).round(1).to_dict(),flush=True)
