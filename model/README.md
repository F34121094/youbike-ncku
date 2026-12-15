# model/ — 訓練模型

## 這個資料夾負責什麼
`train.py` 用特徵表訓練「30 分鐘後可借車數」的預測模型，比較幾個模型的誤差（MAE），存下表現最好的模型和預測結果。

## 輸入
`data/processed/features.csv`，欄位：

station_id, time, bikes_now, bikes_15min_ago, bikes_30min_ago, hour, weekday, is_weekend, temperature, is_rain, capacity, bikes_after_30min

- 模型輸入（X）：bikes_now, bikes_15min_ago, bikes_30min_ago, hour, weekday, is_weekend, temperature, is_rain, capacity
- 預測目標（y）：bikes_after_30min
- 每站每 15 分鐘一列，格式詳見 [`process/README.md`](../process/README.md)。

`clean.py` 還沒做完時，先產生假的特徵表來開發（7 天、真站點、每 15 分鐘一列，時間在 2025 年）：

```bash
python tools/make_fake_data.py --role train
```

## 輸出：完成後應該長這樣

### `results/metrics.csv` — 每個模型一列
```
model_name,mae
baseline,2.55
linear_regression,2.38
random_forest,2.42
```
（數字只是示意。）
- 欄位剛好是 `model_name,mae`。`mae` = 測試集上平均差幾台車，越小越好。
- 一定要有 `baseline`（直接猜「30 分鐘後 = 現在」，predicted = bikes_now），其他模型要跟它比。
- 模型名稱用小寫加底線；想多比幾個模型（例如 `gradient_boosting`）就多加幾列。

### `results/predictions.csv` — 最佳模型在測試集的每一筆預測
```
station_id,time,actual,predicted
TNN501305005,2026-12-11 14:00:00,7,6.89
TNN501305008,2026-12-11 14:00:00,14,9.2
```
- `time` 是「做預測的時間點」（和 features.csv 的 time 一樣），`actual` = 那一列的 bikes_after_30min。
- `predicted` 是小數；請限制在 0 ~ capacity 之間（例如 `.clip(0, capacity)`）。
- 依 `time`、`station_id` 排序。

### `models/model.joblib` — 表現最好的模型
- 用 `joblib.dump(model, "models/model.joblib")` 存。
- **app 會這樣用它**，所以必須能直接跑：
  ```python
  model = joblib.load("models/model.joblib")
  model.predict(df[FEATURE_COLS])   # FEATURE_COLS 就是上面 9 個 X 欄位，順序一樣
  ```
  如果有做前處理（例如補 temperature 空值、標準化），請用 sklearn 的 `Pipeline` 包進模型裡一起存，app 才不用重做一次。

## 做完的檢查方式
1. 執行 `python model/train.py`，確認上面三個檔案都有產生。
2. `results/metrics.csv` 第一列剛好是 `model_name,mae`；行數 = 比較的模型數量 + 1（標題列）。
3. 至少要有一個 baseline，而且其他模型的 MAE 應該比 baseline 小，不然模型沒有學到東西。
4. `results/predictions.csv` 第一列剛好是 `station_id,time,actual,predicted`；行數約為 features.csv 的 20%（測試集比例）。
5. 確認訓練 / 測試是「依時間切」：測試集的 time 全部晚於訓練集。
6. 在 Python 裡 `joblib.load("models/model.joblib")` 能成功讀回，並能對一列特徵 `predict`。
7. 換成真的 features.csv 後再跑一次，假資料產生的三個檔案會被覆蓋成真的結果，再 commit。
