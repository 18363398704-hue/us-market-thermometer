import streamlit as st
import yfinance as yf
import pandas as pd
import numpy as np
import requests
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

st.set_page_config(page_title="美股市场温度计", page_icon="🌡️", layout="wide")

st.markdown("""
<style>
.main {background:#f4f7fb;}
.block-container {padding-top:1.2rem; padding-bottom:2rem; max-width:1400px;}
[data-testid="stMetric"] {background:white; border:1px solid #e4eaf2; padding:16px; border-radius:14px;}
.panel {background:white; border:1px solid #e4eaf2; padding:18px; border-radius:14px; margin-bottom:12px;}
.small {color:#6b7280;font-size:0.85rem;}
.signal {font-size:1.15rem;font-weight:700;}
</style>
""", unsafe_allow_html=True)

st.title("🌡️ 美股市场温度计")
st.caption("每日收盘版 · QQQ / SPY / VIX / VXN · 数据源：Yahoo Finance、CNN Fear & Greed（如可访问）")

@st.cache_data(ttl=86400, show_spinner=False)
def get_history(ticker, period="10y", interval="1d"):
    df = yf.download(ticker, period=period, interval=interval, auto_adjust=True, progress=False)
    if df is None or df.empty:
        return pd.DataFrame()
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    return df.dropna()

@st.cache_data(ttl=86400, show_spinner=False)
def get_cnn_fng():
    # CNN endpoint is unofficial and may change or block automated requests.
    today = datetime.now(ZoneInfo("America/New_York")).date()
    headers = {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}
    for offset in range(0, 5):
        day = today - timedelta(days=offset)
        url = f"https://production.dataviz.cnn.io/index/fearandgreed/graphdata/{day.isoformat()}"
        try:
            r = requests.get(url, headers=headers, timeout=12)
            r.raise_for_status()
            data = r.json()
            fg = data.get("fear_and_greed", {})
            score = fg.get("score")
            rating = fg.get("rating", "")
            if score is not None:
                return float(score), str(rating), day.isoformat()
        except Exception:
            pass
    return None, "暂不可用", None

def pct(x):
    return "—" if pd.isna(x) else f"{x:+.2f}%"

def last_close(df):
    return float(df["Close"].dropna().iloc[-1]) if not df.empty else np.nan

def market_regime(vix, vxn, cnn):
    if cnn is not None and cnn >= 75 and vix < 12 and vxn < 18:
        return "极度贪婪", "0.5倍"
    if vix < 20 and vxn < 25 and (cnn is None or cnn >= 45):
        return "正常市场", "1倍"
    if 20 <= vix < 25 or 25 <= vxn < 30 or (cnn is not None and 25 <= cnn < 45):
        return "轻度恐慌", "1.5倍"
    if 25 <= vix < 30 or 30 <= vxn < 40 or (cnn is not None and 15 <= cnn < 25):
        return "明显恐慌", "2倍"
    if 30 <= vix < 40 or 40 <= vxn < 50 or (cnn is not None and 5 <= cnn < 15):
        return "高度恐慌", "3倍"
    if vix >= 40 or vxn >= 50 or (cnn is not None and cnn < 5):
        return "极端恐慌", "4倍"
    return "混合信号", "观察"

with st.sidebar:
    st.header("看板设置")
    period = st.selectbox("历史数据范围", ["5y", "10y", "max"], index=1)
    st.info("数据在页面打开时获取；缓存最长24小时。美股休市日不会产生新收盘价。")
    if st.button("清除缓存并刷新数据", use_container_width=True):
        st.cache_data.clear()
        st.rerun()
    st.markdown("---")
    st.markdown("**QQQ 策略参数**")
    st.write("三周累计回调：≥5%")
    st.write("重新入场：20周线上穿30周线，且收盘价站上两条均线")

with st.spinner("正在获取市场数据…"):
    qqq = get_history("QQQ", period)
    spy = get_history("SPY", period)
    vix_df = get_history("^VIX", "1y")
    vxn_df = get_history("^VXN", "1y")

if any(x.empty for x in [qqq, spy, vix_df, vxn_df]):
    st.error("部分行情数据暂时无法获取。请稍后刷新，或检查 Yahoo Finance 数据服务是否可用。")
    st.stop()

q = last_close(qqq); s = last_close(spy)
vix = last_close(vix_df); vxn = last_close(vxn_df)
cnn, cnn_rating, cnn_date = get_cnn_fng()

# Use last available daily close; 200-session average and peak-to-trough drawdown.
qma200 = float(qqq["Close"].rolling(200).mean().iloc[-1])
sma200 = float(spy["Close"].rolling(200).mean().iloc[-1])
q_ma_dev = (q / qma200 - 1) * 100
s_ma_dev = (s / sma200 - 1) * 100
q_peak = float(qqq["Close"].max())
s_peak = float(spy["Close"].max())
q_dd = (q / q_peak - 1) * 100
s_dd = (s / s_peak - 1) * 100

# Weekly bars from daily adjusted closes. Only completed Friday-ending weeks are used.
def completed_weekly(close):
    w = close.resample("W-FRI").last().dropna()
    now_ny = datetime.now(ZoneInfo("America/New_York")).date()
    current_friday = now_ny + timedelta(days=(4-now_ny.weekday()) % 7)
    if len(w) and w.index[-1].date() > current_friday:
        w = w.iloc[:-1]
    # If the current week has not closed, discard its partial bar.
    if len(w) and w.index[-1].date() > now_ny:
        w = w.iloc[:-1]
    return w

