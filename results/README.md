# results/ — 模型評估結果

| 檔案 | 由誰產生 | 欄位 |
|---|---|---|
| `metrics.csv` | `model/train.py` | model_name, mae（每個模型一列，MAE 越小越好） |
| `predictions.csv` | `model/train.py` | station_id, time, actual, predicted（測試集的實際值與預測值） |

這兩個檔案會上傳到 GitHub，`app/app.py` 會讀它們來顯示模型表現。

（`.gitkeep` 只是讓 git 保留這個空資料夾用的，可以忽略。）

## 檔案格式約定（欄位名稱不可更動！）

### `results/predictions.csv`（由 `model/train.py` 產生）

| 欄位 | 型態 | 說明 |
|---|---|---|
| station_id | 文字 | 站點代碼 |
| time | 時間 | 做預測的時間點 |
| actual | 整數 | 30 分鐘後實際的車數 |
| predicted | 小數 | 模型預測的車數 |

### `results/metrics.csv`（由 `model/train.py` 產生）

| 欄位 | 型態 | 說明 |
|---|---|---|
| model_name | 文字 | 模型名稱，例如 baseline、linear_regression、random_forest |
| mae | 小數 | 平均絕對誤差（平均差幾台車，越小越好） |
