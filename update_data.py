from pathlib import Path
from datetime import datetime, timezone
import json
import numpy as np
import pandas as pd
import yfinance as yf

ROOT=Path(__file__).resolve().parent
DATA=ROOT/"data"
DATA.mkdir(exist_ok=True)
PRICE=DATA/"daily_prices.csv"
VAL=DATA/"valuation_history.csv"
SIG=DATA/"qqq_signals.csv"
TICKERS=["QQQ","VOO","^VIX","^VXN","^CPC"]

def main():
    old=pd.read_csv(PRICE,parse_dates=["Date"]) if PRICE.exists() else pd.DataFrame()
    start="2000-01-01"
    if not old.empty: start=(pd.to_datetime(old.Date).max()-pd.Timedelta(days=10)).strftime("%Y-%m-%d")
    raw=yf.download(TICKERS,start=start,auto_adjust=True,progress=False,group_by="ticker",threads=True)
    frames=[]
    for t in TICKERS:
        try:
            part=raw[t] if isinstance(raw.columns,pd.MultiIndex) else raw
            if "Close" not in part: continue
            x=part[["Close"]].dropna().reset_index()
            x.columns=["Date","Close"]; x["Ticker"]=t; frames.append(x)
        except Exception as e: print("Skipped",t,e)
    if not frames: raise RuntimeError("No price data downloaded")
    new=pd.concat(frames,ignore_index=True)
    new["Date"]=pd.to_datetime(new.Date).dt.tz_localize(None)
    if not old.empty:
        old["Date"]=pd.to_datetime(old.Date).dt.tz_localize(None)
        new=pd.concat([old,new],ignore_index=True)
    new=new.drop_duplicates(["Date","Ticker"],keep="last").sort_values(["Ticker","Date"])
    enriched=[]
    for t,g in new.groupby("Ticker"):
        g=g.sort_values("Date").copy()
        g["PrevClose"]=g.Close.shift(1)
        g["MA200"]=g.Close.rolling(200,min_periods=200).mean()
        g["ATHClose"]=g.Close.cummax()
        enriched.append(g)
    prices=pd.concat(enriched,ignore_index=True).sort_values(["Date","Ticker"])
    prices.to_csv(PRICE,index=False)

    # Persist weekly signal history using the exact agreed conditions.
    q=prices[prices.Ticker=="QQQ"].set_index("Date").Close.dropna().sort_index()
    w=q.resample("W-FRI").last().dropna()
    now=pd.Timestamp.now().normalize()
    if len(w) and w.index[-1].normalize()>=now and now.weekday()!=4: w=w.iloc[:-1]
    m20=w.rolling(20,min_periods=20).mean(); m30=w.rolling(30,min_periods=30).mean()
    records=[]
    for i in range(2,len(w)):
        ix=range(i-2,i+1)
        if not all(pd.notna(m20.iloc[j]) and pd.notna(m30.iloc[j]) for j in ix): continue
        ret=w.iloc[i]/w.iloc[i-2]-1
        if all(w.iloc[j]<m20.iloc[j] and w.iloc[j]<m30.iloc[j] for j in ix) and ret < -0.05:
            records.append({"Date":w.index[i],"Signal":"回调触发","Close":w.iloc[i],"Reason":f"连续三周低于两条均线；累计{ret:.2%}"})
        if m20.iloc[i-1]<=m30.iloc[i-1] and m20.iloc[i]>m30.iloc[i] and w.iloc[i]>m20.iloc[i] and w.iloc[i]>m30.iloc[i]:
            records.append({"Date":w.index[i],"Signal":"重新买入","Close":w.iloc[i],"Reason":"20周线上穿30周线且收盘高于两条均线"})
    pd.DataFrame(records,columns=["Date","Signal","Close","Reason"]).to_csv(SIG,index=False)

    # Yahoo's forwardPE may be available; historical 10Y percentile is left blank rather than fabricated.
    date=pd.Timestamp.now().normalize()
    vr=[]
    for t in ["QQQ","VOO"]:
        pe=np.nan
        try: pe=yf.Ticker(t).info.get("forwardPE",np.nan)
        except Exception as e: print("Forward PE unavailable",t,e)
        vr.append({"Date":date,"Ticker":t,"ForwardPE":pe,"PE10YPercentile":np.nan})
    v=pd.DataFrame(vr)
    if VAL.exists():
        try: v=pd.concat([pd.read_csv(VAL,parse_dates=["Date"]),v],ignore_index=True)
        except Exception: pass
    v=v.drop_duplicates(["Date","Ticker"],keep="last").sort_values(["Date","Ticker"])
    v.to_csv(VAL,index=False)
    (DATA/"latest_snapshot.json").write_text(json.dumps({
        "updated_at_utc":datetime.now(timezone.utc).isoformat(),
        "tickers":TICKERS,"price_rows":len(prices),
        "note":"10-year valuation percentile omitted until a reliable historical valuation feed is configured."
    },ensure_ascii=False,indent=2),encoding="utf-8")
    print("Updated",len(prices),"price rows")

if __name__=="__main__": main()
