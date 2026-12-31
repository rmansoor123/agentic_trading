"""Today's stocks for the leader-dip rule: growing company, strong 6-month and at least medium 3-month trend, 5-15% under the 20-day high, then a close above the last three closes."""
import sys,numpy as np,pandas as pd
exec(open("docs/research/code/trend_windows.py").read().split("def sets(t)")[0]); t=len(c)-1
mc=pd.read_parquet("data/metrics.parquet").set_index("ticker").market_cap.reindex(cols)/1e9
base=(E==1)&(G["6M"]==3)&(G["3M"]>=2)&ok; h=c.shift(1).rolling(3).max().to_numpy(); prev=(c.shift(1)/c.shift(1).rolling(20).max()-1).to_numpy(); now=(c/c.rolling(20).max()-1).to_numpy(); need=c.rolling(3).max().to_numpy()
fired=base&(prev<=-.05)&(prev>=-.15)&(C>h); X=pd.DataFrame({"ind":ind,"cap":mc.round(1),"close":raw.iloc[-1].round(2),"dip":now[t].round(3),"needs":(need[t]*raw.iloc[-1].to_numpy()/C[t]).round(2)},index=cols)
for k in range(2,-1,-1): print("triggered",c.index[t-k],[x for x in np.array(cols)[fired[t-k]&(mc>=1).to_numpy()]])
w=base[t]&(now[t]<=-.05)&(now[t]>=-.15)&~fired[t]&(mc>=1).to_numpy(); print("waiting",w.sum()); print(X[w].sort_values("cap",ascending=False).to_string())
