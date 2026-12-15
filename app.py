
import streamlit as st
import yfinance as yf
import pandas as pd
import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from datetime import datetime, timedelta
import requests
import sqlite3
import os
import time
import calendar
import re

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
# 2. 系統參數
# ==========================================

DB_FILE = "stock_valuation.db"

TWSE_BASE = "https://www.twse.com.tw/rwd/zh"
TPEX_BASE = "https://www.tpex.org.tw/www/zh-tw"

GOODINFO_URL = "https://goodinfo.tw/tw/index.asp"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 Chrome/120.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Referer": "https://www.twse.com.tw/"
}

# ==========================================
# 3. 密碼登入
# ==========================================

def login_check():

    if "logged_in" not in st.session_state:
        st.session_state.logged_in = False

    if st.session_state.logged_in:
        return True

    st.title("台股綜合分析平台")
    st.subheader("請輸入 APP 密碼")

    password = st.text_input("密碼", type="password")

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
# 4. 股票清單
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
# 5. 標題與股票切換
# ==========================================

st.title("📈 台股 ETF＋個股綜合分析平台")

st.caption("支援台灣 ETF、上市股票及上櫃股票")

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

stock_name = ETF_LIST.get(selected_ticker, "自訂股票")

st.markdown(
    f"## 目前分析標的：{selected_ticker} {stock_name}"
)

# ==========================================
# 6. 下載五年歷史行情
# ==========================================

@st.cache_data(ttl=1800)
def download_stock_data(code):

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

        except Exception:
            continue

    return pd.DataFrame(), None


with st.spinner(f"正在下載 {selected_ticker} 五年歷史行情..."):
    df, yahoo_symbol = download_stock_data(selected_ticker)

if df.empty:

    st.error(
        "目前無法取得這支股票的行情資料。"
        "請確認代碼是否正確，或稍後再試。"
    )

    st.stop()

df = df.copy()

df = df.dropna(
    subset=["Open", "High", "Low", "Close", "Volume"]
)

# ==========================================
# 7. 技術指標計算
# ==========================================

df["MA5"] = df["Close"].rolling(5).mean()
df["MA20"] = df["Close"].rolling(20).mean()
df["MA60"] = df["Close"].rolling(60).mean()
df["MA240"] = df["Close"].rolling(240).mean()

df["上5"] = df["MA20"] * 1.05
df["上8"] = df["MA20"] * 1.08
df["上10"] = df["MA20"] * 1.10

df["下5"] = df["MA20"] * 0.95
df["下10"] = df["MA20"] * 0.90

# ==========================================
# 8. 月平均成交量
# ==========================================

month_group = df.index.to_period("M")

df["月平均量"] = (
    df["Volume"]
    .shift(1)
    .groupby(month_group)
    .transform("mean")
)

df["成交量_萬張"] = df["Volume"] / 10_000_000

df["月平均量_萬張"] = (
    df["月平均量"] / 10_000_000
)

df["成交量倍數"] = (
    df["Volume"] / df["月平均量"].replace(0, np.nan)
)

# ==========================================
# 9. KD 指標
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
# 10. 最新行情與警示
# ==========================================

latest = df.iloc[-1]

latest_date = df.index[-1].strftime("%Y-%m-%d")

latest_close = float(latest["Close"])
latest_ma20 = float(latest["MA20"])

latest_volume = float(latest["成交量_萬張"])

latest_avg = (
    float(latest["月平均量_萬張"])
    if pd.notna(latest["月平均量_萬張"])
    else np.nan
)

latest_multiple = (
    float(latest["成交量倍數"])
    if pd.notna(latest["成交量倍數"])
    else np.nan
)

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
# 11. 顯示區間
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

view = df.tail(period_map[period_choice]).copy()

# ==========================================
# 12. 四張技術分析圖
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

# 第一張：K線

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

# 第二張：MA20乖離價格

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

# 第三張：成交量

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

# 第四張：KD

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
    margin=dict(l=75, r=90, t=145, b=65),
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
    font=dict(size=13, color="#F8FAFC")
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

fig.update_yaxes(title_text="價格", row=1, col=1)
fig.update_yaxes(title_text="價格", row=2, col=1)
fig.update_yaxes(title_text="萬張", row=3, col=1, secondary_y=False)
fig.update_yaxes(title_text="倍數", row=3, col=1, secondary_y=True)
fig.update_yaxes(title_text="KD", range=[0, 100], row=4, col=1)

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
# 13. 本益比資料庫
# ==========================================

