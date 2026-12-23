"""
make_charts.py — 產生報告用的圖表

輸入：
    data/processed/features.csv、data/stations.csv、data/roads.json
    results/metrics.csv、results/predictions.csv

輸出：
    report/charts/*.png

執行方式（在專案根目錄）：
    python report/make_charts.py
"""

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.patheffects as patheffects
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib import font_manager
from matplotlib.collections import LineCollection
from matplotlib.colors import LinearSegmentedColormap, LogNorm
from matplotlib.ticker import FuncFormatter

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "report" / "charts"

INK, MUTED, GRID = "#191919", "#666666", "#e6e6e6"
MODEL, BASELINE = "#257de0", "#a3a8ad"      # 我們的模型、對照組
WEEKDAY, WEEKEND = "#00b894", "#f47230"     # 平日、週末
BLUES = LinearSegmentedColormap.from_list("blues", ["#cfe2f8", "#257de0", "#0b2f5c"])

# 中文字型：用電腦裡找得到的第一種（Windows、Mac、Linux）；細體會太淡，不用
font_manager.fontManager.ttflist = [f for f in font_manager.fontManager.ttflist if not f.fname.endswith("msjhl.ttc")]
FONTS = ["Microsoft JhengHei", "PingFang TC", "Noto Sans CJK TC"]
installed = {f.name for f in font_manager.fontManager.ttflist}

plt.rcParams.update({
    "font.family": [f for f in FONTS if f in installed] or FONTS, "font.size": 11,
    "text.color": INK, "axes.labelcolor": MUTED, "axes.edgecolor": "#c4c4c4",
    "xtick.color": MUTED, "ytick.color": MUTED, "xtick.major.size": 0, "ytick.major.size": 0, "xtick.major.pad": 7,
    "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False,
    "axes.grid": True, "axes.grid.axis": "y", "grid.color": GRID, "grid.linewidth": 0.8, "axes.axisbelow": True,
    "lines.linewidth": 2, "lines.solid_capstyle": "round", "legend.frameon": False,
    "axes.unicode_minus": False, "savefig.dpi": 200, "savefig.facecolor": "white",
})


def heading(fig, title: str, subtitle: str, top: float) -> None:
    """標題寫結論，副標寫圖的內容；top 是圖區上緣的位置。"""
    height = fig.get_figheight()
    fig.text(0.02, 1 - 0.18 / height, title, fontsize=15, fontweight="bold", va="top")
    fig.text(0.02, 1 - 0.55 / height, subtitle, fontsize=10.5, color=MUTED, va="top")
    fig.subplots_adjust(top=top)


def save(fig, name: str) -> None:
    fig.savefig(OUT / f"{name}.png")
    plt.close(fig)
    print(f"已產生 report/charts/{name}.png")


def hour_axis(ax) -> None:
    ax.set_xlim(0, 24)
    ax.set_xticks(range(0, 25, 4), [f"{h}:00" for h in range(0, 25, 4)])


def load():
    stations = pd.read_csv(ROOT / "data" / "stations.csv")
    stations["name"] = stations["station_name"].str.replace("YouBike2.0_", "", regex=False)
    features = pd.read_csv(ROOT / "data" / "processed" / "features.csv", parse_dates=["time"])
    features["hour_of_day"] = features["time"].dt.hour + features["time"].dt.minute / 60
    features["change"] = (features["bikes_after_30min"] - features["bikes_now"]).abs()
    test = pd.read_csv(ROOT / "results" / "predictions.csv", parse_dates=["time"])
    test = test.merge(features, on=["station_id", "time"], validate="one_to_one")
    test["model_error"] = (test["actual"] - test["predicted"]).abs()
    return stations, features, test


