# ustradertext v26 — US Trading Dashboard

> 美股 PWA 選股器 + K 線圖 + 自動 K 線型態識別

## 模組架構 (v26)

```
ustradertext_modular_v26/
├── us-trading-dashboard.html     主 HTML 入口（純 markup，CSS/JS 外部化）
├── styles.css                     全部樣式（1289 行，v25 抽出）
├── sw.js                          Service Worker (v26 cache)
├── manifest.webmanifest           PWA manifest
├── assets/                        PWA icon 等
│   └── ustradertext_app_icon.jpg
└── src/
    ├── legacy.js                  v25 全部 inline JS（4436 行，作為 bridge 保留）
    ├── pattern-bridge.js          ES module 入口，把 pattern-recognition 掛到 window
    ├── utils.js                   通用工具（clamp / formatPrice / escapeHtml / ...）
    ├── dom.js                     DOM refs + 全域 state + 常數
    ├── storage.js                 localStorage / sessionStorage 包裝
    ├── indicators.js              技術指標（SMA / EMA / VWAP / ATR / RSI / MACD / RVOL / ...）
    ├── chart/
    │   ├── svg.js                 SVG mini K 線圖（含 markers 支援）
    │   ├── canvas.js              Canvas mini K 線圖
    │   └── index.js               re-export
    └── pattern-recognition/       🆕 K 線型態識別
        ├── single.js              單根（Hammer / Doji / Marubozu / ...）
        ├── double.js              雙根（Engulfing / Tweezer / Piercing / Dark Cloud）
        ├── triple.js              三根（Morning Star / Evening Star / 3WS / 3BC）
        ├── multi-bar.js           多根（H&S / Double Top/Bottom / Triangle / Cup & Handle）
        ├── markers.js             統一 scanPatterns() 入口
        └── index.js               re-export
```

## 開發

無需 build step。直接用任何 static server 起：

```bash
python3 -m http.server 8080
# → http://localhost:8080/us-trading-dashboard.html
```

美股 Dashboard 的代理 API（Massive / TTShare）要用本機 REST proxy：

```bash
python3 rest_proxy_server.py --port 8767
# → http://localhost:8767/us-trading-dashboard.html
```

本機啟動預設只監聽 `127.0.0.1`。新聞使用 TTShare `news` / `major_news`，美股日線使用 `us_daily`；授權碼在 **API Credentials** 分開輸入，僅暫存於目前分頁的 `sessionStorage`。Proxy 按 TTShare 文件轉發至 `http://ts.mintree.site:9091/api`。此 HTTP 連線不加密，避免在公共 Wi-Fi 或共用設備輸入授權碼；如供應商提供 HTTPS 接入，應優先改用 HTTPS。

AI Trading Office 用同一個 REST proxy 開啟，TTShare 新聞與日線功能需要此 proxy：

```bash
# → http://localhost:8767/ai-office.html
```

工作室監視清單共 15 隻：原有 INTC、XOM、ARM、NVDA、BB，新增 AAPL、MSFT、AMZN、GOOGL、META、TSLA、AMD、AVGO、PLTR、JPM。

「選股推薦」會掃描可用標的，分別列出最多 3 隻偏多及偏空觀察股；排序採 2 / 4 週歷史升跌率、MA20/50 趨勢與 20 日突破調整，並逐隻附上新聞影響摘要。這是規則式觀察排序，不是勝率或交易指令。

### 公開網頁版（Render）

`render.yaml` 已加入獨立的 `ai-trading-office-public` Web Service，只提供 AI 工作室頁面及受限的 TTShare 轉發路由。將此分支推送到 GitHub 後，在 Render 建立 Blueprint 並連接此 repo，部署該 service；Render 會提供公開網址。部署前確認所選方案及費用。每位訪客需自行輸入 Alpaca / TTShare 授權碼，僅存於自己分頁的 `sessionStorage`；不要將個人授權碼放進程式碼或 Render 環境變數。TTShare 上游目前仍使用 HTTP，授權碼到供應商之間未加密。

在 **DATA SETTINGS** 輸入 TTShare 新聞及日線授權碼；左一會把 `news` / `major_news` 結果放入團隊分析，`us_daily` 提供歷史日線。每次分析會報告新聞可能的正面／負面影響，並可懸停查看標題、來源及摘要；影響分類只按標題／摘要關鍵字初判，不代表因果。AI 聊天報告會以顏色突出升跌百分比、方向及新聞影響關鍵字。沒有有效即時報價時，工作室會用最近已完成的收市價計算日線區間、ATR14、止損及 TP 參考水平，並標示日期；這些是收市參考，不是盤中訊號。升跌率以約一年歷史收市價計算 10 / 20 個交易日的滾動升跌頻率，箭咀旁標示百分比；樣本互相重疊，只是歷史統計，不代表未來機率。Alpaca 仍負責即時 IEX 報價及 indicative 期權鏈；沒有有效 Alpaca 報價時不會顯示期權鏈。所有 credentials 只存於目前分頁的 `sessionStorage`，關閉分頁即清除。TTShare 接口目前使用未加密 HTTP，請勿在公共網絡輸入授權碼。期權並非 OPRA 全市場可成交報價；觸發價、止損與目標價僅為技術計算參考，並非交易指令。

## 主要功能

- **做多做空掃描**：自選清單 → 多空 + 觀察三個 tab
- **技術指標**：MA10/20/50/200、VWAP、ATR、RVOL、Relative Strength、Sector Proxy
- **K 線型態識別（v26 新功能）**：自動識別 17 種型態，喺 candidate card 嘅 K 線圖上面標示（▲/▼ 點 + 頸線/趨勢線）同顯示 chip row
- **新聞 / 板塊 / 宏觀**：TTShare 新聞 API + 關鍵字情緒分析
- **匯出**：選股 PNG 圖、JSON 數據、CSV

## API Keys

第一次用要喺設定入面填：
- **Polygon.io**（主力 K 線 / 報價）
- **TTShare 新聞授權碼**（`news` / `major_news`）
- **TTShare 美股日線授權碼**（`us_daily`）
- **minishare 美股即時行情授權碼**（如要使用即時報價）

## 版本

- v25：6081 行單檔 HTML（基線）
- v26：模組化 + K 線型態識別

## License

Personal use only.
