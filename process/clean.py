"""
clean.py — 把原始資料整理成「模型可以直接用的特徵表」

輸入：
    data/raw/youbike_raw.csv     fetch_time, station_id, available_bikes, available_spaces
    data/raw/station_status.csv  fetch_time, station_id, in_service, source（排除停用的站）
    data/raw/weather.csv         time, temperature, precipitation（collect/fetch_weather.py 產生）
    data/stations.csv            station_id, station_name, lat, lon, capacity

輸出：
    data/processed/features.csv
        station_id, time, bikes_now, bikes_15min_ago, bikes_30min_ago,
        hour, weekday, is_weekend, temperature, is_rain, capacity, bikes_after_30min

執行方式（在專案根目錄）：
    python collect/fetch_weather.py    # 先更新天氣
    python process/clean.py
"""

from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW_CSV = ROOT / "data" / "raw" / "youbike_raw.csv"
STATUS_CSV = ROOT / "data" / "raw" / "station_status.csv"
WEATHER_CSV = ROOT / "data" / "raw" / "weather.csv"
STATIONS_CSV = ROOT / "data" / "stations.csv"
FEATURES_CSV = ROOT / "data" / "processed" / "features.csv"

INTERVAL = pd.Timedelta("15min")
MAX_DELAY = pd.Timedelta("5min")  # 抓取時間比整刻晚超過這個值，就不能當作那個整刻的車數
RAIN_MM = 0.1                     # 前一小時雨量達到多少 mm 算「有下雨」

# 欄位名稱是全組約定，不可更動（順序也請照這個）
FEATURE_COLUMNS = [
    "station_id", "time", "bikes_now", "bikes_15min_ago", "bikes_30min_ago",
    "hour", "weekday", "is_weekend", "temperature", "is_rain", "capacity",
    "bikes_after_30min",
]


def clean_raw(raw: pd.DataFrame, status: pd.DataFrame, stations: pd.DataFrame) -> pd.DataFrame:
    """清理原始資料，回傳 station_id, time, bikes, capacity（同一站同一個 time 只有一列）。"""
    def report(reason: str, before: int, after: int) -> None:
        print(f"  {reason}：刪除 {before - after:,} 筆")

    # 停用的站是 0/0，留著模型會學到假的 0。每一筆對到「當時最新」的營運狀態
    n = len(raw)
    df = pd.merge_asof(
        raw.sort_values("fetch_time"),
        status.sort_values("fetch_time")[["fetch_time", "station_id", "in_service"]],
        on="fetch_time", by="station_id",
    )
    # 剛恢復營運的那一刻狀態是 1、但車數還沒更新（仍是 0/0），也要排除
    no_data = (df["available_bikes"] == 0) & (df["available_spaces"] == 0)
    df = df[(df["in_service"] != 0) & ~no_data]
    report("停用中的站", n, len(df))

    n = len(df)
    df = df.merge(stations[["station_id", "capacity"]], on="station_id", how="inner")
    df = df[df["available_bikes"].between(0, df["capacity"])]
    report("車數不合理（負數、超過車位數、不在站點清單）", n, len(df))

    # 對齊到整刻，例如 10:15:42 → 10:15:00。手動多跑的批次可能落在 10:25，不能當成 10:15
    n = len(df)
    df["time"] = df["fetch_time"].dt.floor(INTERVAL)
    df = df[df["fetch_time"] - df["time"] <= MAX_DELAY]
    report(f"離整刻超過 {MAX_DELAY.seconds // 60} 分鐘", n, len(df))

    # 同一個整刻抓了兩次時，留最接近整刻的（最早的）
    n = len(df)
    df = df.sort_values("fetch_time").drop_duplicates(["station_id", "time"], keep="first")
    report("同一時段重複", n, len(df))

    return df.rename(columns={"available_bikes": "bikes"})[["station_id", "time", "bikes", "capacity"]]


