# app/ — Streamlit 網站

## 功能
- **立體地圖**：成大周圍所有站點，可以切換「可借車／可還位」和「現在／30 分鐘後」。
- **點站點**：現在的車數、空位，以及 30 分鐘後的預測；可能缺車或沒空位時會提醒。
- **路線規劃**：選起點和目的地（搜尋、點地圖或用自己的位置），列出「走到哪站借車 → 騎到哪站還車 → 走到目的地」的距離與時間。
  - **最快**、**騎小路**（盡量避開大路）、**少走路** 三種，結果一樣時合併成一張。
  - 會用預測估計「走到的時候」還有沒有車、有沒有空位，避開快沒車的站。

## 檔案
| 檔案 | 做什麼 |
|---|---|
| `app.py` | 主程式：組合資料，傳給地圖 |
| `live.py` | YouBike 官方即時車數、Open-Meteo 天氣、模型預測 |
| `routing.py` | 路線規劃（OpenStreetMap 道路 + Dijkstra） |
| `map_component/index.html` | 整個畫面（MapLibre 地圖） |
| `map_component/places.json` | 可以搜尋的地點（`collect/fetch_map_data.py` 產生） |

輸入檔：`data/stations.csv`、`data/roads.json`、`models/model.joblib`、`results/metrics.csv`。

## 執行
```bash
streamlit run app/app.py
```
打開 http://localhost:8501 。需要網路（底圖、即時車數）。

## 限制
- 即時車數用 YouBike 官方 API，不花 TDX 點數，每分鐘最多抓一次。**官方可能擋雲端主機（403）**，部署後要確認；被擋時會改用收集到的最後一批資料，並在標題下方顯示資料時間。
- 只能預測 30 分鐘後；路線卡片上「到的時候」的數量，是在現在與 30 分鐘後之間按比例估計。
- 時間是估計值：走路時速 4.5 公里、騎車 12 公里、借還車各 1 分鐘，沒有計算實際紅綠燈。
- 「大路」依 OpenStreetMap 的道路等級與車道數判斷，不是實際車流或事故資料，不代表小路一定安全。
- 建築高度來自 OpenStreetMap，沒有標高度的建築是預設值。
- 只支援成大周圍（`fetch_map_data.py` 的 `BBOX` 範圍）。
