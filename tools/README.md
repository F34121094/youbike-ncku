# tools/ — 開發用小工具

> 2026-12-23 起 features.csv、模型和結果都已經是真的，不再需要 `make_fake_data.py`；它產生的假模型也不能給現在的網站用。

## check_data.py — 檢查收集到的資料、估算 TDX 點數

```bash
python tools/check_data.py                    # 預設：間隔超過 20 分鐘算缺漏、額度 3 點
python tools/check_data.py --gap-minutes 30 --budget 3
```

讀 `data/raw/youbike_raw.csv` 與 `logs/collect.log`，印出（不會改任何檔案）：
1. 總筆數、抓了幾次、第一筆與最後一筆 fetch_time
2. 每天的筆數與抓取次數（完整一天應為 96 次）
3. 相鄰兩次抓取間隔超過 `--gap-minutes` 分鐘的缺漏時段（我們每 15 分鐘抓一次，所以預設 20 分鐘）
4. 依 log 裡每次 API 的 bytes 估算累計點數（呼叫次數 ÷ 1500 + MB ÷ 150）、剩下的點數還能抓幾天
   （用解壓縮後的大小計算，略偏高；正確數字以 TDX 會員中心為準）

---

## make_fake_data.py — 依負責的步驟產生假資料

每一步只透過檔案交接，但上一步還沒做完時，下一步就沒有輸入可用。這支程式會先問你**負責哪一步**，再產生你需要的「上一步的輸出」：

```bash
python tools/make_fake_data.py               # 會問：1. clean  2. train  3. app
python tools/make_fake_data.py --role train  # 直接指定，不問
```

| 你負責 | 產生的假資料 | 說明 |
|---|---|---|
| 1. clean | （通常不產生） | 真資料已經在收了，直接用真資料開發。只有 `data/raw/youbike_raw.csv` 是空的時候，才產生 10 個假站點（`FAKE001`～`FAKE010`）、每 15 分鐘一批的原始資料 |
| 2. train | `data/processed/features.csv` | 用 `data/stations.csv` 的真站點，7 天、每 15 分鐘一列 |
| 3. app | `features.csv`、`models/model.joblib`、`results/metrics.csv`、`results/predictions.csv` | features.csv 已有資料就沿用；再用它訓練一個小模型（baseline、linear_regression、random_forest）產生其餘三個檔案 |

其他參數：`--days 7`（天數）、`--seed 42`（亂數種子，同一個種子產生同樣的資料）、`--force`（檔案已有資料時強制覆蓋，平常不要用）。

### 假資料怎麼產生的
- **時間**：從 2025-01-06（星期一）00:00 開始，每 15 分鐘一筆，和 collect.py 的頻率一樣。**假資料的時間一律在 2025 年**（真資料從 2026-11-23 開始），一看就知道是假的。
- **車數**：`容量 × (每天的規律 + 每站偏差 + 延續的雜訊 + 下雨效果)`，再限制在 0～容量之間。
  - 每天的規律：餘弦曲線，平日凌晨 1 點約 85% 有車、下午 1 點約 15%（學生白天把車騎走）；週末起伏比較小（35%～65%）。
  - 每站偏差：每站固定多或少 0～10%，各站才不會一模一樣。
  - 延續的雜訊：`這次雜訊 = 0.5 × 上次雜訊 + 隨機值`，車數會慢慢飄動，不會每 15 分鐘亂跳。
  - 下雨時車多 10%（沒人騎）。
- **天氣**：台南冬天的溫度曲線（清晨約 16°C、下午約 25°C），平均約一天下一場 1～3 小時的雨。
- **特徵**：同一站往前 1 / 2 筆 = 15 / 30 分鐘前，往後 2 筆 = 30 分鐘後（答案），和 clean.py 的規則一樣。

### 做完的檢查方式
1. `--role train`：畫面顯示「已產生 data\processed\features.csv（約 40,000 筆…）」，第一列和 `process/README.md` 的欄位一樣。
2. `--role app`：另外產生 3 個檔案；`results/metrics.csv` 裡 linear_regression / random_forest 的 MAE 比 baseline 小。
3. 再跑一次會拒絕覆蓋（保護組員的成果），要覆蓋加 `--force`。

### ⚠️ 假資料不要 commit
用完還原：
```bash
git checkout -- data/processed/features.csv
```
`models/model.joblib`、`results/metrics.csv`、`results/predictions.csv` 直接刪掉。commit 前用 `git status` 確認沒有它們（或確認裡面的時間不是 2025 年）。
