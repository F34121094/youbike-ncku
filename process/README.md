# process/ — 整理資料

## 這個資料夾負責什麼
`clean.py` 把原始的可借車數清理乾淨，並算出模型需要的特徵（現在車數、15/30 分鐘前車數、時間、天氣），以及要預測的答案（30 分鐘後車數）。

## 輸入
| 檔案 | 欄位 |
|---|---|
| `data/raw/youbike_raw.csv` | fetch_time, station_id, available_bikes, available_spaces |
| `data/stations.csv` | station_id, station_name, lat, lon, capacity |
| `data/raw/station_status.csv` | fetch_time, station_id, in_service, source（用來排除停用的站） |
| 天氣資料（來源待決定） | 用來產生 temperature, is_rain |

真資料已經在收集了（2026-11-23 起，每 15 分鐘一批），**請直接用真資料開發，不需要假資料**。
要注意的缺漏時段與停用站點見 [`data/README.md`](../data/README.md)。

## 輸出：完成後 `data/processed/features.csv` 應該長這樣

一列 = 「某一站、某一個 15 分鐘時間點」。欄位（名稱、順序都要一樣）：

```
station_id,time,bikes_now,bikes_15min_ago,bikes_30min_ago,hour,weekday,is_weekend,temperature,is_rain,capacity,bikes_after_30min
TNN501305008,2026-11-26 08:00:00,12,15,19,8,3,0,19.6,0,40,8
TNN501305008,2026-11-26 08:15:00,10,12,15,8,3,0,19.9,0,40,6
TNN501305008,2026-11-26 08:30:00,8,10,12,8,3,0,20.3,0,40,5
TNN501305008,2026-11-26 08:45:00,6,8,10,8,3,0,20.6,0,40,7
```
（數字只是示意。注意同一站上下相鄰兩列：上一列的 `bikes_now` 會出現在下一列的 `bikes_15min_ago`；
往下數 2 列的 `bikes_now` 就是這一列的 `bikes_after_30min`。）

| 欄位 | 規則 |
|---|---|
| station_id | 和 `stations.csv` 一樣；**停用中的站不要出現** |
| time | `fetch_time` 往下對齊到 15 分鐘整點（`dt.floor("15min")`），格式 `YYYY-MM-DD HH:MM:SS`；同一站同一個 time 只有一列 |
| bikes_now | 這個 time 的可借車數，0 ≤ bikes_now ≤ capacity |
| bikes_15min_ago / bikes_30min_ago | 同一站往前 1 / 2 個時段（15 / 30 分鐘前）的 bikes_now |
| hour / weekday / is_weekend | 由 time 算出；weekday 0=星期一 … 6=星期日；is_weekend 是 0 或 1 |
| temperature / is_rain | 攝氏溫度（小數）／有下雨為 1；天氣來源決定前 temperature 可以先空著、is_rain 先填 0 |
| capacity | 從 `stations.csv` 依 station_id 合併 |
| bikes_after_30min | 同一站往後 2 個時段（30 分鐘後）的 bikes_now ← **預測目標** |

排序：依 `time`、再依 `station_id`。

## 做完的檢查方式
1. 執行 `python process/clean.py`，確認 `data/processed/features.csv` 有產生。
2. 第一列必須剛好是：`station_id,time,bikes_now,bikes_15min_ago,bikes_30min_ago,hour,weekday,is_weekend,temperature,is_rain,capacity,bikes_after_30min`
3. 行數：每站每天最多 96 列。目前約 58 個營運中的站 × 約 20 天，應該在 **10 萬列左右**（扣掉缺漏時段與每站頭尾各 30 分鐘）。
4. 所有 `time` 的分鐘都是 00、15、30、45，秒數都是 00；同一站沒有重複的 `time`。
5. 用 pandas 檢查：`df.isna().sum()` 應該都是 0（天氣來源還沒決定前，temperature 可以暫時是空的）；`bikes_now` 不會是負數、也不會超過 `capacity`。
6. 抽查一站：某一列的 `bikes_after_30min`，應該等於同一站 30 分鐘後那一列的 `bikes_now`；`bikes_15min_ago` 應該等於 15 分鐘前那一列的 `bikes_now`。
7. 停用的 3 站（見 `data/README.md`）在停用期間不會出現。
8. 做完後把 `features.csv` commit 上去，負責 train 和 app 的同學就可以改用真資料（記得先刪掉他們本機的假資料）。
