"""
fetch_weather.py — 抓成大附近每小時的氣溫與降雨量（給 process/clean.py 用）

資料來源：Open-Meteo（https://open-meteo.com/，免費、不需要金鑰、不花 TDX 點數）
    注意：這是氣象「模型」算出來的格點資料，不是氣象站的實際觀測值。

輸入：
    data/raw/youbike_raw.csv   只用來決定要抓哪一段日期（第一筆 ~ 最後一筆 fetch_time）

輸出：
    data/raw/weather.csv       time, temperature, precipitation（每小時一列，每次執行整份重寫）
        time           台灣時間整點（YYYY-MM-DD HH:MM:SS）
        temperature    該整點的氣溫（攝氏）
        precipitation  「前一個小時」的累積雨量（mm），例如 10:00 那列是 09:00~10:00 的雨量

執行方式（在專案根目錄）：
    python collect/fetch_weather.py

youbike_raw.csv 有新資料時，先重跑這支、再跑 clean.py。
"""

from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
RAW_CSV = ROOT / "data" / "raw" / "youbike_raw.csv"
WEATHER_CSV = ROOT / "data" / "raw" / "weather.csv"

# 用 forecast API 而不是 archive API：archive 的最近幾天會延遲，forecast 可以一路抓到今天，
# 而且網站之後要抓「現在的天氣」也是用同一個來源。限制：最多只能往回抓約 3 個月。
API_URL = "https://api.open-meteo.com/v1/forecast"
NCKU_LAT, NCKU_LON = 22.997, 120.219


def fetch_weather(start_date: str, end_date: str) -> pd.DataFrame:
    """抓 start_date ~ end_date（YYYY-MM-DD，含頭尾）每小時的天氣。"""
    resp = requests.get(API_URL, timeout=30, params={
        "latitude": NCKU_LAT,
        "longitude": NCKU_LON,
        "start_date": start_date,
        "end_date": end_date,
        "hourly": "temperature_2m,precipitation",
        "timezone": "Asia/Taipei",
    })
    resp.raise_for_status()
    hourly = resp.json()["hourly"]
    return pd.DataFrame({
        "time": pd.to_datetime(hourly["time"]),
        "temperature": hourly["temperature_2m"],
        "precipitation": hourly["precipitation"],
    })


def main() -> None:
    fetch_time = pd.read_csv(RAW_CSV, usecols=["fetch_time"], parse_dates=["fetch_time"])["fetch_time"]
    first, last = fetch_time.min(), fetch_time.max()

    weather = fetch_weather(f"{first:%Y-%m-%d}", f"{last:%Y-%m-%d}")
    # 最後一天會包含還沒到的時間（那是預報，不是已發生的天氣），去掉
    weather = weather[weather["time"] <= last]
    if weather.isna().any().any():
        raise SystemExit("天氣資料有空值，這次不寫入，請稍後再試：\n"
                         f"{weather[weather.isna().any(axis=1)]}")

    weather.to_csv(WEATHER_CSV, index=False, encoding="utf-8", lineterminator="\n",
                   date_format="%Y-%m-%d %H:%M:%S")
    print(f"已產生 {WEATHER_CSV.relative_to(ROOT)}（{len(weather)} 小時，"
          f"{weather['time'].min()} ~ {weather['time'].max()}）")
    print(f"氣溫 {weather['temperature'].min()} ~ {weather['temperature'].max()} 度，"
          f"有雨的小時數 {(weather['precipitation'] > 0).sum()}")


if __name__ == "__main__":
    main()