def init_database():

    conn = sqlite3.connect(DB_FILE)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS pe_history (
            ticker TEXT,
            market TEXT,
            date TEXT,
            pe REAL,
            source TEXT,
            PRIMARY KEY (ticker, date)
        )
    """)

    conn.commit()
    conn.close()


init_database()


def save_pe_data(ticker, market, date, pe, source):

    conn = sqlite3.connect(DB_FILE)

    conn.execute("""
        INSERT OR REPLACE INTO pe_history
        (ticker, market, date, pe, source)
        VALUES (?, ?, ?, ?, ?)
    """, (
        ticker,
        market,
        date,
        float(pe),
        source
    ))

    conn.commit()
    conn.close()


def read_pe_data(ticker):

    conn = sqlite3.connect(DB_FILE)

    data = pd.read_sql_query(
        """
        SELECT date, pe, source
        FROM pe_history
        WHERE ticker = ?
        ORDER BY date
        """,
        conn,
        params=(ticker,)
    )

    conn.close()

    if not data.empty:
        data["date"] = pd.to_datetime(data["date"])

    return data


# ==========================================
# 14. 官方本益比資料擷取
# ==========================================

def roc_date(date):

    return (
        f"{date.year - 1911}/"
        f"{date.month:02d}/"
        f"{date.day:02d}"
    )


def parse_pe_from_payload(payload, ticker):

    """
    盡可能兼容 TWSE / TPEx 不同 JSON 格式。
    只接受代碼符合且 PE 大於 0 的資料。
    """

    if not isinstance(payload, dict):
        return None

    candidate_rows = []

    if isinstance(payload.get("data"), list):
        candidate_rows.extend(payload["data"])

    if isinstance(payload.get("aaData"), list):
        candidate_rows.extend(payload["aaData"])

    if isinstance(payload.get("tables"), list):

        for table in payload["tables"]:

            if isinstance(table, dict):

                if isinstance(table.get("data"), list):
                    candidate_rows.extend(table["data"])

    if not candidate_rows:
        return None

    fields = payload.get("fields", [])

    for row in candidate_rows:

        if isinstance(row, dict):

            code = str(
                row.get("Code")
                or row.get("證券代號")
                or row.get("股票代號")
                or ""
            ).strip()

            if code != ticker:
                continue

            pe_value = (
                row.get("PEratio")
                or row.get("PERatio")
                or row.get("本益比")
            )

            if pe_value is not None:

                try:
                    pe = float(str(pe_value).replace(",", ""))

                    if np.isfinite(pe) and pe > 0:
                        return pe

                except Exception:
                    pass

        elif isinstance(row, list):

            if not fields:
                continue

            code_index = None
            pe_index = None

            for i, field in enumerate(fields):

                field_name = str(field)

                if "代號" in field_name or field_name.lower() == "code":
                    code_index = i

                if (
                    "本益比" in field_name
                    or field_name.lower() == "peratio"
                ):
                    pe_index = i

            if (
                code_index is not None
                and pe_index is not None
                and len(row) > max(code_index, pe_index)
            ):

                if str(row[code_index]).strip() != ticker:
                    continue

                try:

                    pe = float(
                        str(row[pe_index]).replace(",", "")
                    )

                    if np.isfinite(pe) and pe > 0:
                        return pe

                except Exception:
                    pass

    return None


@st.cache_data(ttl=86400, show_spinner=False)
def fetch_official_pe(ticker, market, date_string):

    """
    date_string 格式：YYYY-MM-DD

    TWSE 使用官方歷史 BWIBBU 查詢介面。
    TPEx 使用官方 peQryDate 查詢介面。

    實際欄位格式若有變動，會回傳 None，
    不會自行猜測或補造本益比。
    """

    date = pd.to_datetime(date_string)

    session = requests.Session()
    session.headers.update(HEADERS)

    if market == "上市":

        url = f"{TWSE_BASE}/afterTrading/BWIBBU"

        params = {
            "date": date.strftime("%Y%m%d"),
            "stockNo": ticker,
            "response": "json"
        }

    else:

        url = f"{TPEX_BASE}/afterTrading/peQryDate"

        params = {
            "date": date.strftime("%Y/%m/%d"),
            "id": ticker,
            "response": "json"
        }

    try:

        response = session.get(
            url,
            params=params,
            timeout=20
        )

        response.raise_for_status()

        payload = response.json()

        pe = parse_pe_from_payload(payload, ticker)

        if pe is not None:

            return {
                "pe": pe,
                "source": "TWSE 官方資料" if market == "上市" else "TPEx 官方資料",
                "date": date_string
            }

    except Exception:
        pass

    return None


# ==========================================
# 15. 判斷上市或上櫃
# ==========================================

@st.cache_data(ttl=86400)
def detect_market(ticker):

    """
    先測試 TWSE 最新 PE，
    再測試 TPEx 最新 PE。
    """

    today = datetime.now().date()

    for days_back in range(0, 15):

        date = today - timedelta(days=days_back)

        result = fetch_official_pe(
            ticker,
            "上市",
            date.strftime("%Y-%m-%d")
        )

        if result:
            return "上市"

    for days_back in range(0, 15):

        date = today - timedelta(days=days_back)

        result = fetch_official_pe(
            ticker,
            "上櫃",
            date.strftime("%Y-%m-%d")
        )

        if result:
            return "上櫃"

    return None


# ==========================================
# 16. 歷史本益比取得
# ==========================================

def get_month_end_dates(years=5):

    today = datetime.now().date()

    start = today.replace(
        year=today.year - years
    )

    dates = []

    current = start.replace(day=1)

    while current <= today:

        last_day = calendar.monthrange(
            current.year,
            current.month
        )[1]

        target = min(last_day, today.day) if (
            current.year == today.year
            and current.month == today.month
        ) else last_day

        dates.append(
            datetime(
                current.year,
                current.month,
                target
            ).date()
        )

        if current.month == 12:
            current = current.replace(
                year=current.year + 1,
                month=1
            )
        else:
            current = current.replace(
                month=current.month + 1
            )

    return dates


def fetch_monthly_pe_history(ticker, market):

    """
    每月月底取一次官方 PE。
    若月底沒有資料，往前尋找最多 7 天。
    """

    dates = get_month_end_dates(5)

    results = []

    progress = st.progress(0)

    status = st.empty()

    for i, target_date in enumerate(dates):

        cached = read_pe_data(ticker)

        cached_match = cached[
            cached["date"].dt.date == target_date
        ] if not cached.empty else pd.DataFrame()

        if not cached_match.empty:

            row = cached_match.iloc[-1]

            results.append({
                "date": row["date"],
                "pe": float(row["pe"]),
                "source": row["source"]
            })

            progress.progress((i + 1) / len(dates))
            continue

        result = None

        for back in range(0, 8):

            query_date = target_date - timedelta(days=back)

            result = fetch_official_pe(
                ticker,
                market,
                query_date.strftime("%Y-%m-%d")
            )

            if result:
                break

        if result:

            save_pe_data(
                ticker,
                market,
                result["date"],
                result["pe"],
                result["source"]
            )

            results.append({
                "date": pd.to_datetime(result["date"]),
                "pe": result["pe"],
                "source": result["source"]
            })

        status.text(
            f"正在取得歷史本益比：{i + 1}/{len(dates)}"
        )

        progress.progress((i + 1) / len(dates))

        time.sleep(0.15)

    progress.empty()
    status.empty()

    if not results:
        return pd.DataFrame()

    result_df = pd.DataFrame(results)

    result_df = result_df.drop_duplicates(
        subset=["date"]
    )

    return result_df.sort_values("date")


# ==========================================
# 17. 最新本益比
# ==========================================

st.divider()

st.header("本益比與估值分析")

st.subheader("最新本益比")

if selected_ticker in ETF_LIST:

    st.info(
        "目前選擇的是 ETF。"
        "ETF 本益比需要可靠的基金持股及加權估值資料。"
        "目前沒有經驗證的加權本益比，因此暫無可靠本益比資料。"
    )

    st.caption(
        "不會使用 ETF 價格除以配息金額，"
        "也不會將 ETF 當成一般企業計算 EPS。"
    )

    st.markdown(
        f"[前往 Goodinfo 查詢 {selected_ticker}]"
        f"({GOODINFO_URL})"
    )

else:

    with st.spinner("正在判斷上市／上櫃市場及取得官方本益比..."):

        market = detect_market(selected_ticker)

    if market is None:

        st.warning(
            "目前無法確認此股票的上市／上櫃官方本益比資料。"
            "請確認代碼或稍後再試。"
        )

    else:

        st.caption(f"市場別：{market}")

        latest_pe_result = None

        for days_back in range(0, 15):

            query_date = (
                datetime.now().date()
                - timedelta(days=days_back)
            )

            latest_pe_result = fetch_official_pe(
                selected_ticker,
                market,
                query_date.strftime("%Y-%m-%d")
            )

            if latest_pe_result:
                break

        if latest_pe_result:

            st.metric(
                "最新官方本益比",
                f"{latest_pe_result['pe']:.2f} 倍"
            )

            st.caption(
                f"資料日期：{latest_pe_result['date']}｜"
                f"來源：{latest_pe_result['source']}"
            )

        else:

            st.warning(
                "目前無法取得最新官方本益比。"
            )

        st.markdown(
            f"[前往 Goodinfo 核對 {selected_ticker} 個股資料]"
            f"({GOODINFO_URL})"
        )

# ==========================================
# 18. 五年本益比河流圖
# ==========================================

st.divider()

st.subheader("五年本益比河流圖")

if selected_ticker in ETF_LIST:

    st.info(
        "ETF 暫不繪製本益比河流圖。"
        "必須先取得可靠的成分股加權本益比歷史資料。"
    )

else:

    if market is None:

        st.warning(
            "無法確認市場別，暫時不能建立歷史本益比資料。"
        )

    else:

        st.caption(
            "資料方式：每月月底官方 PE 觀測值，"
            "若當日無資料則往前尋找最近交易日。"
        )

        with st.expander("歷史資料取得設定", expanded=False):

            st.write(
                "第一次執行需要逐月取得五年官方資料。"
                "完成後會先使用資料庫已保存的資料。"
            )

            if st.button(
                "重新整理五年本益比資料",
                key="refresh_pe"
            ):

                conn = sqlite3.connect(DB_FILE)

                conn.execute(
                    "DELETE FROM pe_history WHERE ticker = ?",
                    (selected_ticker,)
                )

                conn.commit()
                conn.close()

                st.cache_data.clear()

                st.rerun()

        with st.spinner("正在讀取五年本益比歷史資料..."):

            history = read_pe_data(selected_ticker)

            if len(history) < 48:

                history = fetch_monthly_pe_history(
                    selected_ticker,
                    market
                )

            else:

                history = history.copy()

        if history.empty or len(history) < 12:

            st.warning(
                "目前取得的有效歷史 PE 不足，"
                "無法可靠建立五年河流圖。"
            )

        else:

            history = history.dropna(
                subset=["pe"]
            )

            history = history[
                history["pe"] > 0
            ].copy()

            # 使用 5 年有效 PE 的統計值
            # 極端值不自動刪除，避免隱藏原始資料。
            pe_mean = history["pe"].mean()
            pe_std = history["pe"].std()

            if (
                not np.isfinite(pe_mean)
                or not np.isfinite(pe_std)
                or pe_mean <= 0
            ):

                st.warning("本益比統計資料不足。")

            else:

                # 對應歷史股價
                price_monthly = (
                    df[["Close"]]
                    .copy()
                    .resample("ME")
                    .last()
                    .dropna()
                )

                history["date"] = pd.to_datetime(
                    history["date"]
                )

                price_monthly.index = pd.to_datetime(
                    price_monthly.index
                )

                history = history.sort_values("date")

                history = pd.merge_asof(
                    history.sort_values("date"),
                    price_monthly.reset_index().rename(
                        columns={
                            price_monthly.index.name or "Date": "date",
                            "Close": "close"
                        }
                    ).sort_values("date"),
                    on="date",
                    direction="nearest",
                    tolerance=pd.Timedelta(days=20)
                )

                history = history.dropna(
                    subset=["close"]
                )

                # 以官方 PE 及對應收盤價反推當時隱含 EPS
                history["implied_eps"] = (
                    history["close"] / history["pe"]
                )

                history["PE +2SD"] = pe_mean + 2 * pe_std
                history["PE +1SD"] = pe_mean + pe_std
                history["PE 平均"] = pe_mean
                history["PE -1SD"] = max(
                    0,
                    pe_mean - pe_std
                )
                history["PE -2SD"] = max(
                    0,
                    pe_mean - 2 * pe_std
                )

                # 以當期隱含 EPS 換算股價河流線
                history["價格 +2SD"] = (
                    history["implied_eps"] * history["PE +2SD"]
                )

                history["價格 +1SD"] = (
                    history["implied_eps"] * history["PE +1SD"]
                )

                history["價格 平均"] = (
                    history["implied_eps"] * history["PE 平均"]
                )

                history["價格 -1SD"] = (
                    history["implied_eps"] * history["PE -1SD"]
                )

                history["價格 -2SD"] = (
                    history["implied_eps"] * history["PE -2SD"]
                )

                # 圖表
                river_fig = go.Figure()

                river_fig.add_trace(
                    go.Scatter(
                        x=history["date"],
                        y=history["價格 +2SD"],
                        name="PE +2σ",
                        line=dict(color="#E67E22", width=1.2)
                    )
                )

                river_fig.add_trace(
                    go.Scatter(
                        x=history["date"],
                        y=history["價格 +1SD"],
                        name="PE +1σ",
                        line=dict(color="#F1C40F", width=1.2),
                        fill="tonexty",
                        fillcolor="rgba(241,196,15,0.08)"
                    )
                )

                river_fig.add_trace(
                    go.Scatter(
                        x=history["date"],
                        y=history["價格 平均"],
                        name="PE 平均",
                        line=dict(color="#3498DB", width=2)
                    )
                )

                river_fig.add_trace(
                    go.Scatter(
                        x=history["date"],
                        y=history["價格 -1SD"],
                        name="PE -1σ",
                        line=dict(color="#16A085", width=1.2),
                        fill="tonexty",
                        fillcolor="rgba(22,160,133,0.08)"
                    )
                )

                river_fig.add_trace(
                    go.Scatter(
                        x=history["date"],
                        y=history["價格 -2SD"],
                        name="PE -2σ",
                        line=dict(color="#2980B9", width=1.2)
                    )
                )

                river_fig.add_trace(
                    go.Scatter(
                        x=history["date"],
                        y=history["close"],
                        name="實際收盤價",
                        line=dict(
                            color="#FFFFFF",
                            width=2.5
                        )
                    )
                )

                river_fig.update_layout(
                    template="plotly_dark",
                    height=620,
                    paper_bgcolor="#0B1220",
                    plot_bgcolor="#111C2E",
                    font=dict(
                        color="#E5E7EB",
                        size=11
                    ),
                    hovermode="x unified",
                    margin=dict(
                        l=70,
                        r=40,
                        t=85,
                        b=60
                    ),
                    legend=dict(
                        orientation="h",
                        y=1.12,
                        x=0
                    ),
                    xaxis_title="日期",
                    yaxis_title="股價"
                )

                river_fig.update_xaxes(
                    gridcolor="#26364F"
                )

                river_fig.update_yaxes(
                    gridcolor="#26364F"
                )

                st.plotly_chart(
                    river_fig,
                    use_container_width=True,
                    config={
                        "scrollZoom": True,
                        "displaylogo": False,
                        "responsive": True
                    }
                )

                # 統計資訊

                st.subheader("五年本益比統計")

                a, b, c, d = st.columns(4)

                a.metric(
                    "五年平均 PE",
                    f"{pe_mean:.2f} 倍"
                )

                b.metric(
                    "PE 標準差",
                    f"{pe_std:.2f}"
                )

                c.metric(
                    "有效觀測筆數",
                    f"{len(history)} 筆"
                )

                d.metric(
                    "資料涵蓋期間",
                    f"{(history['date'].max() - history['date'].min()).days // 30} 個月"
                )

                st.caption(
                    "河流線以官方歷史 PE 與對應收盤價反推的隱含 EPS 換算。"
                    "這是估值區間的近似呈現，不等同於已取得每個歷史日期的"
                    "完整財報公告日及 TTM EPS 原始序列。"
                )

                st.caption(
                    "資料來源：TWSE／TPEx 官方歷史查詢資料。"
                    "Goodinfo 可供人工交叉核對。"
                )

                with st.expander("查看歷史本益比資料"):

                    show_history = history[
                        [
                            "date",
                            "pe",
                            "close",
                            "implied_eps",
                            "source"
                        ]
                    ].copy()

                    show_history.columns = [
                        "日期",
                        "官方 PE",
                        "對應收盤價",
                        "反推隱含 EPS",
                        "資料來源"
                    ]

                    st.dataframe(
                        show_history,
                        use_container_width=True,
                        hide_index=True
                    )

# ==========================================
# 19. 資料下載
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

# 歷史 PE 下載

if selected_ticker not in ETF_LIST:

    pe_download = read_pe_data(selected_ticker)

    if not pe_download.empty:

        pe_csv = pe_download.to_csv(
            index=False,
            encoding="utf-8-sig"
        ).encode("utf-8-sig")

        st.download_button(
            label="下載歷史本益比 CSV",
            data=pe_csv,
            file_name=f"{selected_ticker}_PE_history.csv",
            mime="text/csv",
            use_container_width=True
        )

# ==========================================
# 20. 頁尾
# ==========================================

st.caption(
    "本 APP 僅供個人研究與資訊參考，"
    "不構成投資建議。行情及估值資料可能有延遲或缺漏。"
)

if st.button("登出", use_container_width=True):

    st.session_state.logged_in = False
    st.rerun()
