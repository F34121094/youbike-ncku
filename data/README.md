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
