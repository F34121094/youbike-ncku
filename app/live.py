"""live.py — 抓即時車數與天氣，並用模型預測 30 分鐘後的車數（給 app.py 用）"""

import os
import sys
import time as clock
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import requests
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "model"))    # joblib 讀模型時需要 bike_model.py
sys.path.insert(0, str(ROOT / "collect"))
from bike_model import INPUT_COLS  # noqa: E402
from fetch_weather import fetch_weather  # noqa: E402

OFFICIAL_URL = "https://apis.youbike.com.tw/json/station-yb2.json"  # 免金鑰、不花 TDX 點數
TDX_TOKEN_URL = "https://tdx.transportdata.tw/auth/realms/TDXConnect/protocol/openid-connect/token"
TDX_URL = "https://tdx.transportdata.tw/api/basic/v2/Bike/Availability/City/Tainan"
TDX_EVERY = pd.Timedelta(minutes=3)  # TDX 有點數限制，最多每 3 分鐘抓一次
RAIN_MM = 0.1  # 和 process/clean.py 一樣
_last_live = None  # 上一次成功抓到的即時資料 (車數, 時間)，網站重新啟動就會清空
_tdx_tried = None  # 上一次抓 TDX 的時間，失敗也算


def load_model():
    return joblib.load(ROOT / "models" / "model.joblib")


def load_stations() -> pd.DataFrame:
    df = pd.read_csv(ROOT / "data" / "stations.csv")
    df["station_name"] = df["station_name"].str.removeprefix("YouBike2.0_")
    return df


def now_taipei() -> pd.Timestamp:
    return pd.Timestamp.now(tz="Asia/Taipei").tz_localize(None)


def fetch_official() -> pd.DataFrame:
    """YouBike 官方即時資料。官方的 available_spaces 是「可借車數」、empty_spaces 是「可還空位」。"""
    try:
        resp = requests.get(OFFICIAL_URL, timeout=20)
    except (requests.ConnectionError, requests.Timeout):  # 官方偶爾會切斷連線，隔 1 秒再試一次就好
        clock.sleep(1)
        resp = requests.get(OFFICIAL_URL, timeout=20)
    resp.raise_for_status()
    return pd.DataFrame([
        {"station_id": "TNN" + s["station_no"], "bikes": s["available_spaces"],
         "spaces": s["empty_spaces"], "in_service": s["status"] == 1}
        for s in resp.json()
    ])


def fetch_tdx(station_ids: list[str]) -> pd.DataFrame:
    """備援：官方擋雲端主機時改用 TDX。金鑰在本機放 .env，在 Streamlit Cloud 放 Secrets；沒設定就不能用。"""
    load_dotenv(ROOT / ".env")
    token = requests.post(TDX_TOKEN_URL, timeout=20, data={
        "grant_type": "client_credentials",
        "client_id": os.environ["TDX_CLIENT_ID"], "client_secret": os.environ["TDX_CLIENT_SECRET"]})
    token.raise_for_status()
    resp = requests.get(TDX_URL, timeout=20, headers={"authorization": f"Bearer {token.json()['access_token']}"}, params={
        "$filter": " or ".join(f"StationUID eq '{s}'" for s in station_ids),  # 只要成大周圍的站，省點數
        "$select": "StationUID,AvailableRentBikes,AvailableReturnBikes,ServiceStatus", "$format": "JSON"})
    resp.raise_for_status()
    if not resp.json():
        raise ValueError("TDX 回傳空資料")
    return pd.DataFrame([
        {"station_id": s["StationUID"], "bikes": s["AvailableRentBikes"],
         "spaces": s["AvailableReturnBikes"], "in_service": s["ServiceStatus"] == 1}
        for s in resp.json()
    ])


