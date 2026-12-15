"""
make_fake_data.py — 依「你負責哪一步」產生對應的假資料，讓組員不用等上一步做完就能開發

執行時會先問你負責哪一步，再產生你需要的「上一步的輸出」：

    1. clean（整理資料）  需要 data/stations.csv、data/raw/youbike_raw.csv
         → 真資料已經在收了，通常「不需要」假資料，直接用真資料開發。
           只有在 data/raw/youbike_raw.csv 是空的時候才會產生假的原始資料（每 15 分鐘一筆）。
    2. train（訓練模型）  需要 data/processed/features.csv
         → 用 data/stations.csv 的真站點，產生 7 天、每 15 分鐘一筆的假特徵表。
    3. app（做網站）      需要 features.csv + models/model.joblib + results/metrics.csv + results/predictions.csv
         → 產生假特徵表（若 features.csv 已經有資料就沿用），再用它訓練一個小模型、算出假的評估結果。

假資料的格式和真的完全一樣（欄位、順序、時間格式），之後換成真資料時程式不用改。
假的時間一律落在 2025-01（真資料從 2026-11-23 開始），一看就知道是假的。

執行方式（在專案根目錄）：
    python tools/make_fake_data.py                 # 會問你負責哪一步
    python tools/make_fake_data.py --role train    # 直接指定，不問
    python tools/make_fake_data.py --role app --force   # 檔案裡已有資料時，強制覆蓋

⚠️ 假資料請「不要」commit 推上 GitHub。用完還原：
    git checkout -- data/processed/features.csv
    刪掉 models/model.joblib、results/metrics.csv、results/predictions.csv
"""

import argparse
import csv
import math
import random
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATIONS_CSV = ROOT / "data" / "stations.csv"
RAW_CSV = ROOT / "data" / "raw" / "youbike_raw.csv"
FEATURES_CSV = ROOT / "data" / "processed" / "features.csv"
MODEL_FILE = ROOT / "models" / "model.joblib"
METRICS_CSV = ROOT / "results" / "metrics.csv"
PREDICTIONS_CSV = ROOT / "results" / "predictions.csv"

STATION_COLUMNS = ["station_id", "station_name", "lat", "lon", "capacity"]
RAW_COLUMNS = ["fetch_time", "station_id", "available_bikes", "available_spaces"]
FEATURE_COLUMNS = [
    "station_id", "time", "bikes_now", "bikes_15min_ago", "bikes_30min_ago",
    "hour", "weekday", "is_weekend", "temperature", "is_rain", "capacity",
    "bikes_after_30min",
]
# 和 model/train.py 的 FEATURE_COLS 一樣（模型輸入，順序也一樣）
FEATURE_COLS = [
    "bikes_now", "bikes_15min_ago", "bikes_30min_ago",
    "hour", "weekday", "is_weekend", "temperature", "is_rain", "capacity",
]
TARGET_COL = "bikes_after_30min"

NCKU_LAT, NCKU_LON = 22.997, 120.219
INTERVAL_MIN = 15                      # 和 collect.py 一樣：每 15 分鐘一筆
START = datetime(2025, 1, 6, 0, 0, 0)  # 從某個星期一 00:00 開始（2025 年 = 假資料）
TEST_RATIO = 0.2                       # 最後 20% 的時間當測試集（和 train.py 約定一樣）

ROLES = {
    "1": "clean", "clean": "clean",
    "2": "train", "train": "train",
    "3": "app", "app": "app",
}


# ---------------------------------------------------------------- 共用小工具

def has_data(path: Path) -> bool:
    """檔案存在，而且除了標題列外還有資料（.joblib 只要存在就算）。"""
    if not path.exists():
        return False
    if path.suffix == ".joblib":
        return True
    with open(path, encoding="utf-8") as f:
        return sum(1 for _ in f) > 1


def check_overwrite(paths: list[Path], force: bool) -> bool:
    """要寫的檔案裡已經有資料時，除非 --force，否則拒絕覆蓋。"""
    existing = [p for p in paths if has_data(p)]
    if existing and not force:
        print("下列檔案已經有資料（可能是真資料或組員的成果），為了安全不覆蓋：")
        for p in existing:
            print(f"  {p.relative_to(ROOT)}")
        print("確定要覆蓋請加上 --force")
        return False
    return True