def add_bike_features(df: pd.DataFrame) -> pd.DataFrame:
    """加上 15/30 分鐘前的車數（特徵）與 30 分鐘後的車數（答案）。"""
    # 每站補齊成完整的 15 分鐘時間軸，這樣「往前 1 列」才一定是 15 分鐘前
    times = pd.date_range(df["time"].min(), df["time"].max(), freq=INTERVAL, name="time")
    index = pd.MultiIndex.from_product([sorted(df["station_id"].unique()), times],
                                       names=["station_id", "time"])
    df = df.set_index(["station_id", "time"]).reindex(index)

    # 只漏抓一次（15 分鐘）時，用前一筆補；漏更久就留空值。
    # 補的值只用在「過去的車數」：現在的車數和答案一定要是真的觀測值，不能拿補出來的數字當答案
    filled = df.groupby("station_id")["bikes"].ffill(limit=1).groupby("station_id")
    real = df.groupby("station_id")["bikes"]
    df["bikes_now"] = df["bikes"]
    df["bikes_15min_ago"] = filled.shift(1)
    df["bikes_30min_ago"] = filled.shift(2)
    df["bikes_after_30min"] = real.shift(-2)

    df = df.dropna().reset_index()  # 缺漏時段、每站頭尾各 30 分鐘
    int_cols = ["bikes_now", "bikes_15min_ago", "bikes_30min_ago", "bikes_after_30min", "capacity"]
    df[int_cols] = df[int_cols].astype(int)
    return df


def add_time_features(df: pd.DataFrame) -> pd.DataFrame:
    df["hour"] = df["time"].dt.hour
    df["weekday"] = df["time"].dt.weekday  # 0=星期一 … 6=星期日
    df["is_weekend"] = (df["weekday"] >= 5).astype(int)
    return df


def add_weather(df: pd.DataFrame, weather: pd.DataFrame) -> pd.DataFrame:
    """每一列用「最近一個已經過去的整點」的天氣（10:45 用 10:00 那筆），不會偷看到未來。"""
    weather = weather.sort_values("time")
    weather["is_rain"] = (weather["precipitation"] >= RAIN_MM).astype(int)
    df = pd.merge_asof(df.sort_values("time"), weather[["time", "temperature", "is_rain"]],
                       on="time", tolerance=pd.Timedelta("59min"))
    missing = df["temperature"].isna()
    if missing.any():
        raise SystemExit(f"weather.csv 缺少 {df.loc[missing, 'time'].min()} ~ {df.loc[missing, 'time'].max()} "
                         "之間的天氣，請先執行 python collect/fetch_weather.py")
    df["is_rain"] = df["is_rain"].astype(int)
    return df


def main() -> None:
    if not WEATHER_CSV.exists():
        raise SystemExit("找不到 data/raw/weather.csv，請先執行 python collect/fetch_weather.py")
    raw = pd.read_csv(RAW_CSV, parse_dates=["fetch_time"])
    status = pd.read_csv(STATUS_CSV, parse_dates=["fetch_time"])
    weather = pd.read_csv(WEATHER_CSV, parse_dates=["time"])
    stations = pd.read_csv(STATIONS_CSV)

    print(f"原始資料 {len(raw):,} 筆")
    df = clean_raw(raw, status, stations)
    print(f"清理後 {len(df):,} 筆")

    df = add_bike_features(df)
    df = add_time_features(df)
    df = add_weather(df, weather)

    df = df.sort_values(["time", "station_id"])
    FEATURES_CSV.parent.mkdir(parents=True, exist_ok=True)
    df[FEATURE_COLUMNS].to_csv(FEATURES_CSV, index=False, encoding="utf-8", lineterminator="\n",
                               date_format="%Y-%m-%d %H:%M:%S")
    print(f"已產生 {FEATURES_CSV.relative_to(ROOT)}（{len(df):,} 列，{df['station_id'].nunique()} 站，"
          f"{df['time'].min()} ~ {df['time'].max()}）")


if __name__ == "__main__":
    main()
