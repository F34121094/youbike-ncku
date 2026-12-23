"""
fetch_map_data.py — 從 OpenStreetMap 抓成大周圍的道路與地點（給網站的路線規劃用）

資料來源：OpenStreetMap（透過 Overpass API，免費、不需要金鑰）
授權：ODbL，網站與報告必須標示「© OpenStreetMap contributors」

輸出：
    data/roads.json    每條路一筆：type（道路等級）、name、walk / bike（能不能走 / 騎）、
                       oneway（騎車的單行方向：0 雙向、1 順向、-1 逆向）、big（是不是大路）、line（座標）
    app/map_component/places.json   可以搜尋的地點：name, lat, lon

執行方式（在專案根目錄；道路很少變動，抓一次就好）：
    python collect/fetch_map_data.py
"""

import json
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
ROADS_JSON = ROOT / "data" / "roads.json"
PLACES_JSON = ROOT / "app" / "map_component" / "places.json"  # 瀏覽器直接讀取，所以放在網頁資料夾

OVERPASS_URL = "https://overpass-api.de/api/interpreter"
BBOX = "22.970,120.190,23.024,120.248"  # 南、西、北、東：站點範圍再往外約 1 公里

ROAD_TYPES = ["primary", "secondary", "tertiary", "unclassified", "residential", "living_street", "service",
              "pedestrian", "cycleway", "footway", "path", "track", "steps", "trunk",
              "primary_link", "secondary_link", "tertiary_link", "trunk_link"]
BIG_TYPES = {"trunk", "primary", "secondary", "trunk_link", "primary_link", "secondary_link"}
FOOT_ONLY = {"footway", "pedestrian", "path"}


def overpass(query: str) -> list[dict]:
    resp = requests.post(OVERPASS_URL, data={"data": f"[out:json][timeout:120];{query}"}, timeout=150,
                         headers={"User-Agent": "student-bike-map/1.0"})
    resp.raise_for_status()
    return resp.json()["elements"]


def lane_count(tags: dict) -> int:
    lanes = tags.get("lanes", "")
    return int(lanes) if lanes.isdigit() else 0


def to_road(way: dict) -> dict | None:
    tags = way["tags"]
    kind = tags["highway"]
    private = tags.get("access") in {"no", "private"}
    walk = tags.get("foot") != "no" and (not private or tags.get("foot") in {"yes", "designated"})
    bike_ok = tags.get("bicycle") in {"yes", "designated", "permissive"}
    # 人行道沒有標示可以騎車時，只能牽車（在 routing.py 用走路速度計算）
    push = kind in FOOT_ONLY and not bike_ok
    bike = kind != "steps" and (not private or bike_ok) and (tags.get("bicycle") != "no" or push)
    if not walk and not bike:
        return None
    oneway = {"yes": 1, "1": 1, "true": 1, "-1": -1}.get(tags.get("oneway"), 0)
    if tags.get("junction") == "roundabout" and oneway == 0:
        oneway = 1
    if tags.get("oneway:bicycle") == "no" or push:
        oneway = 0
    return {
        "type": kind, "name": tags.get("name", ""),
        "walk": int(walk), "bike": int(bike), "push": int(push), "oneway": oneway,
        "big": int(kind in BIG_TYPES or lane_count(tags) >= 4),
        "line": [[p["lon"], p["lat"]] for p in way["geometry"]],
    }


def write_json(path: Path, data: list) -> None:
    # 一筆一行，git 比較好看出差異
    text = "[\n" + ",\n".join(json.dumps(x, ensure_ascii=False, separators=(",", ":")) for x in data) + "\n]\n"
    path.write_text(text, encoding="utf-8", newline="\n")
    print(f"已產生 {path.relative_to(ROOT)}（{len(data):,} 筆，{path.stat().st_size / 1e6:.1f} MB）")


def main() -> None:
    ways = overpass(f'way["highway"~"^({"|".join(ROAD_TYPES)})$"]({BBOX});out tags geom;')
    write_json(ROADS_JSON, [r for r in map(to_road, ways) if r])

    kinds = ["amenity", "building", "tourism", "leisure", "railway", "shop", "office", "historic"]
    query = "".join(f'nwr["name"]["{k}"]({BBOX});' for k in kinds)
    places = {}
    for item in overpass(f"({query});out tags center;"):
        center = item.get("center", item)
        name = item["tags"].get("name:zh") or item["tags"]["name"]
        if item["tags"].get("amenity") == "bicycle_rental" or "lat" not in center:
            continue
        places.setdefault(name, {"name": name, "lat": round(center["lat"], 6), "lon": round(center["lon"], 6)})
    write_json(PLACES_JSON, sorted(places.values(), key=lambda p: p["name"]))


if __name__ == "__main__":
    main()
