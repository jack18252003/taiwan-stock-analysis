
import streamlit as st
import yfinance as yf
import pandas as pd
import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from datetime import datetime

# ==========================================
# 1. APP 基本設定
# ==========================================

st.set_page_config(
    page_title="台股 ETF 與個股分析平台",
    page_icon="📈",
    layout="wide"
)

st.markdown("""
<style>
.stApp {
    background-color: #0B1220;
    color: #E5E7EB;
}
h1, h2, h3 {
    color: #F8FAFC;
}
div.stButton > button {
    width: 100%;
    border-radius: 8px;
    min-height: 42px;
}
</style>
""", unsafe_allow_html=True)


# ==========================================
# 2. 密碼登入
# ==========================================

def login_check():

    if "logged_in" not in st.session_state:
        st.session_state.logged_in = False

    if st.session_state.logged_in:
        return True

    st.title("台股綜合分析平台")
    st.subheader("請輸入 APP 密碼")

    password = st.text_input(
        "密碼",
        type="password"
    )

    if st.button("登入", use_container_width=True):

        try:
            correct_password = st.secrets["APP_PASSWORD"]

            if password == correct_password:
                st.session_state.logged_in = True
                st.rerun()
            else:
                st.error("密碼錯誤")

        except Exception:
            st.error("尚未設定 APP_PASSWORD，請檢查 Streamlit Secrets。")

    return False


if not login_check():
    st.stop()


# ==========================================
# 3. 股票清單
# ==========================================

ETF_LIST = {
    "0056": "元大高股息",
    "00878": "國泰永續高股息",
    "0050": "元大台灣50",
    "00919": "群益台灣精選高息"
}

if "selected_ticker" not in st.session_state:
    st.session_state.selected_ticker = "0050"


def select_stock(code):
    st.session_state.selected_ticker = code


# ==========================================
# 4. 標題與股票切換
# ==========================================

st.title("📈 台股 ETF＋個股綜合分析平台")

st.caption(
    "支援台灣 ETF、上市股票及上櫃股票"
)

st.subheader("常用 ETF 快速切換")

cols = st.columns(4)

for i, (code, name) in enumerate(ETF_LIST.items()):

    with cols[i]:

        if st.button(
            f"{code}\n{name}",
            key=f"etf_{code}",
            use_container_width=True
        ):
            select_stock(code)
            st.rerun()


st.divider()

st.subheader("自行輸入股票代碼")

with st.form("custom_stock_form"):

    custom_code = st.text_input(
        "輸入台灣股票代碼",
        placeholder="例如：2330、2317、2454"
    )

    submitted = st.form_submit_button(
        "查詢股票",
        use_container_width=True
    )

    if submitted:

        code = custom_code.strip()

        if code.isdigit() and 4 <= len(code) <= 6:

            st.session_state.selected_ticker = code
            st.rerun()

        else:
            st.error("請輸入有效的 4 至 6 位數股票代碼。")


selected_ticker = st.session_state.selected_ticker

stock_name = ETF_LIST.get(
    selected_ticker,
    "自訂股票"
)

st.markdown(
    f"## 目前分析標的：{selected_ticker} {stock_name}"
)


# ==========================================
# 5. 下載五年歷史行情
# ==========================================

@st.cache_data(ttl=1800)
def download_stock_data(code):

    errors = []

    for suffix in [".TW", ".TWO"]:

        symbol = code + suffix

        try:

            data = yf.download(
                symbol,
                period="5y",
                interval="1d",
                auto_adjust=True,
                progress=False,
                threads=False
            )

            if data is not None and not data.empty:

                if isinstance(data.columns, pd.MultiIndex):
                    data.columns = data.columns.get_level_values(0)

                data.columns = [
                    str(c).title() for c in data.columns
                ]

                required = [
                    "Open", "High", "Low",
                    "Close", "Volume"
                ]

                if all(c in data.columns for c in required):
                    return data, symbol

        except Exception as e:
            errors.append(str(e))

    return pd.DataFrame(), None


with st.spinner(f"正在下載 {selected_ticker} 五年歷史行情..."):

    df, yahoo_symbol = download_stock_data(selected_ticker)


if df.empty:

    st.error(
        "目前無法取得這支股票的行情資料。"
        "請確認代碼是否正確，或稍後再試。"
    )

    st.stop()


# ==========================================
# 6. 技術指標計算
# ==========================================

df = df.copy()

