from pathlib import Path
from datetime import datetime
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"

st.set_page_config(page_title="美股市场温度计", page_icon="🌡️", layout="wide")
st.markdown("""
<style>
.block-container{padding-top:1.4rem;max-width:1500px}
div[data-testid="stMetric"]{background:#F3F7FD;border:1px solid #DFE8F4;padding:14px;border-radius:14px}
.card{background:#F3F7FD;border:1px solid #DFE8F4;border-radius:14px;padding:14px;margin-bottom:8px}
</style>
""", unsafe_allow_html=True)

def read(name):
    p = DATA / name
    if not p.exists(): return pd.DataFrame()
    try: return pd.read_csv(p, parse_dates=["Date"])
    except Exception: return pd.DataFrame()

def latest(df, ticker):
    if df.empty or "Ticker" not in df: return None
    x = df[df.Ticker == ticker].sort_values("Date")
    return None if x.empty else x.iloc[-1]

def fnum(x, n=2):
    try: return "暂无数据" if pd.isna(x) else f"{float(x):,.{n}f}"
    except Exception: return "暂无数据"

def fpct(x):
    return "暂无数据" if pd.isna(x) else f"{float(x):.2%}"

prices = read("daily_prices.csv")
vals = read("valuation_history.csv")
st.title("🌡️ 美股市场温度计")
st.caption("每日收盘数据 · QQQ / VOO · 周线策略信号 · 历史风险监控")
if prices.empty:
    st.warning("暂无历史行情。请先在 GitHub Actions 中手动运行 Daily US market data update。")

st.subheader("市场情绪")
vix, vxn, pc = (latest(prices, x) for x in ["^VIX", "^VXN", "^CPC"])
vixv = float(vix.Close) if vix is not None else np.nan
vxnv = float(vxn.Close) if vxn is not None else np.nan
pcv = float(pc.Close) if pc is not None else np.nan
def vol_level(v, cuts):
    return None if pd.isna(v) else sum(v >= c for c in cuts)
levels = [vol_level(vixv,[12,20,25,30,40]), vol_level(vxnv,[18,25,30,40,50])]
level = max([x for x in levels if x is not None], default=None)
names = ["极度贪婪","正常市场","轻度恐慌","明显恐慌","高度恐慌","极端恐慌"]
mult = ["0.5x","1x","1.5x","2x","3x","4x"]
if level is not None:
    st.markdown(f"**波动率状态：{names[level]}**　｜　参考档位：{mult[level]}")
st.caption("六档状态按 VIX/VXN 阈值取较紧张的一档；倍数仅作原看板参考，不是经过回测验证的仓位建议。Put/Call 只展示读数，不设置未经验证的阈值。")
a,b,c = st.columns(3)
a.metric("VIX", fnum(vixv))
b.metric("VXN", fnum(vxnv))
c.metric("Equity Put/Call", fnum(pcv))

st.divider()
st.subheader("核心指数看板")
left,right = st.columns(2, gap="large")
for col,ticker,title in [(left,"QQQ","QQQ｜纳斯达克100"),(right,"VOO","VOO｜标普500")]:
    with col:
        st.markdown(f'<div class="card"><b>{title}</b><br/>收盘价、200日均线、历史高点回撤与估值</div>',unsafe_allow_html=True)
        r = latest(prices,ticker)
        if r is None:
            st.info(f"{ticker} 暂无数据")
            continue
        close=float(r.Close)
        prev=float(r.PrevClose) if pd.notna(r.get("PrevClose",np.nan)) else np.nan
        ma=float(r.MA200) if pd.notna(r.get("MA200",np.nan)) else np.nan
        ath=float(r.ATHClose) if pd.notna(r.get("ATHClose",np.nan)) else np.nan
        x,y=st.columns(2)
        x.metric("最新收盘价",fnum(close),fpct(close/prev-1) if pd.notna(prev) and prev else None)
        y.metric("200日均线",fnum(ma),fpct(close/ma-1) if pd.notna(ma) and ma else None)
        x,y=st.columns(2)
        x.metric("距历史最高收盘",fpct(close/ath-1) if pd.notna(ath) and ath else "暂无数据")
        vr=vals[vals.Ticker==ticker].sort_values("Date").tail(1) if not vals.empty and "Ticker" in vals else pd.DataFrame()
        pe=float(vr.iloc[0].ForwardPE) if not vr.empty and pd.notna(vr.iloc[0].ForwardPE) else np.nan
        pct=float(vr.iloc[0].PE10YPercentile) if not vr.empty and pd.notna(vr.iloc[0].PE10YPercentile) else np.nan
        y.metric("Forward PE",fnum(pe))
        x,y=st.columns(2)
        x.metric("10年估值分位",fpct(pct))
        hist=prices[prices.Ticker==ticker].sort_values("Date").tail(520)
        if not hist.empty:
            fig=go.Figure()
            fig.add_trace(go.Scatter(x=hist.Date,y=hist.Close,name="收盘价"))
            fig.add_trace(go.Scatter(x=hist.Date,y=hist.MA200,name="200日均线"))
            fig.update_layout(height=280,margin=dict(l=5,r=5,t=20,b=5),legend=dict(orientation="h"))
            st.plotly_chart(fig,use_container_width=True)