def station_map(stations, features) -> None:
    s = stations.merge(features.groupby("station_id")["change"].mean().rename("change"), left_on="station_id", right_index=True)
    fig, ax = plt.subplots(figsize=(8, 8.4))
    roads = json.loads((ROOT / "data" / "roads.json").read_text(encoding="utf-8"))
    for big, color, width in ((False, "#e2e5e8", 0.6), (True, "#c9ced3", 1.6)):
        ax.add_collection(LineCollection([r["line"] for r in roads if bool(r["big"]) == big], colors=color, linewidths=width, zorder=1))
    dots = ax.scatter(s["lon"], s["lat"], s=s["capacity"] * 5, c=s["change"], cmap=BLUES, vmin=0, edgecolor="white", linewidth=1.5, zorder=3)
    # 站名放在圓的哪一邊，避免互相重疊
    sides = {"臺南車站(前站一)": (-1, 0), "臺南車站(前鋒路)": (1, 1), "成大公園": (1, 0), "部立臺南醫院": (-1, 0)}
    for _, r in s.nlargest(6, "change").iterrows():
        dx, dy = sides.get(r["name"], (0, -1))
        gap = (np.sqrt(r["capacity"] * 5) / 2 + 3) * (0.7 if dx and dy else 1)
        ax.annotate(r["name"], (r["lon"], r["lat"]), xytext=(dx * gap, dy * gap), textcoords="offset points",
                    ha={-1: "right", 0: "center", 1: "left"}[dx], va={-1: "top", 0: "center", 1: "bottom"}[dy],
                    fontsize=9.5, fontweight="bold", zorder=4, path_effects=[patheffects.withStroke(linewidth=3, foreground="white")])
    pad = 0.0015
    ax.set_xlim(s["lon"].min() - pad, s["lon"].max() + pad)
    ax.set_ylim(s["lat"].min() - pad, s["lat"].max() + pad)
    ax.set_aspect(1 / np.cos(np.radians(23)))
    ax.axis("off")
    bar = fig.colorbar(dots, ax=ax, orientation="horizontal", fraction=0.03, pad=0.02, aspect=40)
    bar.outline.set_visible(False)
    bar.set_label("30 分鐘內平均增減幾台")
    fig.text(0.98, 0.01, "道路資料 © OpenStreetMap contributors", fontsize=8, color=MUTED, ha="right")
    fig.subplots_adjust(left=0.02, right=0.98, bottom=0.08)
    heading(fig, "車站和學校旁的站，車數變動最大", f"成大周邊 {len(s)} 個站點。圓越大代表車位越多，顏色越深代表車數變動越大（另有 {len(stations) - len(s)} 站整段期間都是 0 台，未列入）", 0.89)
    save(fig, "01_station_map")


def daily_change(features) -> None:
    fig, ax = plt.subplots(figsize=(8, 4.4))
    for weekend, color, name in ((0, WEEKDAY, "平日"), (1, WEEKEND, "週末")):
        line = features[features["is_weekend"] == weekend].groupby("hour_of_day")["change"].mean()
        ax.plot(line.index, line, color=color, label=name)
        if not weekend:
            for lo, hi in ((5, 11), (14, 20)):
                peak = line[(line.index > lo) & (line.index < hi)].idxmax()
                ax.plot(peak, line[peak], "o", color=color, markersize=8, markeredgecolor="white", markeredgewidth=1.5)
                ax.annotate(f"{int(peak)}:{round(peak % 1 * 60):02d}　{line[peak]:.1f} 台", (peak, line[peak]),
                            xytext=(0, 9), textcoords="offset points", ha="center", fontweight="bold", fontsize=10)
    hour_axis(ax)
    ax.set_ylim(0, None)
    ax.margins(y=0.15)
    ax.set_ylabel("每站 30 分鐘內平均增減（台）")
    ax.legend(loc="upper left", ncols=2)
    fig.subplots_adjust(left=0.09, right=0.97, bottom=0.1)
    heading(fig, "平日有上學和放學兩個尖峰，週末沒有明顯尖峰", "每站 30 分鐘內平均增減的車數，依一天中的時段平均", 0.8)
    save(fig, "02_daily_change")