def fetch_live(station_ids: list[str], now: pd.Timestamp) -> tuple[pd.DataFrame, pd.Timestamp]:
    """先抓官方；抓不到時，3 分鐘內抓過的還算新就繼續用，否則改抓 TDX。"""
    global _last_live, _tdx_tried
    try:
        _last_live = fetch_official(), now
    except (requests.RequestException, ValueError, KeyError) as e:
        print(f"官方資料抓不到，改用備援：{type(e).__name__}", flush=True)  # 看得到在 Streamlit Cloud 的 log
        if not _last_live or now - _last_live[1] >= TDX_EVERY:
            if _tdx_tried and now - _tdx_tried < TDX_EVERY:  # 點數用完時才不會一直重試
                raise ValueError("TDX 剛試過，3 分鐘後再試") from e
            _tdx_tried = now
            _last_live = fetch_tdx(station_ids), now
    return _last_live


def backup() -> tuple[pd.DataFrame, pd.Timestamp]:
    """官方和 TDX 都連不上時，從「上次成功的即時資料」和「收集資料的最後一批」選比較新的。"""
    collected = last_collected()
    return _last_live if _last_live and _last_live[1] > collected[1] else collected


def last_collected() -> tuple[pd.DataFrame, pd.Timestamp]:
    """收集資料裡最後一批（不是即時的，網頁會標示時間）。"""
    raw = pd.read_csv(ROOT / "data" / "raw" / "youbike_raw.csv", parse_dates=["fetch_time"])
    time = raw["fetch_time"].max()
    raw = raw[raw["fetch_time"] == time].rename(columns={"available_bikes": "bikes", "available_spaces": "spaces"})
    raw["in_service"] = (raw["bikes"] + raw["spaces"]) > 0
    return raw[["station_id", "bikes", "spaces", "in_service"]], time


def current_weather(time: pd.Timestamp) -> tuple[float, int]:
    """最近一個已經過去的整點的 (氣溫, 是否下雨)，和訓練時的定義相同。"""
    day = f"{time:%Y-%m-%d}"
    w = fetch_weather(day, day)
    row = w[w["time"] <= time].iloc[-1]
    return float(row["temperature"]), int(row["precipitation"] >= RAIN_MM)


def predict(model, live: pd.DataFrame, time: pd.Timestamp, temperature: float, is_rain: int) -> np.ndarray:
    X = live.assign(
        time=time,
        bikes_now=live["bikes"],
        # 網頁沒有 15 / 30 分鐘前的紀錄，用現在的車數代替。
        # 在測試集上這樣做的 MAE 幾乎不變（1.441 → 1.442）
        bikes_15min_ago=live["bikes"], bikes_30min_ago=live["bikes"],
        hour=time.hour, weekday=time.weekday(), is_weekend=int(time.weekday() >= 5),
        temperature=temperature, is_rain=is_rain,
    )
    return model.predict(X[INPUT_COLS])


def snapshot(model, stations: pd.DataFrame) -> dict:
    """目前所有站的狀態與預測。"""
    is_live = True
    try:
        status, time = fetch_live(list(stations["station_id"]), now_taipei())
    except (requests.RequestException, ValueError, KeyError) as e:
        print(f"TDX 也抓不到：{type(e).__name__} {e if isinstance(e, KeyError) else ''}", flush=True)
        status, time = backup()
        is_live = False
    try:
        temperature, is_rain = current_weather(time)
    except (requests.RequestException, ValueError, KeyError, IndexError):
        temperature, is_rain = np.nan, 0  # 模型可以接受氣溫是空值
    weather = None if np.isnan(temperature) else {"temperature": round(temperature), "rain": bool(is_rain)}

    df = stations.merge(status, on="station_id", how="left")
    df["in_service"] = df["in_service"].eq(True) & df["bikes"].notna()
    df[["bikes", "spaces"]] = df[["bikes", "spaces"]].fillna(0).astype(int)
    total = df["bikes"] + df["spaces"]
    df["bikes_30"] = np.minimum(predict(model, df, time, temperature, is_rain), total)
    df["spaces_30"] = total - df["bikes_30"]
    return {"time": f"{time:%Y-%m-%d %H:%M}", "is_live": is_live, "weather": weather, "stations": df}