df = df.dropna(
    subset=["Open", "High", "Low", "Close", "Volume"]
)

df["MA5"] = df["Close"].rolling(5).mean()
df["MA20"] = df["Close"].rolling(20).mean()
df["MA60"] = df["Close"].rolling(60).mean()
df["MA240"] = df["Close"].rolling(240).mean()

# MA20 價格參考線

df["上5"] = df["MA20"] * 1.05
df["上8"] = df["MA20"] * 1.08
df["上10"] = df["MA20"] * 1.10

df["下5"] = df["MA20"] * 0.95
df["下10"] = df["MA20"] * 0.90


# ==========================================
# 7. 月平均成交量
# ==========================================

month_group = df.index.to_period("M")

df["月平均量"] = (
    df["Volume"]
    .shift(1)
    .groupby(month_group)
    .transform("mean")
)

# 萬張：原始成交股數 / 10,000,000

df["成交量_萬張"] = df["Volume"] / 10_000_000

df["月平均量_萬張"] = (
    df["月平均量"] / 10_000_000
)

df["成交量倍數"] = (
    df["Volume"] / df["月平均量"].replace(0, np.nan)
)


# ==========================================
# 8. KD 指標
# ==========================================

low9 = df["Low"].rolling(9).min()
high9 = df["High"].rolling(9).max()

denominator = (high9 - low9).replace(0, np.nan)

df["RSV"] = (
    (df["Close"] - low9) / denominator * 100
)

df["K"] = df["RSV"].ewm(
    alpha=1/3,
    adjust=False
).mean()

df["D"] = df["K"].ewm(
    alpha=1/3,
    adjust=False
).mean()


# ==========================================
# 9. 最新行情與警示
# ==========================================

latest = df.iloc[-1]

latest_date = df.index[-1].strftime("%Y-%m-%d")

latest_close = float(latest["Close"])
latest_ma20 = float(latest["MA20"])

latest_volume = float(latest["成交量_萬張"])

latest_avg = float(
    latest["月平均量_萬張"]
) if pd.notna(latest["月平均量_萬張"]) else np.nan

latest_multiple = float(
    latest["成交量倍數"]
) if pd.notna(latest["成交量倍數"]) else np.nan

latest_change = (
    latest_close / float(df["Close"].iloc[-2]) - 1
) * 100 if len(df) >= 2 else np.nan


st.subheader("最新行情")

m1, m2, m3, m4, m5 = st.columns(5)

m1.metric(
    "最新收盤價",
    f"{latest_close:.2f}",
    f"{latest_change:+.2f}%" if pd.notna(latest_change) else None
)

m2.metric(
    "MA20",
    f"{latest_ma20:.2f}" if pd.notna(latest_ma20) else "資料不足"
)

m3.metric(
    "今日成交量",
    f"{latest_volume:.1f} 萬張"
)

m4.metric(
    "月平均日成交量",
    f"{latest_avg:.1f} 萬張" if pd.notna(latest_avg) else "資料不足"
)

m5.metric(
    "成交量倍數",
    f"{latest_multiple:.2f} 倍" if pd.notna(latest_multiple) else "資料不足"
)


# 警示條件：
# Low <= MA20 * 0.95
# Volume > 月平均成交量 * 2

alert_condition = (
    pd.notna(latest["MA20"])
    and pd.notna(latest["月平均量"])
    and latest["Low"] <= latest["MA20"] * 0.95
    and latest["Volume"] > latest["月平均量"] * 2
)

if alert_condition:

    st.error(
        f"⚠️ {selected_ticker} 警示！"
        f"日期：{latest_date}｜"
        f"MA20：{latest_ma20:.2f}｜"
        f"警示價格：{latest_ma20 * 0.95:.2f}｜"
        f"最低價：{latest['Low']:.2f}｜"
        f"成交量：{latest_volume:.1f} 萬張｜"
        f"月平均量：{latest_avg:.1f} 萬張｜"
        f"成交量：{latest_multiple:.2f} 倍"
    )

else:

    st.success("目前未觸發成交量與 MA20 警示條件。")


st.caption(
    f"行情來源代碼：{yahoo_symbol}｜"
    f"最新資料日期：{latest_date}"
)


# ==========================================
# 10. 顯示區間
# ==========================================

st.subheader("歷史資料顯示區間")

period_choice = st.radio(
    "選擇圖表區間",
    ["20日", "60日", "120日", "240日", "1年", "3年", "5年"],
    index=3,
    horizontal=True
)