def daily_level(stations, features) -> None:
    names = ["臺南車站(前鋒路)", "成大公園", "臺南二中", "大學長榮"]
    fig, axes = plt.subplots(2, 2, figsize=(8, 6.2), sharex=True)
    for ax, name in zip(axes.flat, names):
        s = stations[stations["name"] == name].iloc[0]
        one = features[features["station_id"] == s["station_id"]]
        for weekend, color, label in ((0, WEEKDAY, "平日"), (1, WEEKEND, "週末")):
            line = one[one["is_weekend"] == weekend].groupby("hour_of_day")["bikes_now"].mean()
            ax.plot(line.index, line, color=color, label=label)
        hour_axis(ax)
        ax.set_ylim(0, None)
        ax.set_title(f"{name}（{s['capacity']} 個車位）", loc="left", fontsize=11, fontweight="bold")
    fig.legend(*axes[0, 0].get_legend_handles_labels(), loc="upper right", bbox_to_anchor=(0.98, 0.915), ncols=2)
    fig.supylabel("平均可借車數（台）", fontsize=11, color=MUTED, x=0.015)
    fig.subplots_adjust(left=0.09, right=0.96, bottom=0.08, hspace=0.28, wspace=0.18)
    heading(fig, "每一站都有自己的規律", "四個變動較大的站，一天中各時段的平均可借車數（各圖的刻度不同）", 0.82)
    save(fig, "03_station_patterns")


def model_comparison() -> None:
    names = {"baseline": "猜和現在一樣（對照組）", "linear_regression": "線性迴歸", "ridge": "Ridge 迴歸",
             "random_forest": "隨機森林", "gradient_boosting_history": "梯度提升樹＋歷史規律（我們的模型）"}
    m = pd.read_csv(ROOT / "results" / "metrics.csv").sort_values("mae", ascending=False)
    fig, ax = plt.subplots(figsize=(8, 3.4))
    ax.barh([names.get(n, n) for n in m["model_name"]], m["mae"], height=0.42,
            color=[MODEL if n == "gradient_boosting_history" else BASELINE for n in m["model_name"]])
    for y, v in enumerate(m["mae"]):
        ax.text(v + 0.02, y, f"{v:.2f} 台", va="center", fontweight="bold")
    ax.tick_params(axis="y", labelcolor=INK)
    ax.set_xlim(0, m["mae"].max() * 1.12)
    ax.xaxis.set_visible(False)
    ax.grid(False)
    ax.spines["bottom"].set_visible(False)
    fig.subplots_adjust(left=0.4, right=0.98, bottom=0.04)
    mae = m.set_index("model_name")["mae"]
    better = 1 - mae["gradient_boosting_history"] / mae["baseline"]
    heading(fig, f"我們的模型比直接猜「和現在一樣」少 {better:.1%} 的誤差", "測試期間（12/16 ～ 12/23）的平均誤差 MAE，越短越好", 0.75)
    save(fig, "04_model_comparison")


def actual_vs_predicted(test) -> None:
    fig, ax = plt.subplots(figsize=(6.6, 6.6))
    top = int(test[["actual", "predicted"]].max().max()) + 2
    cells = ax.hist2d(test["actual"], test["predicted"], bins=[np.arange(-0.5, top, 2)] * 2, cmap=BLUES, norm=LogNorm())[3]
    ax.plot([0, top], [0, top], color=MUTED, linewidth=1.5, dashes=(6, 4), label="虛線：預測和實際完全一樣")
    ax.legend(loc="upper left")
    ax.set_aspect("equal")
    ax.set_xlim(-0.5, top)
    ax.set_ylim(-0.5, top)
    ax.set_xlabel("30 分鐘後實際的車數（台）")
    ax.set_ylabel("模型預測的車數（台）")
    bar = fig.colorbar(cells, ax=ax, fraction=0.04, pad=0.03, format=FuncFormatter(lambda v, _: f"{v:,.0f}"))
    bar.outline.set_visible(False)
    bar.set_label("筆數")
    within = (test["model_error"] <= 2).mean()
    fig.subplots_adjust(left=0.11, right=0.87, bottom=0.09)
    heading(fig, f"{within:.0%} 的預測和實際相差在 2 台以內", f"測試期間共 {len(test):,} 筆預測，越靠近虛線越準", 0.88)
    save(fig, "05_actual_vs_predicted")


