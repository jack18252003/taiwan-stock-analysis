import streamlit as st
import yfinance as yf
import pandas as pd
import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from datetime import datetime

st.set_page_config(page_title="0050 五年技術分析系統", page_icon="📈", layout="wide")

def gate():
    secret = st.secrets.get("APP_PASSWORD", "")
    if not secret:
        st.error("網站尚未設定密碼，請在部署平台 Secrets 設定 APP_PASSWORD。")
        return False
    if st.session_state.get("ok"):
        return True
    st.markdown("<h1 style='text-align:center'>🔒 0050 技術分析系統</h1><p style='text-align:center'>請輸入存取密碼</p>", unsafe_allow_html=True)
    with st.form("login"):
        pwd = st.text_input("存取密碼", type="password")
        go = st.form_submit_button("進入分析系統", use_container_width=True)
    if go:
        if pwd == secret:
            st.session_state.ok = True
            st.rerun()
        else:
            st.error("密碼錯誤")
    return False

if not gate():
    st.stop()

@st.cache_data(ttl=300, show_spinner=False)
def get_data():
    d = yf.download("0050.TW", period="5y", interval="1d", auto_adjust=True,
                    actions=True, progress=False, threads=False, multi_level_index=False)
    if d is None or d.empty:
        raise RuntimeError("無法取得行情，請稍後重試。")
    if isinstance(d.columns, pd.MultiIndex):
        d.columns = d.columns.get_level_values(0)
    d.columns = [str(x).title() for x in d.columns]
    d.index = pd.to_datetime(d.index).tz_localize(None)
    d = d.dropna(subset=["Open","High","Low","Close","Volume"]).copy()

    # Split-adjust old volume so share counts are more comparable across split events.
    if "Stock Splits" in d:
        for dt, ratio in d["Stock Splits"].fillna(0).items():
            if ratio and ratio > 0:
                d.loc[d.index < dt, "Volume"] *= float(ratio)

    for n in (5,20,60,240):
        d[f"MA{n}"] = d.Close.rolling(n, min_periods=n).mean()
    for pct, key in [(1.05,"P5"),(1.08,"P8"),(1.10,"P10"),(.95,"M5"),(.90,"M10")]:
        d[key] = d.MA20 * pct

    d["MonthAvgVol"] = d.Volume.shift(1).groupby(d.index.to_period("M")).transform("mean")
    lo, hi = d.Low.rolling(9,min_periods=9).min(), d.High.rolling(9,min_periods=9).max()
    rsv = ((d.Close-lo)/(hi-lo).replace(0,np.nan)*100).fillna(50)
    kval, dval, kp, dp = [], [], 50., 50.
    for v in rsv:
        kp = 2/3*kp + 1/3*float(v)
        dp = 2/3*dp + 1/3*kp
        kval.append(kp); dval.append(dp)
    d["K"], d["D"] = kval, dval
    return d

st.markdown("""
<style>
.stApp{background:#071426;color:#e7eef8}
div[data-testid="stMetric"]{background:#10233b;border:1px solid #294461;padding:12px;border-radius:12px}
</style>
""", unsafe_allow_html=True)

left,right = st.columns([3,1])
with left:
    st.title("📊 0050 五年技術分析系統")
    st.caption("還原股價・多重指標・即時警示")
with right:
    if st.button("重新整理行情",use_container_width=True):
        st.cache_data.clear(); st.rerun()
    if st.button("登出",use_container_width=True):
        st.session_state.ok=False; st.rerun()

try:
    with st.spinner("取得五年行情並計算指標…"):
        df = get_data()
except Exception as e:
    st.error(f"行情讀取失敗：{e}")
    st.stop()

last = df.iloc[-1]
prev = df.Close.iloc[-2] if len(df)>1 else last.Close
chg = last.Close-prev
pct = chg/prev*100 if prev else 0
st.caption(f"頁面更新：{datetime.now():%Y-%m-%d %H:%M}｜最後行情日期：{df.index[-1]:%Y-%m-%d}")

period = st.radio("顯示區間",["20日","60日","120日","240日","1年","3年","5年"],index=6,horizontal=True)
days = {"20日":20,"60日":60,"120日":120,"240日":240,"1年":252,"3年":756,"5年":len(df)}[period]
v = df.tail(min(days,len(df)))

baseline = pd.notna(last.MonthAvgVol) and last.MonthAvgVol>0
c_price = pd.notna(last.MA20) and last.Low <= last.MA20*.95
c_vol = baseline and last.Volume > last.MonthAvgVol*2
if c_price and c_vol:
    st.error(f"⚠️ 觸發警示：{df.index[-1]:%Y-%m-%d}｜最低價 {last.Low:.2f} ≤ MA20×95% ({last.MA20*.95:.2f})，成交量 {last.Volume:,.0f} > 月平均量兩倍。")
