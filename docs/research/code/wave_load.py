import sys,numpy as np,pandas as pd,time
sys.path[:0]=["src"]
from barstore.lab import fast_bars
from barstore import sessions
t0=time.time()
sec=pd.read_parquet("data/securities.parquet"); tc=[c for c in ("type","security_type","asset_type") if c in sec]
if tc: sec=sec[sec[tc[0]].astype(str).str.contains("Common",case=False)]
ind=sec.dropna(subset=["industry"]).drop_duplicates("ticker").set_index("ticker").industry; ind=ind[ind.astype(str).str.len()>1]
b=pd.read_parquet("data/bars.parquet",columns=["ticker","date"],filters=[("ticker","==","SPY"),("date",">=","2013-06-01")]); days=sorted(b.date.astype(str))
w=fast_bars.tables("data",[*ind.index,"SPY"],days[0],days[-1],days,true_dividends=True)
c=w["close"].where(w["volume"]>0); raw=w["raw_close"]; dv=(raw*w["volume"]).rolling(20,min_periods=15).median()
w["volume"].to_pickle(sys.argv[1]+"/wvol.pkl"); c.to_pickle(sys.argv[1]+"/wc.pkl"); dv.to_pickle(sys.argv[1]+"/wdv.pkl"); raw.to_pickle(sys.argv[1]+"/wraw.pkl"); ind.to_pickle(sys.argv[1]+"/wind.pkl"); print(c.shape,ind.nunique(),round(time.time()-t0))
