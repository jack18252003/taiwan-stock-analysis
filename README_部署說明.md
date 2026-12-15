# 0050 私人網頁版（單一密碼）

## 本機測試
1. 安裝 Python 3.11+。
2. 在此資料夾執行 `pip install -r requirements.txt`。
3. 建立 `.streamlit/secrets.toml`，內容如下（請自行設定密碼）：
   `APP_PASSWORD = "請換成自己的密碼"`
4. 執行 `streamlit run app.py`。

## 部署
可部署至 Streamlit Community Cloud 等支援 Streamlit 的託管平台。將 `app.py` 與 `requirements.txt` 放入 Git repository，建立 App 後，在平台 Secrets 設定 `APP_PASSWORD = "你的密碼"`。部署平台會提供固定網址，加入書籤即可使用。

本專案目前是可部署原型，尚未替你建立雲端帳號或發布網站，因此還沒有可直接使用的線上網址。部署平台的免費方案、休眠及私有儲存庫支援可能變動，請以平台當下規則為準。

## 資料與限制
- 每次執行取得 0050.TW 五年日線資料；僅使用 Streamlit 記憶體快取 5 分鐘，不寫入永久歷史資料庫。
- `auto_adjust=True` 用於調整 OHLC；程式依拆股資料對歷史成交量作拆股倍數換算，仍需用實際公司行動資料驗證。
- 月平均量採當月截至前一交易日的日均量，不包含當日。
- 建議收盤後使用；盤中最新日K可能尚未完成。
- Yahoo Finance 資料可能延遲、缺漏或修訂。
- 技術分析僅供參考，不構成投資建議。