else:
    st.success("最新交易日未同時符合兩項警示條件。")

fig = make_subplots(rows=3,cols=1,shared_xaxes=True,vertical_spacing=.035,
                    row_heights=[.46,.34,.20],subplot_titles=["K線與均線","MA20 價格偏離與成交量","KD 指標（9,3,3）"])
fig.add_trace(go.Candlestick(x=v.index,open=v.Open,high=v.High,low=v.Low,close=v.Close,name="K線",
    increasing_line_color="#ef5350",decreasing_line_color="#26a69a"),row=1,col=1)
for ma,color in [("MA5","#f5c542"),("MA20","#20a4f3"),("MA60","#22c55e"),("MA240","#c45cf5")]:
    fig.add_trace(go.Scatter(x=v.index,y=v[ma],name=ma,line=dict(color=color,width=1.5)),row=1,col=1)
fig.add_trace(go.Scatter(x=v.index,y=v.Close,name="收盤價",line=dict(color="#e8eef7",width=1.6)),row=2,col=1)
for label,key,color in [("+5%","P5","#16a085"),("+8%","P8","#8e44ad"),("+10%","P10","#e74c3c"),("-5%","M5","#2980b9"),("-10%","M10","#e67e22")]:
    fig.add_trace(go.Scatter(x=v.index,y=v[key],name=label,line=dict(color=color,dash="dash",width=1.2)),row=2,col=1)
fig.add_trace(go.Bar(x=v.index,y=v.Volume,name="成交量",marker_color=np.where(v.Close>=v.Open,"#ef5350","#26a69a"),opacity=.35),row=2,col=1)
fig.add_trace(go.Scatter(x=v.index,y=v.K,name="K值",line=dict(color="#f59e0b",width=1.7)),row=3,col=1)
fig.add_trace(go.Scatter(x=v.index,y=v.D,name="D值",line=dict(color="#38bdf8",width=1.7)),row=3,col=1)
for y,c in [(80,"#a855f7"),(50,"#64748b"),(20,"#eab308")]:
    fig.add_hline(y=y,line_dash="dash",line_color=c,opacity=.7,row=3,col=1)
fig.update_layout(height=1050,template="plotly_dark",paper_bgcolor="#071426",plot_bgcolor="#09182b",
    font=dict(color="#e7eef8"),hovermode="x unified",xaxis_rangeslider_visible=False,
    legend=dict(orientation="h",y=1.02,x=0),margin=dict(l=25,r=25,t=75,b=30))
fig.update_xaxes(showgrid=True,gridcolor="#1c3048",matches="x")
fig.update_yaxes(showgrid=True,gridcolor="#1c3048")
fig.update_yaxes(title="價格",row=1,col=1)
fig.update_yaxes(title="價格 / 成交量",row=2,col=1)
fig.update_yaxes(title="KD",range=[0,100],row=3,col=1)
st.plotly_chart(fig,use_container_width=True,config={"scrollZoom":True,"displaylogo":False})

a,b,c = st.columns(3)
with a:
    st.subheader("MA20 價格偏離")
    if pd.notna(last.MA20):
        for label,m in [("-10%",.90),("-5%",.95),("MA20",1),("+5%",1.05),("+8%",1.08),("+10%",1.10)]:
            st.write(f"**{label}**　{last.MA20*m:.2f}")
with b:
    st.subheader("警示條件檢查")
    st.write(("✅" if c_price else "⬜")+" 最低價 ≤ MA20 × 95%")
    st.write(("✅" if c_vol else "⬜")+" 成交量 ＞ 月平均量 × 2")
    st.caption(f"月平均日成交量：{last.MonthAvgVol:,.0f}" if baseline else "月平均量基準不足")
with c:
    st.subheader("最新行情資訊")
    for label,val in [("最新收盤",last.Close),("開盤",last.Open),("最高",last.High),("最低",last.Low)]:
        st.write(f"{label}：**{val:.2f}**")
    st.write(f"成交量：{last.Volume:,.0f}")
    st.write(f"K / D：{last.K:.1f} / {last.D:.1f}")

st.download_button("下載五年指標 CSV",df.to_csv(index_label="Date").encode("utf-8-sig"),
                   "0050_五年技術指標.csv","text/csv")
st.caption("資料來源：Yahoo Finance（yfinance）；行情可能延遲或修訂。本頁僅供技術分析參考，不構成投資建議。")
