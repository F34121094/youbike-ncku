# 成大周圍 YouBike 可借車數預測（youbike-ncku）

大學課程小組期末專案。

## 專案簡介

我們想回答一個問題：**「30 分鐘後，成大附近這個 YouBike 站還借得到車嗎？」**

做法分成四步，每位組員負責一步：

| 步驟 | 負責的程式 | 做什麼 |
|---|---|---|
| 1. 收集資料 | `collect/collect.py` | 每 15 分鐘向交通部 TDX 抓一次台南市 YouBike 即時車數，只留成大周圍 1.5 公里內的站（目前 61 站）；同時另外記錄 YouBike 官方資料，用來交叉核對，TDX 中斷時也拿來補資料 |
| 2. 整理資料 | `process/clean.py` | 清理資料、算出「現在車數、15/30 分鐘前車數、幾點、星期幾、天氣」等特徵 |
| 3. 訓練模型 | `model/train.py` | 用特徵預測 30 分鐘後的可借車數，比較幾個模型的誤差 |
| 4. 做網站 | `app/app.py` | 用 Streamlit 做網頁：立體地圖、每站即時車數與預測、借車路線規劃（含騎小路） |

每一步只透過「檔案」交接，所以只要大家遵守[**檔案格式約定**](data/README.md#檔案格式約定欄位名稱不可更動)，就可以同時各做各的。
上一步還沒做完時，可以先用 `tools/make_fake_data.py` 產生「上一步的輸出」的假資料來開發（執行時會問你負責哪一步）。

## 網站「有 bike」（版本 3.3）

**直接使用：https://1151-ncku-yo-bike.streamlit.app/**（電腦、手機都可以）

![網站首頁：立體地圖與所有站點](docs/images/v3/01-overview.png)

- **立體地圖**：成大周圍 61 站現在與 30 分鐘後的可借車數、可還空位。
- **平常一天的走勢**：看這一站平常幾點車多、幾點沒車。
- **天氣**：顯示氣溫和有沒有下雨。
- **資料保持最新**：開著時每分鐘更新；隔很久再打開會馬上更新，還沒更新好之前會標示「舊資料」和日期。
- **路線規劃**：走到哪站借車、騎多久、停在哪站、離目的地多遠。
- **騎小路**：盡量避開大路的騎車路線。
- **深淺色**：可以切換淺色和深色。
- **導航**：選好路線後，可以跳到 Google 地圖一段一段導航。
- **手機也能用**：版面會自動換成適合手機的樣子。也可以[加到 iPhone 主畫面](docs/user-guide.md#加到-iphone-主畫面)，像 App 一樣打開。

![騎小路路線](docs/images/v3/06-route-quiet.png)

<img src="docs/images/v3/phone_lobby.PNG" width="280" alt="手機首頁"> <img src="docs/images/v3/phone_little_road.PNG" width="280" alt="手機上的騎小路路線">

### 3.3 更新說明（2026-12-29）

**問題**：隔一段時間再打開網站，可能還顯示前一天晚上的車數。

| 原因 | 怎麼改 |
|---|---|
| 網頁在背景放很久會被凍結，再打開時停在舊畫面，而且只寫幾點、沒有日期 | 打開時馬上更新，並標示舊資料的日期 |
| 連線斷了或網站休眠，更新的要求送不出去 | 25 秒內沒有更新就重新載入；正在規劃路線時改成顯示「重新整理」按鈕，路線才不會不見 |
| YouBike 官方 API 有時抓不到，只能顯示上次成功的資料 | 改抓交通部 TDX 當備援，至少間隔 3 分鐘以節省點數 |

> TDX 備援要先在 Streamlit Cloud 設定金鑰才會生效，**正式網站目前還沒設定**，做法見 [`app/README.md`](app/README.md#限制)。沒設定時，官方抓不到仍會顯示上次成功的資料，並標示時間。

之前的更新見[版本紀錄](docs/user-guide.md#版本紀錄)。

👉 操作方式見 **[使用說明書](docs/user-guide.md)**，外觀怎麼一路改過來見 **[改版歷程](docs/design-history.md)**

**預測效果**：用 2026-12-16 ～ 12-23 的資料測試，平均誤差 **1.44 台**，比直接猜「和現在一樣」（1.63 台）少約 11.5%。詳見 [`model/README.md`](model/README.md)。

## 資料夾說明

```
youbike-ncku/
├── README.md                  ← 你正在看的這份說明
├── requirements.txt           ← 需要安裝的 Python 套件清單
├── .gitignore                 ← 告訴 git 哪些檔案不要上傳（例如金鑰 .env）
├── .env.example               ← 金鑰檔範本（複製成 .env 再填入真的金鑰）
├── data/
│   ├── roads.json             ← 成大周圍道路（fetch_map_data.py 產生）
│   ├── stations.csv           ← 站點資訊（collect.py 第一次執行時產生）
│   ├── raw/youbike_raw.csv    ← 原始可借車數，每 15 分鐘累積一批（collect.py 產生，後續步驟都用這份）
│   ├── raw/youbike_official_raw.csv ← YouBike 官方資料，同一時間另外記一份，用來核對 TDX（collect.py 產生）
│   ├── raw/weather.csv        ← 每小時氣溫與雨量（fetch_weather.py 產生）
│   └── processed/features.csv ← 整理好的特徵表（clean.py 產生）
├── collect/collect.py         ← 步驟 1：抓資料
├── collect/fetch_weather.py   ← 步驟 2 之前：抓天氣（Open-Meteo，免金鑰、不花 TDX 點數）
├── process/clean.py           ← 步驟 2：整理資料
├── process/usual.py           ← 算出各站平常一天的車數（網站的走勢圖用）
├── collect/fetch_map_data.py  ← 抓 OpenStreetMap 道路與地點（網站的路線規劃用，抓一次就好）
├── model/bike_model.py        ← 最終模型的程式（train.py 和 app 共用）
├── model/train.py             ← 步驟 3：訓練模型
├── app/app.py                 ← 步驟 4：網站（routing.py 路線規劃、live.py 即時資料與預測、map_component/ 地圖畫面）
├── docs/user-guide.md         ← 網站使用說明書（圖片在 docs/images/，最新的在 v3/，舊版在 v1/、v2/）
├── docs/design-history.md     ← 網站的改版歷程（每一版的畫面）
├── report/make_charts.py      ← 產生報告用的圖表（存在 report/charts/）
├── tools/check_data.py        ← 檢查收集到的資料、估算 TDX 點數
├── tools/make_fake_data.py    ← 產生假資料（開發用）
├── models/                    ← 訓練好的模型 model.joblib（train.py 產生）
├── results/                   ← 評估結果 metrics.csv、predictions.csv（train.py 產生）
├── logs/                      ← 執行紀錄 collect.log（collect.py 產生，會上傳，用來估算點數）
└── .github/workflows/collect.yml ← GitHub Actions 每 15 分鐘自動抓資料
```

每個資料夾裡都有一份 `README.md`，寫著該資料夾的輸入、輸出和檢查方式。

## 本機執行方式

以下指令都在「專案根目錄」（有 `README.md` 的那層）執行。

### 1. 下載專案

```bash
git clone https://github.com/F34121094/youbike-ncku.git
cd youbike-ncku
```

### 2. 建立虛擬環境（每個專案有自己的一套套件，不會互相干擾）

Windows：

```bash
python -m venv .venv
.venv\Scripts\activate
```

Mac / Linux：

```bash
python3 -m venv .venv
source .venv/bin/activate
```

成功的話，命令列前面會出現 `(.venv)`。之後每次重新打開終端機，都要再執行一次 `activate` 那行。

### 3. 安裝套件

```bash
pip install -r requirements.txt
```

### 4. 設定金鑰

1. 到 [TDX 運輸資料流通服務](https://tdx.transportdata.tw/) 註冊會員，在「會員中心 → 資料服務 → API 金鑰」取得 Client Id 與 Client Secret。
2. 把 `.env.example` 複製一份，改名為 `.env`：
   - Windows：`copy .env.example .env`
   - Mac / Linux：`cp .env.example .env`
3. 用記事本打開 `.env`，把 `your-client-id-here`、`your-client-secret-here` 換成你的金鑰。

> ⚠️ `.env` 裡是你的私人金鑰，**不能上傳到 GitHub**。`.gitignore` 已經設定好會忽略它，請不要硬加進去。

### 5. 抓一次資料

```bash
python collect/collect.py
python tools/check_data.py       # 檢查資料筆數、缺漏時段、累計用掉多少 TDX 點數
```

成功時畫面會印出 API 的第一筆回傳（用來檢查欄位），並在 `data/raw/youbike_raw.csv` 加上一批資料（第一次執行還會產生 `data/stations.csv`、印出篩到的站名清單）。
有錯誤時請看 `logs/collect.log`。

> ⚠️ **TDX 點數只有 3 點**（點數 = 呼叫次數 ÷ 1500 + 傳輸量 MB ÷ 150）。每 15 分鐘抓一次約 0.07 點／天，**大約只夠抓 40 天**。
> 請不要隨意手動多跑、也不要同時開兩種排程。詳細說明見 `collect/README.md`。

這支程式「跑一次就抓一次」。要每 15 分鐘自動抓，有兩種方式（**只能選一種**）：
- **本機排程**（Windows 工作排程器／Mac、Linux cron）：需要一台常開、不睡眠的電腦，時間最準。一步一步的設定方式見 [`collect/README.md`](collect/README.md#本機排程讓電腦每-15-分鐘自動執行一次)。
- **GitHub Actions**：不用開電腦，但排程常延遲。設定方式見 [`collect/README.md`](collect/README.md#github-actions-排程備案)。

### 6. 其他步驟

```bash
python tools/make_fake_data.py   # 上一步還沒做完時，產生你需要的假資料（會問你負責哪一步）
python collect/fetch_weather.py  # 抓天氣 → data/raw/weather.csv（youbike_raw.csv 有新資料時要重跑）
python process/clean.py          # 整理資料 → data/processed/features.csv
python model/train.py            # 訓練模型 → models/、results/
streamlit run app/app.py         # 開啟網站（瀏覽器會自動打開）
```

> ⚠️ 假資料（時間在 2025 年）請不要 commit 上傳。還原方式見 [`tools/README.md`](tools/README.md#make_fake_datapy--依負責的步驟產生假資料)。
