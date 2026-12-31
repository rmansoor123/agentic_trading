"""The five-window trend grade on the 95 ETFs, and on cybersecurity stocks, which the vendor files under Software - Infrastructure."""
import sys,numpy as np,pandas as pd,yaml
W={"1M":21,"2M":42,"3M":63,"6M":126,"12M":252}
def grades(c,spy):
    sd=c.pct_change(fill_method=None).sub(spy.pct_change(fill_method=None),axis=0).rolling(126,min_periods=100).std(); o={}
    for k,n in W.items():
        a=c.rolling(n).mean(); p=n//3; h,l=c.rolling(p).max(),c.rolling(p).min(); z=(c/c.shift(n)).sub(spy/spy.shift(n),axis=0)/(sd*n**.5); q=max(n//4,3); f=max(n//5,4); g=lambda v:v.iloc[-1].astype(int)
        u=((c>a)&(a>a.shift(q))).iloc[-1]; d=((c<a)&(a<a.shift(q))).iloc[-1]
        pu=g((h>h.shift(p))&(h.shift(p)>h.shift(2*p)))+g((l>l.shift(p))&(l.shift(p)>l.shift(2*p)))+g(z>=.5)+g(c.rolling(f).max()>=c.rolling(n).max()); pdn=g((h<h.shift(p))&(h.shift(p)<h.shift(2*p)))+g((l<l.shift(p))&(l.shift(p)<l.shift(2*p)))+g(z<=-.5)+g(c.rolling(f).min()<=c.rolling(n).min())
        o[k]=np.where(u,np.clip(pu,1,3).where(pu<3,3),0)-np.where(d,np.clip(pdn,1,3).where(pdn<3,3),0); o["r"+k]=(c.iloc[-1]/c.iloc[-1-n]-1).round(3)
    return pd.DataFrame(o,index=c.columns)
e=pd.read_parquet("data/market_map/etf_returns.parquet").pivot(index="date",columns="ticker",values="ret"); L=(1+e.fillna(0)).cumprod().where(e.notna().cumsum()>0); lab={t:l for g in yaml.safe_load(open("config.yaml"))["market_map"]["areas"] for t,l in g["etfs"].items()}
g=grades(L,L["SPY"]); g.insert(0,"name",[lab.get(t,"") for t in g.index]); g["sum"]=g[list(W)].sum(axis=1); print(g.sort_values(["sum","r3M"],ascending=False).head(18).to_string()); print(g.sort_values(["sum","r3M"]).head(14).to_string())
c=pd.read_pickle(sys.argv[1]+"/wc.pkl"); cy=[t for t in "PANW CRWD FTNT ZS OKTA S CHKP RBRK QLYS TENB VRNS RPD NET SAIL GEN NTSK".split() if t in c]; x=grades(c[cy].ffill(limit=3),c["SPY"]); print(x.to_string()); print("strong share",{k:round((x[k]==3).mean(),2) for k in W})
i=pd.read_pickle(sys.argv[1]+"/wind.pkl"); print(i.reindex(cy).value_counts().to_dict())
