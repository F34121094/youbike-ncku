# app/ — Streamlit 網站

## 這個資料夾負責什麼
`app.py` 是給使用者看的網站：在地圖上顯示成大周圍的 YouBike 站，以及每站 30 分鐘後的預測可借車數和模型表現。

## 輸入
| 檔案 | 欄位 / 內容 |
|---|---|
| `data/stations.csv` | station_id, station_name, lat, lon, capacity |
| `data/processed/features.csv` | station_id, time, bikes_now, bikes_15min_ago, bikes_30min_ago, hour, weekday, is_weekend, temperature, is_rain, capacity, bikes_after_30min |
| `models/model.joblib` | train.py 存下的模型 |
| `results/metrics.csv` | model_name, mae |
| `results/predictions.csv` | station_id, time, actual, predicted |

各檔案完成後的樣子見 [`process/README.md`](../process/README.md)（features.csv）和 [`model/README.md`](../model/README.md)（model.joblib、metrics.csv、predictions.csv）。

`clean.py`、`train.py` 還沒做完時，先產生全部的假輸入來開發（用 `stations.csv` 的真站點，地圖位置是對的；時間在 2025 年）：

```bash
python tools/make_fake_data.py --role app
```

如果 `features.csv` 已經有真資料，它會沿用真資料，只產生 model 和 results。

## 輸出
不產生檔案，輸出是網頁畫面。

## 做完的檢查方式
1. 在專案根目錄執行 `streamlit run app/app.py`，瀏覽器會自動打開 http://localhost:8501 。
2. 地圖中心在成大，站點數量和 `data/stations.csv` 的行數 − 1 相同。
3. 點站點能看到站名、現在車數、預測車數；預測值不會是負數、也不會超過 capacity。
4. 模型表現區塊顯示的 MAE 和 `results/metrics.csv` 一致。
5. 把 `models/model.joblib` 暫時改名，網頁應顯示提示訊息，而不是一大串紅色錯誤。