def example_days(stations, test) -> None:
    names = ["臺南二中", "臺南車站(前鋒路)"]
    fig, axes = plt.subplots(2, 1, figsize=(8, 6), sharex=True)
    start, end = pd.Timestamp("2026-12-17"), pd.Timestamp("2026-12-19")
    for ax, name in zip(axes, names):
        sid = stations.loc[stations["name"] == name, "station_id"].iloc[0]
        one = test[test["station_id"] == sid].assign(at=lambda d: d["time"] + pd.Timedelta("30min"))
        one = one[(one["at"] >= start) & (one["at"] <= end)]
        ax.plot(one["at"], one["actual"], color=INK, label="實際")
        ax.plot(one["at"], one["predicted"], color=MODEL, label="模型在 30 分鐘前的預測")
        ax.set_ylim(0, None)
        ax.set_title(f"{name}　這兩天平均誤差 {one['model_error'].mean():.1f} 台", loc="left", fontsize=11, fontweight="bold")
        ax.set_ylabel("可借車數（台）")
    axes[1].set_xlim(start, end)
    axes[1].xaxis.set_major_locator(mdates.HourLocator(byhour=range(0, 24, 6)))
    axes[1].xaxis.set_major_formatter(FuncFormatter(lambda x, _: (lambda t: f"{t:%H:%M}" + (f"\n{t.month}/{t.day}" if t.hour == 0 else ""))(mdates.num2date(x))))
    fig.legend(*axes[0].get_legend_handles_labels(), loc="upper right", bbox_to_anchor=(0.98, 0.915), ncols=2)
    fig.subplots_adjust(left=0.08, right=0.96, bottom=0.1, hspace=0.25)
    heading(fig, "模型抓得到漲跌的趨勢，但尖峰仍有落差", "12/17（四）和 12/18（五），兩個變動很大的站", 0.82)
    save(fig, "06_example_days")


def error_by_hour(test) -> None:
    t = test.groupby("hour")[["change", "model_error"]].mean()
    fig, ax = plt.subplots(figsize=(8, 4.4))
    ax.plot(t.index, t["change"], color=BASELINE, label="猜和現在一樣（對照組）")
    ax.plot(t.index, t["model_error"], color=MODEL, label="我們的模型")
    ax.set_xlim(0, 23)
    ax.set_xticks(range(0, 24, 3), [f"{h} 點" for h in range(0, 24, 3)])
    ax.set_ylim(0, None)
    ax.set_ylabel("平均誤差（台）")
    ax.legend(loc="upper left")
    best = (t["change"] - t["model_error"]).idxmax()
    ax.annotate(f"{best} 點：{t.loc[best, 'change']:.1f} → {t.loc[best, 'model_error']:.1f} 台", (best, t.loc[best, "change"]),
                xytext=(10, 6), textcoords="offset points", fontweight="bold", fontsize=10)
    fig.subplots_adjust(left=0.08, right=0.97, bottom=0.1)
    heading(fig, "模型的優勢在上下學時間", "測試期間各時段的平均誤差，越低越好", 0.8)
    save(fig, "07_error_by_hour")


def error_by_change(test) -> None:
    labels = ["不變", "1～2 台", "3～5 台", "超過 5 台"]
    group = pd.cut(test["change"], [-1, 0, 2, 5, np.inf], labels=labels)
    t = test.groupby(group, observed=False)[["change", "model_error"]].mean()
    share = group.value_counts(normalize=True)
    fig, ax = plt.subplots(figsize=(8, 4.6))
    x = np.arange(len(labels))
    for col, dx, color, name in (("change", -0.16, BASELINE, "猜和現在一樣（對照組）"), ("model_error", 0.16, MODEL, "我們的模型")):
        ax.bar(x + dx, t[col], width=0.29, color=color, label=name)
        for i, v in enumerate(t[col]):
            ax.text(i + dx, v + 0.15, f"{v:.1f}", ha="center", fontweight="bold")
    ax.set_xticks(x, [f"{n}\n（占 {share[n]:.0%}）" for n in labels])
    ax.tick_params(axis="x", labelcolor=INK)
    ax.set_xlabel("30 分鐘內實際變動的車數")
    ax.set_ylabel("平均誤差（台）")
    ax.legend(loc="upper left")
    fig.subplots_adjust(left=0.08, right=0.97, bottom=0.2)
    heading(fig, "車數變動越大，模型幫助越大，但誤差也越大", "測試期間的平均誤差，依實際變動幅度分組", 0.81)
    save(fig, "08_error_by_change")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    stations, features, test = load()
    station_map(stations, features)
    daily_change(features)
    daily_level(stations, features)
    model_comparison()
    actual_vs_predicted(test)
    example_days(stations, test)
    error_by_hour(test)
    error_by_change(test)


if __name__ == "__main__":
    main()