st.divider()
st.subheader("QQQ 周线策略")
st.markdown("""
- **回调触发：**连续三根已完成周K，每周收盘均低于当周20周线和30周线；并且 `week3_close / week1_close - 1 < -5%`。
- **重新买入：**20周线上穿30周线，且当周收盘同时高于两条均线。
- 只使用已完成周K，不使用未收完的本周数据。
""")
def calc_signals(q):
    if q.empty: return pd.DataFrame()
    s=q.set_index("Date").Close.dropna().sort_index()
    w=s.resample("W-FRI").last().dropna()
    # Drop the current incomplete weekly period.
    now=pd.Timestamp.now().normalize()
    if len(w) and w.index[-1].normalize() >= now and now.weekday()!=4: w=w.iloc[:-1]
    m20=w.rolling(20,min_periods=20).mean()
    m30=w.rolling(30,min_periods=30).mean()
    out=[]
    for i in range(2,len(w)):
        inds=range(i-2,i+1)
        valid=all(pd.notna(m20.iloc[j]) and pd.notna(m30.iloc[j]) for j in inds)
        if not valid: continue
        below=all(w.iloc[j]<m20.iloc[j] and w.iloc[j]<m30.iloc[j] for j in inds)
        ret=w.iloc[i]/w.iloc[i-2]-1
        if below and ret < -0.05:
            out.append({"Date":w.index[i],"Signal":"回调触发","Close":w.iloc[i],"Reason":f"三周均低于20/30周线；首周至第三周收益{ret:.2%}"})
        if m20.iloc[i-1] <= m30.iloc[i-1] and m20.iloc[i] > m30.iloc[i] and w.iloc[i]>m20.iloc[i] and w.iloc[i]>m30.iloc[i]:
            out.append({"Date":w.index[i],"Signal":"重新买入","Close":w.iloc[i],"Reason":"20周线上穿30周线且收盘站上两条均线"})
    return pd.DataFrame(out)

q=prices[prices.Ticker=="QQQ"].copy() if not prices.empty else pd.DataFrame()
sig=calc_signals(q)
if sig.empty: st.info("暂无触发信号，或历史周线不足以计算均线。")
else: st.dataframe(sig.sort_values("Date",ascending=False),use_container_width=True,hide_index=True)

st.subheader("策略回撤监控")
if not q.empty:
    s=q.set_index("Date").Close.dropna().sort_index()
    w=s.resample("W-FRI").last().dropna()
    if len(w) and w.index[-1].normalize() >= pd.Timestamp.now().normalize() and pd.Timestamp.now().weekday()!=4: w=w.iloc[:-1]
    sigmap={(pd.Timestamp(r.Date),r.Signal) for r in sig.itertuples()} if not sig.empty else set()
    active=False; equity=1.0; prev=None; curve=[]
    for d,close in w.items():
        if (d,"重新买入") in sigmap: active=True
        if (d,"回调触发") in sigmap: active=False
        if prev is not None and active: equity*=float(close)/float(prev)
        curve.append({"Date":d,"Equity":equity})
        prev=close
    cv=pd.DataFrame(curve)
    if not cv.empty:
        cv["Peak"]=cv.Equity.cummax()
        cv["Drawdown"]=cv.Equity/cv.Peak-1
        mdd=cv.Drawdown.min()
        a,b=st.columns(2)
        a.metric("策略监控最大回撤",fpct(mdd))
        b.metric("25%回撤目标","监控中",help="不承诺最大回撤一定低于25%。该曲线为信号状态监控，不等同完整实盘回测。")
        fig=go.Figure(go.Scatter(x=cv.Date,y=cv.Drawdown*100,name="回撤",fill="tozeroy"))
        fig.add_hline(y=-25,line_dash="dash",annotation_text="-25%监控线")
        fig.update_layout(height=250,margin=dict(l=5,r=5,t=20,b=5),yaxis_title="回撤(%)")
        st.plotly_chart(fig,use_container_width=True)
        cv["Year"]=pd.to_datetime(cv.Date).dt.year
        yearly=[]
        for year,g in cv.groupby("Year"):
            yearly.append({"年份":int(year),"年度最大回撤":g.Drawdown.min()})
        annual=pd.DataFrame(yearly)
        annual["年度最大回撤"]=annual["年度最大回撤"].map(lambda z:f"{z:.2%}")
        st.dataframe(annual.sort_values("年份",ascending=False),use_container_width=True,hide_index=True)
    else: st.info("周线监控数据不足。")
else: st.info("等待 QQQ 历史行情。")

st.subheader("数据口径")
st.caption("行情来自 Yahoo Finance/yfinance，可能延迟、缺失或变更。历史高点按本地保存的可用日线计算。Forward PE 仅在数据源提供时显示；十年估值分位需要可靠的历史估值序列，当前未伪造，缺失时显示暂无数据。策略回撤曲线是周收盘与信号状态监控，不含真实成交、滑点和费用。")
