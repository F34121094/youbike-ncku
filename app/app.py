"""
app.py — 「有 bike」成大周圍 YouBike 地圖：即時車數、30 分鐘後預測、路線規劃

輸入：
    data/stations.csv                    站點
    data/roads.json                      道路（collect/fetch_map_data.py）
    app/map_component/places.json        可以搜尋的地點（collect/fetch_map_data.py）
    app/map_component/usual.json         各站平常一天的車數（process/usual.py）
    models/model.joblib                  模型（model/train.py）
    results/metrics.csv                  模型誤差（model/train.py）
    YouBike 官方 API、Open-Meteo         即時車數與天氣

執行方式（在專案根目錄）：
    streamlit run app/app.py

畫面都在 app/map_component/index.html；這支程式負責算資料，把結果傳給地圖。
"""

import time as clock
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

ROOT = Path(__file__).resolve().parents[1]

st.set_page_config(page_title="有 bike", page_icon=str(Path(__file__).parent / "icon.png"), layout="wide")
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


@st.cache_resource(show_spinner=False)
def load():
    # 這些套件載入要好幾秒，等載入畫面出現後才 import
    import importlib
    import live
    importlib.reload(live)  # 雲端更新程式後不會重開，不重新載入的話會一直用舊的 live.py
    from routing import Router
    stations = live.load_stations()
    return stations, live.load_model(), Router(stations)


@st.cache_data(ttl=60, show_spinner=False)  # 所有使用者共用，最多每分鐘抓一次
def get_snapshot() -> dict:
    import live
    stations, model, _ = load()
    # checked：這次是什麼時候抓的，地圖用它判斷畫面是不是停在舊資料
    return {**live.snapshot(model, stations), "checked": clock.time()}


@st.cache_data(show_spinner=False)
def load_mae() -> float:
    import pandas as pd
    metrics = pd.read_csv(ROOT / "results" / "metrics.csv").set_index("model_name")
    return float(metrics.loc["gradient_boosting_history", "mae"])


# 剛打開網頁時，先送出地圖元件（它會顯示載入畫面，並同時開始載入底圖），
# 再載入模型、路網、即時車數，好了之後重跑一次把資料傳過去
if "ready" not in st.session_state:
    bike_map(loading=True, key="map")
    load()
    get_snapshot()
    st.session_state["ready"] = True
    st.rerun()

stations, _, router = load()
snap = get_snapshot()
table = snap["stations"]

# 地圖上次傳回來的要求：{"id", "from": {lat, lon}, "to": {lat, lon}}
request = st.session_state.get("map") or {}
route = None
if request.get("from") and request.get("to"):
    route = {"id": request["id"], **router.plan(request["from"], request["to"], table)}

bike_map(
    stations=table.rename(columns={"station_id": "id", "station_name": "name"}).round(
        {"bikes_30": 1, "spaces_30": 1}).to_dict("records"),
    time=snap["time"], is_live=snap["is_live"], weather=snap.get("weather"), route=route,
    checked=snap["checked"], mae=load_mae(), key="map",
)
