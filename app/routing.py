"""
routing.py — 路線規劃：走到 A 站借車 → 騎到 B 站還車 → 走到目的地（給 app.py 用）

道路來自 data/roads.json（OpenStreetMap）。每種路線都是用 Dijkstra 找「成本」最小的走法：
- 最快   ：成本 = 時間
- 騎小路 ：成本 = 時間 × 道路倍率，大路的倍率很高，所以會寧願繞一點也走巷子
- 少走路 ：走路時間的成本加重
"""

import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components, dijkstra
from scipy.spatial import cKDTree

ROADS_JSON = Path(__file__).resolve().parents[1] / "data" / "roads.json"

WALK_SPEED = 4.5 / 3.6   # 公尺／秒
BIKE_SPEED = 12 / 3.6    # 市區騎 YouBike，含等紅燈的保守估計
HANDLING = 60            # 借車、還車各抓 1 分鐘
MAX_SNAP = 300           # 點離最近的路超過這個距離（公尺）就算超出範圍
CANDIDATES = 8           # 起點、終點各考慮最近的幾站
FORECAST = 30 * 60       # 模型預測的是 30 分鐘後

M_PER_LAT = 110_750
M_PER_LON = 102_500      # 北緯 23 度
STEP = 25                # 太長的直線切成小段，站點才接得準

QUIET_FACTOR = {"tertiary": 1.8, "tertiary_link": 1.8, "unclassified": 1.2}
BIG_FACTOR = 5.0
MAIN_TYPES = ["tertiary", "tertiary_link"]  # 勝利路、大學路這類：不是省道等級，但車也不少

# key, 名稱, 用哪張騎車圖, 走路成本倍率
PROFILES = [("fast", "最快", "fast", 1.0), ("quiet", "騎小路", "quiet", 1.0), ("lesswalk", "少走路", "fast", 2.5)]


def to_xy(lon, lat):
    return np.column_stack([np.atleast_1d(lon) * M_PER_LON, np.atleast_1d(lat) * M_PER_LAT])


class Graph:
    """一張有方向的路網圖（走路、騎車各一張）。"""

    def __init__(self, edges: pd.DataFrame, nodes: np.ndarray):
        # 兩點間有多條路時只留成本最低的（csr_matrix 會把重複的加總，所以要先處理）
        edges = edges.sort_values("cost").drop_duplicates(["u", "v"])
        n = len(nodes)
        self.nodes = nodes
        self.matrix = csr_matrix((edges["cost"], (edges["u"], edges["v"])), shape=(n, n))
        self.info = dict(zip(zip(edges["u"], edges["v"]),
                             zip(edges["length"], edges["time"], edges["big"], edges["push"], edges["name"])))
        # 只接到最大的連通區域，避免接到孤立的小路而找不到路線
        _, label = connected_components(self.matrix, connection="strong")
        self.usable = np.flatnonzero(label == np.bincount(label).argmax())
        self.tree = cKDTree(to_xy(nodes[self.usable, 0], nodes[self.usable, 1]))

    def snap(self, lon, lat):
        """最近的節點與距離（公尺）。"""
        dist, i = self.tree.query(to_xy(lon, lat))
        return self.usable[i], dist

    def path(self, predecessors: np.ndarray, end: int) -> list[int]:
        nodes = [int(end)]
        while predecessors[nodes[-1]] >= 0:
            nodes.append(int(predecessors[nodes[-1]]))
        return nodes[::-1]