period_map = {
    "20日": 20,
    "60日": 60,
    "120日": 120,
    "240日": 240,
    "1年": 252,
    "3年": 756,
    "5年": len(df)
}

view_days = period_map[period_choice]

view = df.tail(view_days).copy()


# ==========================================
# 11. 四張技術分析圖
# ==========================================

st.subheader("技術分析圖表")

fig = make_subplots(
    rows=4,
    cols=1,
    shared_xaxes=True,
    vertical_spacing=0.055,
    row_heights=[0.40, 0.25, 0.20, 0.15],
    subplot_titles=[
        "① K 線圖與移動平均線",
        "② MA20 乖離率換算價格",
        "③ 每日成交量與月平均量",
        "④ KD 指標"
    ],
    specs=[
        [{}],
        [{}],
        [{"secondary_y": True}],
        [{}]
    ]
)


# ----- 第一張：K線 -----

fig.add_trace(
    go.Candlestick(
        x=view.index,
        open=view["Open"],
        high=view["High"],
        low=view["Low"],
        close=view["Close"],
        name="K線",
        increasing_line_color="#EF5350",
        decreasing_line_color="#26A69A"
    ),
    row=1,
    col=1
)

for ma, color in [
    ("MA5", "#F1C40F"),
    ("MA20", "#3498DB"),
    ("MA60", "#E67E22"),
    ("MA240", "#9B59B6")
]:

    fig.add_trace(
        go.Scatter(
            x=view.index,
            y=view[ma],
            name=ma,
            line=dict(color=color, width=1.4)
        ),
        row=1,
        col=1
    )


# ----- 第二張：MA20乖離價格 -----

for column, color in [
    ("Close", "#FFFFFF"),
    ("MA20", "#3498DB"),
    ("上5", "#E67E22"),
    ("上8", "#8E44AD"),
    ("上10", "#E74C3C"),
    ("下5", "#16A085"),
    ("下10", "#2980B9")
]:

    fig.add_trace(
        go.Scatter(
            x=view.index,
            y=view[column],
            name=column,
            line=dict(color=color, width=1.3)
        ),
        row=2,
        col=1
    )


# ----- 第三張：成交量 -----

fig.add_trace(
    go.Bar(
        x=view.index,
        y=view["成交量_萬張"],
        name="每日成交量",
        marker_color="#3498DB",
        hovertemplate="%{y:.1f} 萬張<extra></extra>"
    ),
    row=3,
    col=1,
    secondary_y=False
)

fig.add_trace(
    go.Scatter(
        x=view.index,
        y=view["月平均量_萬張"],
        name="月平均日成交量",
        line=dict(color="#F1C40F", width=2),
        hovertemplate="%{y:.1f} 萬張<extra></extra>"
    ),
    row=3,
    col=1,
    secondary_y=False
)

fig.add_trace(
    go.Scatter(
        x=view.index,
        y=view["成交量倍數"],
        name="成交量倍數",
        line=dict(color="#E74C3C", width=1.5, dash="dot")
    ),
    row=3,
    col=1,
    secondary_y=True
)


# ----- 第四張：KD -----

fig.add_trace(
    go.Scatter(
        x=view.index,
        y=view["K"],
        name="K",
        line=dict(color="#F1C40F", width=1.5)
    ),
    row=4,
    col=1
)

fig.add_trace(
    go.Scatter(
        x=view.index,
        y=view["D"],
        name="D",
        line=dict(color="#3498DB", width=1.5)
    ),
    row=4,
    col=1
)

for level in [80, 50, 20]:

    fig.add_hline(
        y=level,
        line_dash="dot",
        line_color="#64748B",
        row=4,
        col=1
    )


# ==========================================
# 12. 圖表版面
# ==========================================

fig.update_layout(
    template="plotly_dark",
    height=1250,
    autosize=True,
    paper_bgcolor="#0B1220",
    plot_bgcolor="#111C2E",
    font=dict(
        color="#E5E7EB",
        size=11,
        family="Arial, sans-serif"
    ),
    hovermode="x unified",
    margin=dict(
        l=75,
        r=90,
        t=145,
        b=65
    ),
    legend=dict(
        orientation="h",
        x=0,
        y=1.08,
        xanchor="left",
        yanchor="bottom",
        font=dict(size=10),
        bgcolor="rgba(17,28,46,0.85)",
        borderwidth=0
    ),
    xaxis_rangeslider_visible=False,
    dragmode="zoom",
    uirevision=f"stock-{selected_ticker}"
)

