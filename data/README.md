# data/ — 資料

這個資料夾放專案的資料檔，**會上傳到 GitHub** 讓組員共用。

| 檔案 | 由誰產生 | 內容 / 欄位 |
|---|---|---|
| `stations.csv` | `collect/collect.py`（只在不存在時產生，省 TDX 點數） | 成大周圍 1.5 公里內的站點：station_id, station_name, lat, lon, capacity |
| `raw/youbike_raw.csv` | `collect/collect.py`（每次 append） | 每 15 分鐘的原始可借車數：fetch_time, station_id, available_bikes, available_spaces（優先用 TDX，TDX 沒資料時用 YouBike 官方資料補上） |
| `raw/youbike_official_raw.csv` | `collect/collect.py`（每次 append，2026-11-25 起） | YouBike 官方資料，和上面同一個 fetch_time，核對用：fetch_time, station_id, available_bikes, available_spaces, source_update_time |
| `raw/station_status.csv` | `collect/collect.py`（狀態**改變時**才 append，2026-11-27 起） | 站點營運狀態變更紀錄：fetch_time, station_id, in_service（1 營運中／0 停用）, source（`tdx`／`youbike_official`；`inferred_from_raw` 是依 11/27 以前的 0/0 資料回推的） |
| `raw/weather.csv` | `collect/fetch_weather.py`（每次整份重寫） | 成大附近每小時天氣：time, temperature（攝氏）, precipitation（前一小時雨量 mm）。來源 [Open-Meteo](https://open-meteo.com/)，是氣象模型的格點資料，不是測站觀測值 |
| `processed/features.csv` | `process/clean.py` | 模型用的特徵表：station_id, time, bikes_now, bikes_15min_ago, bikes_30min_ago, hour, weekday, is_weekend, temperature, is_rain, capacity, bikes_after_30min |

- 所有檔案都已經是真資料（2026-11-23 開始收集）。raw 有新資料時，依序重跑 `python collect/fetch_weather.py`、`python process/clean.py` 就會更新 `processed/features.csv`。
- 用 `python tools/check_data.py` 可以看資料筆數、每天筆數與缺漏時段。
- `tools/make_fake_data.py` 會依負責的步驟寫入 `processed/features.csv`（train、app），只有 raw 是空的時候才會寫 `stations.csv` 和 `raw/youbike_raw.csv`（clean）。假資料的時間都在 2025 年，**不要 commit**。（已有資料時它會拒絕覆蓋；`collect.py` 看到 FAKE 站點也會拒絕執行。）
- 請不要手動修改 `raw/youbike_raw.csv` 和 `raw/youbike_official_raw.csv`，它們是原始資料。後續步驟（clean.py 之後）只讀 `youbike_raw.csv`。
- **已知缺漏**：2026-11-25 07:45 起 TDX 回傳空資料，07:45–12:00 之間只有 08:30 那一批，其他時段 `youbike_raw.csv` 沒有資料，清理時請當成缺值。詳見 [`collect/README.md`](../collect/README.md#疑難排解紀錄tdx-回傳空資料2026-11-25)。
- **停用的站**：停用的站照樣會寫進 `youbike_raw.csv`（可借、可還都是 0），要不要排除請看 `raw/station_status.csv`。每站取「該 fetch_time 之前最後一筆」狀態即可（`pd.merge_asof`，範例在 `process/clean.py` 步驟 2）。2026-11-27 確認停用的有：
  - 臺南車站(前站二) `TNN501309034`、臺南車站(前站三) `TNN501305041`：從開始收集（11/23）就一直是 0/0。
  - 家庭教育中心 `TNN501305005`：11/27 09:15 起停用。
  - 以上 3 站，TDX `ServiceStatus` 都是 0（停止營運），YouBike 官方 `status` 都是 2，`forbidden_spaces` 等於全部車位。
- **核對兩個來源**：用 `fetch_time + station_id` 合併兩份檔案。只拿 `collect.log` 裡 `source=tdx` 的批次比較才有意義（`source=youbike_official` 的批次兩份資料本來就一樣）。

## 檔案格式約定（欄位名稱不可更動！）

> 欄位名稱、大小寫、順序都要和下表一模一樣，否則下一位組員的程式會讀不到。
> 想改欄位，請先在群組討論，並同時更新這份 README 和相關資料夾的 README。
> `predictions.csv`、`metrics.csv` 的欄位見 [`results/README.md`](../results/README.md#檔案格式約定欄位名稱不可更動)。

### `data/stations.csv`（由 `collect/collect.py` 產生）

| 欄位 | 型態 | 說明 | 範例 |
|---|---|---|---|
| station_id | 文字 | 站點代碼（TDX 的 StationUID） | TNN501201001 |
| station_name | 文字 | 站名 | 成功大學光復校區 |
| lat | 小數 | 緯度 | 22.997 |
| lon | 小數 | 經度 | 120.219 |
| capacity | 整數 | 總車位數 | 30 |

### `data/raw/youbike_raw.csv`（由 `collect/collect.py` 每次 append）

| 欄位 | 型態 | 說明 | 範例 |
|---|---|---|---|
| fetch_time | 時間 | 抓取時間（台灣時間，`YYYY-MM-DD HH:MM:SS`） | 2025-01-06 08:05:12 |
| station_id | 文字 | 站點代碼，對應 stations.csv | TNN501201001 |
| available_bikes | 整數 | 可借車數 | 7 |
| available_spaces | 整數 | 可還空位數 | 23 |

- 資料來源：優先用 TDX；TDX 失敗或回傳空資料時，改用 YouBike 官方資料補上（每一批用哪個來源，記在 `logs/collect.log` 的 `source=`）。

### `data/raw/youbike_official_raw.csv`（由 `collect/collect.py` 每次 append，核對用）

每次執行都會另外抓 [YouBike 官方公開資料](https://apis.youbike.com.tw/json/station-yb2.json)，和 `youbike_raw.csv` 用**同一個 `fetch_time`**，所以可以用 `fetch_time + station_id` 把兩份資料對起來比較。

| 欄位 | 型態 | 說明 | 範例 |
|---|---|---|---|
| fetch_time | 時間 | 抓取時間，和 youbike_raw.csv 同一批相同 | 2025-01-06 08:05:12 |
| station_id | 文字 | 站點代碼，對應 stations.csv | TNN501201001 |
| available_bikes | 整數 | 可借車數（官方欄位 `available_spaces`） | 7 |
| available_spaces | 整數 | 可還空位數（官方欄位 `empty_spaces`） | 23 |
| source_update_time | 時間 | 官方資料本身的更新時間（官方欄位 `updated_at`） | 2025-01-06 08:04:40 |

### `data/raw/weather.csv`（由 `collect/fetch_weather.py` 產生）

| 欄位 | 型態 | 說明 | 範例 |
|---|---|---|---|
| time | 時間 | 台灣時間整點 | 2026-12-01 10:00:00 |
| temperature | 小數 | 該整點氣溫（攝氏） | 22.4 |
| precipitation | 小數 | 前一小時累積雨量（mm） | 0.3 |

### `data/processed/features.csv`（由 `process/clean.py` 產生）

| 欄位 | 型態 | 說明 |
|---|---|---|
| station_id | 文字 | 站點代碼 |
| time | 時間 | 對齊到 15 分鐘整點的時間（`YYYY-MM-DD HH:MM:SS`，例如 10:15:42 → 10:15:00） |
| bikes_now | 整數 | 現在的可借車數 |
| bikes_15min_ago | 整數 | 15 分鐘前的可借車數 |
| bikes_30min_ago | 整數 | 30 分鐘前的可借車數 |
| hour | 整數 | 幾點（0–23） |
| weekday | 整數 | 星期幾（0=星期一 … 6=星期日） |
| is_weekend | 整數 | 週末為 1，平日為 0 |
| temperature | 小數 | 氣溫（攝氏） |
| is_rain | 整數 | 有下雨為 1，沒有為 0 |
| capacity | 整數 | 總車位數 |
| bikes_after_30min | 整數 | **30 分鐘後的可借車數（預測目標／答案）** |
