# model/ — 訓練模型

## 這個資料夾負責什麼
`train.py` 用特徵表訓練「30 分鐘後可借車數」的預測模型，比較幾個模型的誤差（MAE），存下表現最好的模型和預測結果。

## 輸入
`data/processed/features.csv`，欄位：

station_id, time, bikes_now, bikes_15min_ago, bikes_30min_ago, hour, weekday, is_weekend, temperature, is_rain, capacity, bikes_after_30min

- 模型輸入（X）：`bike_model.py` 的 `INPUT_COLS`（station_id, time, bikes_now, bikes_15min_ago, bikes_30min_ago, hour, weekday, is_weekend, temperature, is_rain, capacity）
- 預測目標（y）：bikes_after_30min
- 每站每 15 分鐘一列，格式詳見 [`process/README.md`](../process/README.md)。

## 模型怎麼做的（`bike_model.py`）
- **預測「30 分鐘內增減幾台」**，再加回現在的車數，而不是直接預測車數。
- **歷史規律**：模型記住每一站在一天中各時段平常的車數與增減（平日／週末分開，同一個星期幾權重較高）。計算時排除當天，不會偷看答案。這是效果進步最多的地方。
- 用 `HistGradientBoostingRegressor` 直接最小化 MAE。

## 怎麼評估的
- 依時間切：2026-12-16 以前訓練，12-16 ～ 12-23 測試。
- 特徵、參數、最終模型都只用 12-16 以前的資料（4 段滾動驗證）決定，測試集沒有拿來選模型。
- 測試集結果（MAE）：

| 模型 | MAE |
|---|---|
| baseline（猜和現在一樣） | 1.629 |
| linear_regression（9 個基本特徵） | 1.801 |
| ridge（9 個基本特徵，alpha=1） | 1.801 |
| random_forest（9 個基本特徵） | 1.749 |
| **gradient_boosting_history** | **1.442** |

- 限制：車數不變或只變 1～2 台時，模型和 baseline 差不多；優勢來自車數大幅變動的時候（30 分鐘內變動超過 5 台時，MAE 10.9 → 8.2），但這種時候誤差仍然不小。週日幾乎沒有比 baseline 好。資料只有約 4 週，寒假等情況沒有涵蓋。
- 評分後會用全部資料重新訓練一次，存成 `models/model.joblib` 給網站用。

## 用全新資料再驗證一次（2026-12-27）
資料收集在 12-27 停止後，拿網站用的 `models/model.joblib`（只學到 12-23 11:00 為止的資料）預測之後的 22,243 筆（12-23 11:30 ～ 12-27 10:00）。這些資料模型完全沒看過，也沒有因為這次結果再改模型。

| 期間 | 筆數 | baseline MAE | 模型 MAE |
|---|---|---|---|
| **全部新資料** | 22,243 | 1.512 | **1.454** |
| 12-23（三）11:30 起 | 2,950 | 2.133 | **1.862** |
| 12-24（四） | 5,664 | 1.883 | **1.614** |
| 12-25（五，行憲紀念日） | 5,546 | **1.590** | 1.725 |
| 12-26（六） | 5,664 | **1.052** | 1.090 |
| 12-27（日）到 10:00 | 2,419 | **0.783** | 0.816 |
| 30 分鐘內變動超過 5 台時 | 1,363 | 10.527 | **8.715** |

- 模型的 MAE 和原本測試集差不多（1.442 → 1.454），但只比 baseline 好約 4%（原本約 11%）。
- 平日比 baseline 好約 13～14%；放假的三天都略輸 baseline。
- 12-25 可能是因為模型沒有「國定假日」特徵，把它當成一般週五（推測，還沒驗證）。加入國定假日特徵是未來可以改進的方向。
- 沒有重新訓練：試過多加 12-23 ～ 12-24 的資料重訓，12-25 以後的 MAE 是 1.302 → 1.308，沒有變好。
- 限制：新資料只有約 4 天，而且大多是假日，平日的樣本不多。
- `results/` 裡的檔案仍是原本測試集（12-16 ～ 12-23）的結果，沒有加入這次驗證。

## 輸出：完成後應該長這樣

### `results/metrics.csv` — 每個模型一列
```
model_name,mae
baseline,1.6292
linear_regression,1.801
ridge,1.801
random_forest,1.7488
gradient_boosting_history,1.4419
```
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
- app 這樣用它（要先把 `model/` 加進 `sys.path`，joblib 才找得到 `bike_model.py`）：
  ```python
  model = joblib.load("models/model.joblib")
  model.predict(df[INPUT_COLS])   # from bike_model import INPUT_COLS
  ```
  scikit-learn 版本要和 `requirements.txt` 一樣，換版本就重新訓練一次。

## 做完的檢查方式
1. 執行 `python model/train.py`，確認上面三個檔案都有產生。
2. `results/metrics.csv` 第一列剛好是 `model_name,mae`；行數 = 比較的模型數量 + 1（標題列）。
3. 至少要有一個 baseline，而且最終模型的 MAE 要比 baseline 小。
4. `results/predictions.csv` 第一列剛好是 `station_id,time,actual,predicted`；行數等於 12-16 以後的列數 + 1。
5. 確認訓練 / 測試是「依時間切」：測試集的 time 全部晚於訓練集。
6. 在 Python 裡 `joblib.load("models/model.joblib")` 能成功讀回，並能對一列特徵 `predict`。
7. features.csv 有更新時重跑一次，再 commit。