fig.update_annotations(
    font=dict(
        size=13,
        color="#F8FAFC"
    )
)

fig.update_yaxes(
    showspikes=True,
    gridcolor="#26364F",
    automargin=True,
    tickfont=dict(size=10)
)

fig.update_xaxes(
    showspikes=True,
    gridcolor="#26364F",
    automargin=True,
    tickfont=dict(size=10)
)

fig.update_yaxes(
    title_text="價格",
    row=1,
    col=1
)

fig.update_yaxes(
    title_text="價格",
    row=2,
    col=1
)

fig.update_yaxes(
    title_text="萬張",
    row=3,
    col=1,
    secondary_y=False
)

fig.update_yaxes(
    title_text="倍數",
    row=3,
    col=1,
    secondary_y=True
)

fig.update_yaxes(
    title_text="KD",
    range=[0, 100],
    row=4,
    col=1
)

st.plotly_chart(
    fig,
    use_container_width=True,
    config={
        "scrollZoom": True,
        "displaylogo": False,
        "responsive": True
    }
)


# ==========================================
# 13. 本益比資料
# ==========================================

st.divider()

st.header("本益比與估值分析")

st.subheader("最新本益比")

if selected_ticker in ETF_LIST:

    st.info(
        "目前選擇的是 ETF。"
        "ETF 本益比需要可靠的基金持股及加權估值資料。"
        "目前尚未取得經驗證的資料，因此暫無可靠本益比資料。"
    )

else:

    @st.cache_data(ttl=21600)
    def get_stock_valuation(code):

        result = {
            "trailingPE": None,
            "forwardPE": None,
            "name": None
        }

        for suffix in [".TW", ".TWO"]:

            try:

                info = yf.Ticker(code + suffix).info

                if info:

                    result["trailingPE"] = info.get("trailingPE")
                    result["forwardPE"] = info.get("forwardPE")
                    result["name"] = info.get("longName")

                    if (
                        result["trailingPE"] is not None
                        or result["forwardPE"] is not None
                    ):
                        break

            except Exception:
                continue

        return result


    with st.spinner("正在取得個股本益比資料..."):

        valuation = get_stock_valuation(selected_ticker)

    pe = valuation["trailingPE"]
    forward_pe = valuation["forwardPE"]

    p1, p2 = st.columns(2)

    with p1:

        if pe is not None and pe > 0:
            st.metric(
                "最新本益比（Trailing PE）",
                f"{pe:.2f} 倍"
            )
        else:
            st.info("目前沒有可靠的最新本益比資料。")

    with p2:

        if forward_pe is not None and forward_pe > 0:
            st.metric(
                "預估本益比（Forward PE）",
                f"{forward_pe:.2f} 倍"
            )
        else:
            st.info("目前沒有可靠的預估本益比資料。")

    st.caption(
        "資料來源：Yahoo Finance。"
        "此處為供應商提供的最新估值快照，"
        "不是經過歷史財報公布日期校正的五年本益比序列。"
    )


# ==========================================
# 14. 五年本益比河流圖
# ==========================================

st.subheader("五年本益比河流圖")

st.info(
    "河流圖目前暫不繪製。"
    "正式計算需要五年歷史每日股價、"
    "各季 EPS、財報實際公布日期及當時已公開的近四季 EPS。"
    "目前尚未接入經驗證的歷史財報資料來源，"
    "因此不以今日 EPS 倒推歷史本益比，避免產生錯誤估值。"
)

st.caption(
    "預定區間：歷史平均本益比、平均值 ±1 倍標準差、"
    "平均值 ±2 倍標準差；並換算成對應股價。"
)


# ==========================================
# 15. 資料下載
# ==========================================

st.divider()

st.subheader("下載目前股票資料")

csv_data = df.to_csv(
    encoding="utf-8-sig"
).encode("utf-8-sig")

st.download_button(
    label="下載歷史行情 CSV",
    data=csv_data,
    file_name=f"{selected_ticker}_history.csv",
    mime="text/csv",
    use_container_width=True
)


# ==========================================
# 16. 頁尾
# ==========================================

st.caption(
    "本 APP 僅供個人研究與資訊參考，"
    "不構成投資建議。行情及估值資料可能有延遲或缺漏。"
)

if st.button("登出", use_container_width=True):

    st.session_state.logged_in = False
    st.rerun()