class Router:
    def __init__(self, stations: pd.DataFrame):
        ids, rows = {}, []
        for road in json.loads(ROADS_JSON.read_text(encoding="utf-8")):
            line = self._split(road["line"])
            index = [ids.setdefault(tuple(p), len(ids)) for p in line]
            xy = to_xy(*np.array(line).T)
            for u, v, length in zip(index, index[1:], np.hypot(*np.diff(xy, axis=0).T)):
                rows.append((u, v, max(length, 0.01), road["type"], road["name"], road["walk"], road["bike"],
                             road["push"], road["oneway"], road["big"]))
        e = pd.DataFrame(rows, columns=["u", "v", "length", "type", "name", "walk", "bike", "push", "oneway", "big"])
        nodes = np.array(list(ids))
        back = e.rename(columns={"u": "v", "v": "u"}).assign(oneway=-e["oneway"])
        e = pd.concat([e, back], ignore_index=True)  # 每條路兩個方向；oneway = -1 的是逆向

        walk = e[e["walk"] == 1].assign(time=lambda d: d["length"] / WALK_SPEED)
        self.walk = Graph(walk.assign(cost=walk["time"]), nodes)
        bike = e[(e["bike"] == 1) & (e["oneway"] >= 0)]
        bike = bike.assign(time=bike["length"] / np.where(bike["push"] == 1, WALK_SPEED, BIKE_SPEED))
        factor = np.where(bike["big"] == 1, BIG_FACTOR, bike["type"].map(QUIET_FACTOR).fillna(1.0))
        # 畫面上的「大路」包含這兩級，和地圖上金色的路一致
        bike["big"] = ((bike["big"] == 1) | bike["type"].isin(MAIN_TYPES)).astype(int)
        self.bike = {"fast": Graph(bike.assign(cost=bike["time"]), nodes),
                     "quiet": Graph(bike.assign(cost=bike["time"] * factor), nodes)}

        self.station_walk = self.walk.snap(stations["lon"], stations["lat"])
        self.station_bike = self.bike["fast"].snap(stations["lon"], stations["lat"])[0]

    @staticmethod
    def _split(line):
        out = [line[0]]
        for a, b in zip(line, line[1:]):
            n = int(np.hypot((b[0] - a[0]) * M_PER_LON, (b[1] - a[1]) * M_PER_LAT) // STEP) + 1
            out += [[round(a[0] + (b[0] - a[0]) * k / n, 7), round(a[1] + (b[1] - a[1]) * k / n, 7)]
                    for k in range(1, n)] + [b]
        return out

    # ------------------------------------------------------------ 規劃

    def plan(self, a: dict, b: dict, stations: pd.DataFrame) -> dict:
        """a、b 是 {"lat", "lon"}；stations 是 live.snapshot() 的站點表（順序要和建立時一樣）。"""
        (na,), (da,) = self.walk.snap(a["lon"], a["lat"])
        (nb,), (db,) = self.walk.snap(b["lon"], b["lat"])
        if max(da, db) > MAX_SNAP:
            return {"error": "起點或終點超出範圍，目前只支援成大周圍。"}

        cost_a, pred_a = dijkstra(self.walk.matrix, indices=na, return_predecessors=True)
        cost_b, pred_b = dijkstra(self.walk.matrix, indices=nb, return_predecessors=True)  # 走路沒有單行，反過來走一樣
        node, gap = self.station_walk
        walk_a = cost_a[node] + (gap + da) / WALK_SPEED
        walk_b = cost_b[node] + (gap + db) / WALK_SPEED
        direct = float(cost_a[nb] + (da + db) / WALK_SPEED)

        s = stations.reset_index(drop=True)
        rent = self._expected(s["bikes"], s["bikes_30"], walk_a)
        starts = [i for i in np.argsort(walk_a) if s["in_service"][i] and rent[i] >= 1][:CANDIDATES]
        ends = [j for j in np.argsort(walk_b) if s["in_service"][j]][:CANDIDATES * 2]
        if not starts:
            return {"error": "附近的站點目前都沒有車可借。"}

        found = {name: dijkstra(g.matrix, indices=self.station_bike[starts], return_predecessors=True)
                 for name, g in self.bike.items()}
        options, seen = [], {}
        for key, label, graph_name, walk_weight in PROFILES:
            costs, preds = found[graph_name]
            best = None
            for row, i in enumerate(starts):
                for j in ends:
                    ride = costs[row, self.station_bike[j]]
                    arrive = walk_a[i] + ride
                    space = self._expected(s["spaces"][j], s["spaces_30"][j], arrive)
                    if i == j or not np.isfinite(ride) or space < 1:
                        continue
                    # 車或空位快沒了的站，多算 2 分鐘的成本，有得選就避開
                    risk = 120 * (rent[i] < 3) + 120 * (space < 3)
                    score = walk_weight * (walk_a[i] + walk_b[j]) + ride + risk
                    if best is None or score < best[0]:
                        best = (score, row, i, j)
            if best is None:
                continue
            _, row, i, j = best
            path = self.bike[graph_name].path(preds[row], self.station_bike[j])
            same = seen.get((i, j, tuple(path)))
            if same is not None:  # 和前面的路線一模一樣，合併成一張卡片
                same["label"] += f"・{label}"
                continue
            ride = self._describe(self.bike[graph_name], path)
            arrive = walk_a[i] + ride["time"] + HANDLING
            options.append({
                "key": key, "label": label,
                "total_min": self._minutes(walk_a[i] + ride["time"] + walk_b[j] + 2 * HANDLING),
                "walk1": self._walk(a, s.loc[i], self.walk.path(pred_a, node[i]), walk_a[i]),
                "ride": {"m": round(ride["length"]), "min": self._minutes(ride["time"]), "big_m": round(ride["big"]),
                         "push_m": round(ride["push"]), "roads": ride["roads"],
                         "line": self._line(s.loc[i], path, s.loc[j])},
                "walk2": self._walk(s.loc[j], b, self.walk.path(pred_b, node[j])[::-1], walk_b[j]),
                "start": {"id": s["station_id"][i], "name": s["station_name"][i], "expected": round(float(rent[i]))},
                "end": {"id": s["station_id"][j], "name": s["station_name"][j],
                        "expected": round(float(self._expected(s["spaces"][j], s["spaces_30"][j], arrive)))},
            })
            seen[(i, j, tuple(path))] = options[-1]
        if not options:
            return {"error": "找不到合適的路線：目的地附近可能沒有空位可以還車。"}
        # 「最快」會避開快沒車或快沒位的站，所以可能比別條慢，這時就不能叫最快
        first = options[0]
        if first["key"] == "fast" and first["total_min"] > min(o["total_min"] for o in options):
            first["label"] = first["label"].replace("最快", "較有把握")
        return {"options": options, "direct_walk": {"min": self._minutes(direct), "m": round(direct * WALK_SPEED)}}

    @staticmethod
    def _expected(now, later, seconds):
        """到達時大約剩幾台：在「現在」與「30 分鐘後的預測」之間按時間比例估計。"""
        return now + (later - now) * np.minimum(np.asarray(seconds) / FORECAST, 1)

    @staticmethod
    def _minutes(seconds) -> int:
        return max(1, round(float(seconds) / 60))

    def _line(self, first, path, last) -> list:
        return [[float(first["lon"]), float(first["lat"])], *self.walk.nodes[path].tolist(),
                [float(last["lon"]), float(last["lat"])]]

    def _walk(self, first, last, path, seconds) -> dict:
        return {"m": round(float(seconds) * WALK_SPEED), "min": self._minutes(seconds),
                "line": self._line(first, path, last)}

    @staticmethod
    def _describe(graph: Graph, path: list[int]) -> dict:
        out = {"length": 0.0, "time": 0.0, "big": 0.0, "push": 0.0}
        names = {}
        for edge in zip(path, path[1:]):
            length, time, big, push, name = graph.info[edge]
            out["length"] += length
            out["time"] += time
            out["big"] += length * big
            out["push"] += length * push
            if name:
                names[name] = names.get(name, 0) + length
        top = sorted(names, key=names.get, reverse=True)[:3]
        out["roads"] = [n for n in names if n in top]  # 照經過的順序
        return out