weekly = completed_weekly(qqq["Close"])
w20 = weekly.rolling(20).mean()
w30 = weekly.rolling(30).mean()
three_week = (weekly.iloc[-1] / weekly.iloc[-2] - 1) * 100 if len(weekly) >= 3 else np.nan
cross_up = len(weekly) >= 31 and w20.iloc[-2] <= w30.iloc[-2] and w20.iloc[-1] > w30.iloc[-1]
above_both = len(weekly) >= 30 and weekly.iloc[-1] > w20.iloc[-1] and weekly.iloc[-1] > w30.iloc[-1]
reentry = bool(cross_up and above_both)
pullback = bool(pd.notna(three_week) and three_week <= -5)

st.caption(f"行情最后日期：{qqq.index[-1].date()} · 页面生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

c1, c2, c3, c4 = st.columns(4)
c1.metric("CNN 恐惧贪婪指数", "—" if cnn is None else f"{cnn:.0f}", cnn_rating if cnn is not None else "数据源暂不可用")
c2.metric("VIX / VXN", f"{vix:.1f} / {vxn:.1f}")
c3.metric("QQQ 收盘价", f"${q:,.2f}", pct((q / float(qqq['Close'].iloc[-2]) - 1) * 100))
c4.metric("SPY 收盘价", f"${s:,.2f}", pct((s / float(spy['Close'].iloc[-2]) - 1) * 100))

regime, multiplier = market_regime(vix, vxn, cnn)
st.markdown(f'<div class="panel"><span class="small">综合市场状态（按看板分档规则）</span><br><span class="signal">{regime}</span>　观察系数建议：<b>{multiplier}</b><br><span class="small">该系数仅用于风险观察，不代表自动仓位指令；CNN 指数缺失时由 VIX/VXN 主导。</span></div>', unsafe_allow_html=True)

st.subheader("市场位置与回撤")
a, b = st.columns(2)
with a:
    st.markdown("**纳指100 ETF（QQQ）**")
    x1, x2 = st.columns(2)
    x1.metric("200日均线", f"${qma200:,.2f}", pct(q_ma_dev))
    x2.metric("所选历史区间高点回撤", pct(q_dd))
    st.line_chart(pd.DataFrame({"QQQ": qqq["Close"], "200日均线": qqq["Close"].rolling(200).mean()}).tail(260))
with b:
    st.markdown("**标普500 ETF（SPY）**")
    x1, x2 = st.columns(2)
    x1.metric("200日均线", f"${sma200:,.2f}", pct(s_ma_dev))
    x2.metric("所选历史区间高点回撤", pct(s_dd))
    st.line_chart(pd.DataFrame({"SPY": spy["Close"], "200日均线": spy["Close"].rolling(200).mean()}).tail(260))

st.subheader("QQQ 专属波段策略监测")
p1, p2, p3 = st.columns(3)
p1.metric("最近三周累计涨跌", pct(three_week))
p2.metric("20周线上穿30周线", "是" if cross_up else "否")
p3.metric("收盘站上两条均线", "是" if above_both else "否")

if pullback:
    st.warning("触发三周回调观察条件：三周累计跌幅达到或超过5%。这只是进入观察阶段，不等于立即买入。")
else:
    st.info("当前未触发三周累计回调≥5%的条件。")
if reentry:
    st.success("触发重新入场条件：20周线上穿30周线，且收盘价站上两条均线。")
else:
    st.info("当前未同时满足重新入场条件。")

weekly_view = pd.DataFrame({"QQQ周收盘": weekly, "20周均线": w20, "30周均线": w30}).dropna().tail(104)
st.line_chart(weekly_view)

st.subheader("六档情绪分级速查")
levels = pd.DataFrame([
    ["极度贪婪", "<12", "<18", "≥75", "0.5倍"],
    ["正常市场", "12–20", "18–25", "45–74", "1倍"],
    ["轻度恐慌", "20–25", "25–30", "25–44", "1.5倍"],
    ["明显恐慌", "25–30", "30–40", "15–24", "2倍"],
    ["高度恐慌", "30–40", "40–50", "5–14", "3倍"],
    ["极端恐慌", "≥40", "≥50", "<5", "4倍"],
], columns=["市场状态", "VIX", "VXN", "CNN指数", "原图观察系数"])
st.dataframe(levels, hide_index=True, use_container_width=True)

st.subheader("数据说明与限制")
st.markdown("""
- **行情数据**：Yahoo Finance 通过 `yfinance` 获取；可能有延迟、缺失或服务变更。
- **CNN 恐惧贪婪指数**：使用 CNN 非官方公开数据接口尝试读取；接口可能调整或拒绝访问，失败时显示“暂不可用”，不会用其他指数冒充。
- **回撤口径**：QQQ/SPY 当前收盘价相对所选历史区间内最高收盘价的回撤，不是盘中最高价回撤。
- **估值 PE**：本版暂不展示 PE 分位，因为免费公开数据源难以稳定、可复核地提供 QQQ/SPY 十年远期 PE 历史分位。后续接入有授权且口径一致的数据源后再添加。
- **风险提示**：策略信号是规则监测，不保证最大回撤低于25%，也不构成投资建议。实际交易还需考虑仓位、汇率、税费、滑点及数据延迟。
""")
st.caption("V1.0 · 日线数据每日缓存24小时；周线信号仅使用已完成周线。")