def write_csv(path: Path, columns: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def fmt(t: datetime) -> str:
    return t.strftime("%Y-%m-%d %H:%M:%S")


def load_stations(rng: random.Random) -> list[dict]:
    """優先用 data/stations.csv 的真站點（網站地圖才會在正確位置）；沒有的話才做 10 個假站點。"""
    if has_data(STATIONS_CSV):
        with open(STATIONS_CSV, encoding="utf-8") as f:
            stations = list(csv.DictReader(f))
        for s in stations:
            s["capacity"] = int(s["capacity"])
        return stations
    return make_fake_stations(rng)


def make_fake_stations(rng: random.Random, n: int = 10) -> list[dict]:
    return [
        {
            "station_id": f"FAKE{i:03d}",
            "station_name": f"假站點{i:02d}",
            # 在成大周圍約 1 公里內隨機撒點（0.01 度 ≈ 1.1 公里）
            "lat": round(NCKU_LAT + rng.uniform(-0.009, 0.009), 6),
            "lon": round(NCKU_LON + rng.uniform(-0.009, 0.009), 6),
            "capacity": rng.choice([20, 24, 30, 36, 40]),
        }
        for i in range(1, n + 1)
    ]


# ---------------------------------------------------------------- 假的車數與天氣

def bikes_ratio(t: datetime) -> float:
    """回傳 0~1：這個時間點大約有幾成的車位有車。
    平日：白天學生把車騎走（13 點最少）、半夜最多；週末起伏比較小。"""
    hour = t.hour + t.minute / 60
    amplitude = 0.35 if t.weekday() < 5 else 0.15
    return 0.5 + amplitude * math.cos((hour - 1) / 24 * 2 * math.pi)


def make_weather(n_steps: int, rng: random.Random) -> list[tuple[float, int]]:
    """每個時段一組 (temperature, is_rain)。台南冬天：清晨約 16 度、下午約 25 度，偶爾下一陣雨。"""
    weather = []
    raining_left = 0
    for step in range(n_steps):
        t = START + timedelta(minutes=INTERVAL_MIN * step)
        hour = t.hour + t.minute / 60
        temp = 20.5 + 4.5 * math.cos((hour - 14) / 24 * 2 * math.pi) + rng.gauss(0, 0.5)
        if raining_left == 0 and rng.random() < 0.01:   # 平均約 1 天開始下 1 次雨
            raining_left = rng.randint(4, 12)            # 每次下 1~3 小時
        is_rain = 1 if raining_left > 0 else 0
        if is_rain:
            raining_left -= 1
            temp -= 2
        weather.append((round(temp, 1), is_rain))
    return weather


def make_series(cap: int, n_steps: int, weather, rng: random.Random) -> list[int]:
    """一個站連續 n_steps 個時段的可借車數。"""
    offset = rng.uniform(-0.1, 0.1)  # 每站各自有點偏差，才不會每站都一樣
    noise = 0.0
    series = []
    for step in range(n_steps):
        t = START + timedelta(minutes=INTERVAL_MIN * step)
        noise = 0.5 * noise + rng.gauss(0, 0.07)  # 會延續的雜訊，比較像真實資料
        rain_effect = 0.1 * weather[step][1]       # 下雨沒人騎，車比較多
        bikes = round(cap * (bikes_ratio(t) + offset + noise + rain_effect))
        series.append(max(0, min(cap, bikes)))
    return series


# ---------------------------------------------------------------- 各角色要的假資料

def make_raw(stations: list[dict], n_days: int, rng: random.Random) -> list[dict]:
    """原始資料 youbike_raw.csv：每 15 分鐘一批，同一批所有站的 fetch_time 相同（和 collect.py 一樣）。"""
    n_steps = n_days * 24 * 60 // INTERVAL_MIN
    weather = make_weather(n_steps, rng)
    series = {s["station_id"]: make_series(s["capacity"], n_steps, weather, rng) for s in stations}
    rows = []
    for step in range(n_steps):
        # 真實資料的 fetch_time 不會剛好在整點，加幾秒誤差
        fetch_time = START + timedelta(minutes=INTERVAL_MIN * step, seconds=rng.randint(10, 50))
        for s in stations:
            bikes = series[s["station_id"]][step]
            rows.append({
                "fetch_time": fmt(fetch_time),
                "station_id": s["station_id"],
                "available_bikes": bikes,
                "available_spaces": s["capacity"] - bikes,
            })
    return rows


def make_features(stations: list[dict], n_days: int, rng: random.Random) -> list[dict]:
    """特徵表 features.csv：每站每 15 分鐘一列。
    往前 1 列 = 15 分鐘前、往前 2 列 = 30 分鐘前、往後 2 列 = 30 分鐘後（預測目標）。"""
    n_steps = n_days * 24 * 60 // INTERVAL_MIN
    weather = make_weather(n_steps, rng)
    rows = []
    for s in stations:
        cap = s["capacity"]
        b = make_series(cap, n_steps, weather, rng)
        # 最前面 30 分鐘沒有「過去」、最後 30 分鐘沒有「答案」，所以只做 2 ~ n_steps-3
        for i in range(2, n_steps - 2):
            t = START + timedelta(minutes=INTERVAL_MIN * i)
            rows.append({
                "station_id": s["station_id"],
                "time": fmt(t),
                "bikes_now": b[i],
                "bikes_15min_ago": b[i - 1],
                "bikes_30min_ago": b[i - 2],
                "hour": t.hour,
                "weekday": t.weekday(),
                "is_weekend": 1 if t.weekday() >= 5 else 0,
                "temperature": weather[i][0],
                "is_rain": weather[i][1],
                "capacity": cap,
                "bikes_after_30min": b[i + 2],
            })
    rows.sort(key=lambda r: (r["time"], r["station_id"]))
    return rows


def make_model_outputs() -> None:
    """用 features.csv 訓練一個小模型，產生 app 需要的 model.joblib、metrics.csv、predictions.csv。
    這不是正式的 train.py，只是讓網站有東西可以讀；數字本身沒有意義。"""
    import joblib
    import pandas as pd
    from sklearn.ensemble import RandomForestRegressor
    from sklearn.linear_model import LinearRegression
    from sklearn.metrics import mean_absolute_error

    df = pd.read_csv(FEATURES_CSV, parse_dates=["time"]).sort_values(["time", "station_id"])
    df["temperature"] = df["temperature"].fillna(df["temperature"].mean()).fillna(20.0)
    # 依時間切：最後 20% 的時間當測試集
    cut = df["time"].quantile(1 - TEST_RATIO)
    train, test = df[df["time"] < cut], df[df["time"] >= cut]
    X_train, y_train = train[FEATURE_COLS], train[TARGET_COL]
    X_test, y_test = test[FEATURE_COLS], test[TARGET_COL]

    models = {
        "linear_regression": LinearRegression(),
        "random_forest": RandomForestRegressor(n_estimators=50, max_depth=10, random_state=0, n_jobs=-1),
    }
    metrics = [{"model_name": "baseline", "mae": round(mean_absolute_error(y_test, X_test["bikes_now"]), 4)}]
    best_name, best_mae, best_pred = None, float("inf"), None
    for name, model in models.items():
        model.fit(X_train, y_train)
        pred = model.predict(X_test).clip(0, X_test["capacity"])
        mae = mean_absolute_error(y_test, pred)
        metrics.append({"model_name": name, "mae": round(mae, 4)})
        if mae < best_mae:
            best_name, best_mae, best_pred = name, mae, pred

    MODEL_FILE.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(models[best_name], MODEL_FILE)
    write_csv(METRICS_CSV, ["model_name", "mae"], metrics)
    predictions = pd.DataFrame({
        "station_id": test["station_id"].values,
        "time": test["time"].dt.strftime("%Y-%m-%d %H:%M:%S").values,
        "actual": y_test.values,
        "predicted": best_pred.round(2),
    })
    PREDICTIONS_CSV.parent.mkdir(parents=True, exist_ok=True)
    predictions.to_csv(PREDICTIONS_CSV, index=False, encoding="utf-8", lineterminator="\n")
    print(f"已產生 {MODEL_FILE.relative_to(ROOT)}（{best_name}）")
    print(f"已產生 {METRICS_CSV.relative_to(ROOT)}（{len(metrics)} 個模型）")
    print(f"已產生 {PREDICTIONS_CSV.relative_to(ROOT)}（{len(predictions):,} 筆）")


# ---------------------------------------------------------------- 各角色的流程

def run_clean(args, rng) -> bool:
    if has_data(RAW_CSV) and not args.force:
        print("data/raw/youbike_raw.csv 裡已經有真資料了，負責 clean 的同學請直接用真資料開發，不需要假資料。")
        print("（真資料一樣是每 15 分鐘一批；要注意的缺漏時段與停用站點見 data/README.md）")
        return False
    if has_data(RAW_CSV) and args.force:
        print("⚠️ 你加了 --force，會把真的原始資料蓋掉！用完務必 git checkout -- data/ 還原，絕對不要 commit。")
    stations = make_fake_stations(rng)
    raw = make_raw(stations, args.days, rng)
    write_csv(STATIONS_CSV, STATION_COLUMNS, stations)
    write_csv(RAW_CSV, RAW_COLUMNS, raw)
    print(f"已產生 {STATIONS_CSV.relative_to(ROOT)}（{len(stations)} 站）")
    print(f"已產生 {RAW_CSV.relative_to(ROOT)}（{len(raw):,} 筆，每 15 分鐘一批）")
    return True


def run_train(args, rng) -> bool:
    if not check_overwrite([FEATURES_CSV], args.force):
        return False
    rows = make_features(load_stations(rng), args.days, rng)
    write_csv(FEATURES_CSV, FEATURE_COLUMNS, rows)
    print(f"已產生 {FEATURES_CSV.relative_to(ROOT)}（{len(rows):,} 筆，{args.days} 天，每 15 分鐘一列）")
    return True


def run_app(args, rng) -> bool:
    outputs = [MODEL_FILE, METRICS_CSV, PREDICTIONS_CSV]
    if not check_overwrite(outputs, args.force):
        return False
    if has_data(FEATURES_CSV):
        print("features.csv 已經有資料，直接沿用它來產生模型與結果。")
    else:
        rows = make_features(load_stations(rng), args.days, rng)
        write_csv(FEATURES_CSV, FEATURE_COLUMNS, rows)
        print(f"已產生 {FEATURES_CSV.relative_to(ROOT)}（{len(rows):,} 筆）")
    print("訓練小模型中（約 10~30 秒）…")
    make_model_outputs()
    return True


def ask_role() -> str:
    print("你負責哪一步？")
    print("  1. clean  整理資料（process/clean.py）")
    print("  2. train  訓練模型（model/train.py）")
    print("  3. app    做網站  （app/app.py）")
    while True:
        answer = input("請輸入 1、2 或 3：").strip().lower()
        if answer in ROLES:
            return ROLES[answer]
        print("看不懂，請輸入 1、2 或 3。")


def main() -> None:
    parser = argparse.ArgumentParser(description="依負責的步驟產生假的 YouBike 資料")
    parser.add_argument("--role", choices=["clean", "train", "app"], help="負責哪一步（不給就會問）")
    parser.add_argument("--days", type=int, default=7, help="假資料天數（預設 7 天，含平日和週末）")
    parser.add_argument("--force", action="store_true", help="已有資料時仍強制覆蓋")
    parser.add_argument("--seed", type=int, default=42, help="亂數種子（同一個種子會產生同樣的資料）")
    args = parser.parse_args()

    role = args.role or ask_role()
    rng = random.Random(args.seed)
    generated = {"clean": run_clean, "train": run_train, "app": run_app}[role](args, rng)
    if generated:
        print("提醒：假資料（時間在 2025 年）請不要 commit。還原方式見 tools/README.md。")


if __name__ == "__main__":
    main()
