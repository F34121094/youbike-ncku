"""
bike_model.py — 「30 分鐘後可借車數」的預測模型（train.py 訓練它，app.py 載入它）

做法：
1. 不直接預測車數，而是預測「30 分鐘內會增減幾台」，再加回現在的車數。
2. 模型自己記住每一站的「歷史規律」：在一天中的這個時段，這站平常有幾台車、
   接下來 30 分鐘平常會增減多少（平日 / 週末分開，同一個星期幾的權重較高）。
3. 用梯度提升樹（HistGradientBoosting）直接最小化平均絕對誤差（MAE）。

歷史規律都包在模型裡，所以使用時只要給 INPUT_COLS 這些欄位就好（全部都在 features.csv 裡）。
"""

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

# 模型的輸入欄位（app.py 也用同一份）
INPUT_COLS = [
    "station_id", "time",
    "bikes_now", "bikes_15min_ago", "bikes_30min_ago",
    "hour", "weekday", "is_weekend", "temperature", "is_rain", "capacity",
]
SLOTS = 96  # 一天有 96 個 15 分鐘時段


def _slot(time: pd.Series) -> pd.Series:
    return time.dt.hour * 4 + time.dt.minute // 15


def _smooth(x: np.ndarray) -> np.ndarray:
    """把前後 30 分鐘的時段也加權算進來，讓規律不會被單一天的雜訊影響。"""
    return (x + 0.6 * (np.roll(x, 1, -1) + np.roll(x, -1, -1))
            + 0.2 * (np.roll(x, 2, -1) + np.roll(x, -2, -1)))


class BikeModel:
    def __init__(self):
        self.regressor = HistGradientBoostingRegressor(
            loss="absolute_error", max_iter=800, learning_rate=0.05, max_leaf_nodes=63,
            min_samples_leaf=50, l2_regularization=5, max_features=0.5,
            categorical_features=["station_code"], random_state=0,
        )

    def fit(self, X: pd.DataFrame, y: pd.Series) -> "BikeModel":
        change = np.asarray(y) - X["bikes_now"].to_numpy()
        self._remember_history(X, change)
        self.regressor.fit(self._features(X), change)
        return self

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        """回傳 30 分鐘後的可借車數（小數，限制在 0 ~ capacity）。"""
        now = X["bikes_now"].to_numpy()
        return np.clip(now + self.regressor.predict(self._features(X)), 0, X["capacity"].to_numpy())

    # ------------------------------------------------------------ 歷史規律

    def _remember_history(self, X: pd.DataFrame, change: np.ndarray) -> None:
        """存成 [日期, 站, 時段] 的表格，沒有資料的格子是 NaN。"""
        day = X["time"].dt.normalize()
        self.days = pd.DatetimeIndex(sorted(day.unique()))
        self.stations = pd.Index(sorted(X["station_id"].unique()))
        where = (self.days.get_indexer(day), self.stations.get_indexer(X["station_id"]), _slot(X["time"]))
        shape = (len(self.days), len(self.stations), SLOTS)
        self.change, self.level = np.full(shape, np.nan), np.full(shape, np.nan)
        self.change[where] = change
        self.level[where] = X["bikes_now"]

    def _average(self, table: np.ndarray, day_weights: np.ndarray, smooth: bool = False) -> np.ndarray:
        """各站各時段跨日期的加權平均，回傳 [站, 時段]。"""
        w = day_weights[:, None, None]
        total, count = (np.nan_to_num(table) * w).sum(0), (~np.isnan(table) * w).sum(0)
        if smooth:
            total, count = _smooth(total), _smooth(count)
        return np.where(count > 0, total / np.where(count > 0, count, 1), np.nan)

    def _history_features(self, X: pd.DataFrame) -> pd.DataFrame:
        cols = ["change_avg", "change_avg_wd", "change_avg_wd_smooth", "change_size",
                "level_avg", "level_avg_wd", "change_same_weekday", "change_avg_smooth"]
        out = np.full((len(X), len(cols)), np.nan)
        station = self.stations.get_indexer(X["station_id"])
        slot = _slot(X["time"]).to_numpy()
        day = X["time"].dt.normalize().reset_index(drop=True)
        for d, rows in day.groupby(day).indices.items():
            d = pd.Timestamp(d)
            rows = rows[station[rows] >= 0]  # 沒看過的站沒有歷史規律，留 NaN
            # 一定要排除「當天」：否則訓練時等於偷看答案
            other = self.days != d
            same_type = other & ((self.days.weekday >= 5) == (d.weekday() >= 5))
            same_wd = other & (self.days.weekday == d.weekday())
            by_type = same_type.astype(float)
            by_wd = by_type + 3 * same_wd  # 同一個星期幾的權重較高（課表每週固定）
            tables = [
                self._average(self.change, by_type),
                self._average(self.change, by_wd),
                self._average(self.change, by_wd, smooth=True),
                self._average(np.abs(self.change), by_type, smooth=True),
                self._average(self.level, by_type),
                self._average(self.level, by_wd),
                self._average(self.change, same_wd.astype(float)),
                self._average(self.change, by_type, smooth=True),
            ]
            for j, table in enumerate(tables):
                out[rows, j] = table[station[rows], slot[rows]]
        return pd.DataFrame(out, columns=cols, index=X.index)

    # ------------------------------------------------------------ 全部特徵

    def _features(self, X: pd.DataFrame) -> pd.DataFrame:
        F = X[INPUT_COLS[2:]].copy()
        now = X["bikes_now"]
        F["change_15min"] = now - X["bikes_15min_ago"]
        F["change_30min"] = now - X["bikes_30min_ago"]
        F["slot"] = _slot(X["time"])
        F["fill_ratio"] = now / X["capacity"]
        F["free_spaces"] = X["capacity"] - now
        code = pd.Series(self.stations.get_indexer(X["station_id"]), index=X.index)
        F["station_code"] = code.where(code >= 0)
        F = F.join(self._history_features(X))
        F["gap"] = F["level_avg"] - now        # 現在比平常少幾台（正 = 偏少）
        F["gap_wd"] = F["level_avg_wd"] - now
        return F
