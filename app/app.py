"""
app.py — 成大周圍 YouBike 地圖：即時車數、30 分鐘後預測、路線規劃

輸入：
    data/stations.csv                    站點
    data/roads.json                      道路（collect/fetch_map_data.py）
    app/map_component/places.json        可以搜尋的地點（collect/fetch_map_data.py）
    models/model.joblib                  模型（model/train.py）
    results/metrics.csv                  模型誤差（model/train.py）
    YouBike 官方 API、Open-Meteo         即時車數與天氣

執行方式（在專案根目錄）：
    streamlit run app/app.py

畫面都在 app/map_component/index.html；這支程式負責算資料，把結果傳給地圖。
"""

from pathlib import Path

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

import live
from routing import Router

ROOT = Path(__file__).resolve().parents[1]

st.set_page_config(page_title="成大 YouBike 預報", page_icon="🚲", layout="wide")
# 讓地圖元件佔滿整個畫面
st.markdown("""<style>
  header, footer, [data-testid="stToolbar"], [data-testid="stStatusWidget"] {display: none !important}
  .stApp {background: #15181b}
  [data-testid="stMain"] {overflow: hidden}
  iframe {position: fixed; inset: 0; width: 100vw !important; height: 100dvh !important; z-index: 10}
</style>""", unsafe_allow_html=True)

missing = [p for p in ("models/model.joblib", "data/roads.json", "data/stations.csv", "results/metrics.csv")
           if not (ROOT / p).exists()]
if missing:
    st.warning(f"缺少檔案：{'、'.join(missing)}。請先執行 model/train.py 和 collect/fetch_map_data.py。")
    st.stop()

bike_map = components.declare_component("bike_map", path=str(Path(__file__).parent / "map_component"))


@st.cache_resource(show_spinner="載入模型與路網…")
def load():
    stations = live.load_stations()
    return stations, live.load_model(), Router(stations)


@st.cache_data(ttl=60, show_spinner=False)  # 所有使用者共用，最多每分鐘抓一次
def get_snapshot() -> dict:
    stations, model, _ = load()
    return live.snapshot(model, stations)


stations, _, router = load()
snap = get_snapshot()
table = snap["stations"]

# 地圖上次傳回來的要求：{"id", "from": {lat, lon}, "to": {lat, lon}}
request = st.session_state.get("map") or {}
route = None
if request.get("from") and request.get("to"):
    route = {"id": request["id"], **router.plan(request["from"], request["to"], table)}

mae = pd.read_csv(ROOT / "results" / "metrics.csv").set_index("model_name")["mae"]
bike_map(
    stations=table.rename(columns={"station_id": "id", "station_name": "name"}).round(
        {"bikes_30": 1, "spaces_30": 1}).to_dict("records"),
    time=snap["time"], is_live=snap["is_live"], route=route,
    mae=float(mae["gradient_boosting_history"]), key="map",
)
