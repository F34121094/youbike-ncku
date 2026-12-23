"""
train.py — 訓練並比較「30 分鐘後可借車數」的預測模型

輸入：
    data/processed/features.csv

輸出：
    models/model.joblib        最終模型（BikeModel，用全部資料重新訓練過）
    results/metrics.csv        model_name, mae（測試集，每個模型一列）
    results/predictions.csv    station_id, time, actual, predicted（測試集的預測結果）

執行方式（在專案根目錄）：
    python model/train.py
"""

from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression, Ridge
from sklearn.metrics import mean_absolute_error
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from bike_model import INPUT_COLS, BikeModel

ROOT = Path(__file__).resolve().parents[1]
FEATURES_CSV = ROOT / "data" / "processed" / "features.csv"
MODEL_FILE = ROOT / "models" / "model.joblib"
METRICS_CSV = ROOT / "results" / "metrics.csv"
PREDICTIONS_CSV = ROOT / "results" / "predictions.csv"

TEST_START = pd.Timestamp("2026-12-16")  # 這天以後是測試集；選模型、調參數只用這天以前的資料
TARGET_COL = "bikes_after_30min"
# 對照組（線性迴歸、Ridge、隨機森林）只用這 9 個基本特徵
BASIC_COLS = INPUT_COLS[2:]


def main() -> None:
    df = pd.read_csv(FEATURES_CSV, parse_dates=["time"])
    # 依時間切，不能隨機切。訓練集的「答案」（30 分鐘後）也必須落在測試期之前
    train = df[df["time"] + pd.Timedelta("30min") < TEST_START]
    test = df[df["time"] >= TEST_START]
    print(f"訓練 {len(train):,} 列（到 {train['time'].max()}），測試 {len(test):,} 列（到 {test['time'].max()}）")

    y_train, y_test = train[TARGET_COL], test[TARGET_COL]
    capacity = test["capacity"].to_numpy()

    predictions = {"baseline": test["bikes_now"].to_numpy()}  # 直接猜「和現在一樣」
    for name, model in {
        "linear_regression": LinearRegression(),
        "ridge": make_pipeline(StandardScaler(), Ridge(alpha=1.0)),  # 各欄位單位不同，要先標準化
        "random_forest": RandomForestRegressor(n_estimators=100, min_samples_leaf=10, random_state=0, n_jobs=-1),
    }.items():
        model.fit(train[BASIC_COLS], y_train)
        predictions[name] = np.clip(model.predict(test[BASIC_COLS]), 0, capacity)
    predictions["gradient_boosting_history"] = BikeModel().fit(train[INPUT_COLS], y_train).predict(test[INPUT_COLS])

    metrics = pd.DataFrame([
        {"model_name": name, "mae": round(mean_absolute_error(y_test, p), 4)} for name, p in predictions.items()
    ])
    print(metrics.to_string(index=False))

    # 最終模型在看測試成績之前就決定好了（用 12/16 以前的滾動驗證選的），不是挑測試分數最高的
    result = test[["station_id", "time"]].assign(
        actual=y_test, predicted=predictions["gradient_boosting_history"].round(2))

    METRICS_CSV.parent.mkdir(parents=True, exist_ok=True)
    MODEL_FILE.parent.mkdir(parents=True, exist_ok=True)
    metrics.to_csv(METRICS_CSV, index=False, lineterminator="\n")
    result.sort_values(["time", "station_id"]).to_csv(
        PREDICTIONS_CSV, index=False, lineterminator="\n", date_format="%Y-%m-%d %H:%M:%S")

    # 評分完，用全部資料（含測試期）重新訓練一次給網站用，讓它學到最新的規律
    joblib.dump(BikeModel().fit(df[INPUT_COLS], df[TARGET_COL]), MODEL_FILE, compress=3)
    print(f"已產生 {MODEL_FILE.relative_to(ROOT)}、{METRICS_CSV.relative_to(ROOT)}、{PREDICTIONS_CSV.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
