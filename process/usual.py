"""
usual.py — 算出每一站「平常一天」的車數，給網站畫走勢圖

輸入：
    data/raw/youbike_raw.csv     fetch_time, station_id, available_bikes, available_spaces
    data/raw/station_status.csv  fetch_time, station_id, in_service, source
    data/stations.csv            station_id, station_name, lat, lon, capacity

輸出：
    app/map_component/usual.json
        from, to：資料的第一天和最後一天
        stations：{站點代碼: {"weekday": {"bikes": [48 個], "spaces": [48 個]}, "weekend": 同左}}
        48 個數字依序是 00:00、00:30 … 23:30 開始的半小時平均

執行方式（在專案根目錄）：
    python process/usual.py
"""

import json

import pandas as pd

from clean import RAW_CSV, ROOT, STATIONS_CSV, STATUS_CSV, clean_raw

USUAL_JSON = ROOT / "app" / "map_component" / "usual.json"
SLOTS = 48  # 一天切成 48 個半小時


def main() -> None:
    raw = pd.read_csv(RAW_CSV, parse_dates=["fetch_time"])
    status = pd.read_csv(STATUS_CSV, parse_dates=["fetch_time"])
    # 清理規則和訓練模型時相同；clean_raw 只留車數，空位再從原始資料對回來
    df = clean_raw(raw, status, pd.read_csv(STATIONS_CSV))
    spaces = raw.assign(time=raw["fetch_time"].dt.floor("15min")).sort_values("fetch_time")
    spaces = spaces.drop_duplicates(["station_id", "time"])[["station_id", "time", "available_spaces"]]
    df = df.merge(spaces, on=["station_id", "time"]).rename(columns={"available_spaces": "spaces"})

    df["slot"] = df["time"].dt.hour * 2 + df["time"].dt.minute // 30
    df["day"] = (df["time"].dt.weekday >= 5).map({True: "weekend", False: "weekday"})
    mean = df.groupby(["station_id", "day", "slot"])[["bikes", "spaces"]].mean().round(1)

    stations: dict = {}
    for (station, day), part in mean.groupby(level=["station_id", "day"]):
        part = part.droplevel(["station_id", "day"])
        if len(part) == SLOTS:  # 有缺時段就不畫，免得線看起來是連續的
            stations.setdefault(station, {})[day] = {c: part[c].tolist() for c in ("bikes", "spaces")}

    first, last = df["time"].min(), df["time"].max()
    USUAL_JSON.write_text(json.dumps({"from": f"{first:%m/%d}", "to": f"{last:%m/%d}", "stations": stations},
                                     separators=(",", ":")), encoding="utf-8")
    print(f"已產生 {USUAL_JSON.relative_to(ROOT)}（{len(stations)} 站，{first} ~ {last}）")


if __name__ == "__main__":
    main()
