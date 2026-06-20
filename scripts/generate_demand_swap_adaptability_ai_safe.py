"""Generate an Illustrator-friendly demand-swap adaptability chart."""

from __future__ import annotations

import csv
import math
from collections import defaultdict
from html import escape
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
TIME_SERIES_DIR = ROOT / "outputs" / "time_series"
PANEL_ANALYSIS_DIR = ROOT / "outputs" / "panel_analysis"
OUTPUT_DIR = ROOT / "outputs" / "panel_graphs"
OUTPUT_PATH = OUTPUT_DIR / "04_demand_swap_adaptability_ai_safe.svg"

WIDTH = 1800
HEIGHT = 1180
FONT = "'나눔스퀘어 OTF', 'NanumSquareOTF', 'NanumSquare OTF', Pretendard, 'Noto Sans KR', 'Malgun Gothic', Arial, sans-serif"
SWAP_TIME_SEC = 1800.0
WINDOW_SEC = 600.0
BIN_SEC = 60.0

POLICIES = [
    {
        "key": "fixed_time",
        "label": "Fixed-time",
        "kr": "고정시간 제어",
        "color": "#6F7D8C",
        "time_series": "scenario_3_demand_swap_fixed_time.csv",
    },
    {
        "key": "full_actuated",
        "label": "Full-actuated",
        "kr": "완전 감응식 제어",
        "color": "#159A74",
        "time_series": "scenario_3_demand_swap_full_actuated.csv",
    },
    {
        "key": "tabular_q",
        "label": "Tabular Q",
        "kr": "표 기반 Q-Learning",
        "color": "#D95F35",
        "time_series": "scenario_3_demand_swap_tabular_q_500.csv",
    },
    {
        "key": "dqn",
        "label": "Tuned DQN",
        "kr": "Tuned DQN",
        "color": "#2F6FDB",
        "time_series": "scenario_3_demand_swap_dqn_500_tuned.csv",
    },
]

SUMMARY_ORDER = ["full_actuated", "dqn", "tabular_q", "fixed_time"]


def attrs(**kwargs: object) -> str:
    """Convert keyword attributes to an SVG attribute string."""
    items = []
    for key, value in kwargs.items():
        if value is None:
            continue
        svg_key = key.replace("_", "-")
        items.append(f'{svg_key}="{escape(str(value), quote=True)}"')
    return " ".join(items)


def text(
    svg: list[str],
    x: float,
    y: float,
    value: str,
    size: int,
    *,
    weight: int = 500,
    fill: str = "#1F2933",
    anchor: str = "start",
    opacity: float | None = None,
) -> None:
    svg.append(
        f"<text {attrs(x=x, y=y, fill=fill, font_family=FONT, font_size=size, font_weight=weight, text_anchor=anchor, opacity=opacity)}>"
        f"{escape(value)}</text>"
    )


def rect(
    svg: list[str],
    x: float,
    y: float,
    w: float,
    h: float,
    *,
    fill: str,
    stroke: str | None = None,
    sw: float = 2,
    rx: float = 8,
    opacity: float | None = None,
) -> None:
    svg.append(
        f"<rect {attrs(x=x, y=y, width=w, height=h, rx=rx, fill=fill, stroke=stroke, stroke_width=sw if stroke else None, opacity=opacity)} />"
    )


def line(
    svg: list[str],
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    *,
    stroke: str = "#D7E0EA",
    sw: float = 2,
    dash: str | None = None,
    opacity: float | None = None,
) -> None:
    svg.append(
        f"<line {attrs(x1=x1, y1=y1, x2=x2, y2=y2, stroke=stroke, stroke_width=sw, stroke_linecap='round', stroke_dasharray=dash, opacity=opacity)} />"
    )


def circle(svg: list[str], cx: float, cy: float, r: float, *, fill: str, stroke: str = "#FFFFFF", sw: float = 2) -> None:
    svg.append(f"<circle {attrs(cx=cx, cy=cy, r=r, fill=fill, stroke=stroke, stroke_width=sw)} />")


def polyline(svg: list[str], points: list[tuple[float, float]], *, stroke: str, sw: float = 4) -> None:
    if len(points) < 2:
        return
    point_text = " ".join(f"{x:.1f},{y:.1f}" for x, y in points)
    svg.append(
        f"<polyline {attrs(points=point_text, fill='none', stroke=stroke, stroke_width=sw, stroke_linejoin='round', stroke_linecap='round')} />"
    )


def draw_pill(svg: list[str], x: float, y: float, w: float, label: str, *, fill: str, color: str) -> None:
    rect(svg, x, y, w, 36, fill=fill, stroke=fill, sw=1, rx=18)
    text(svg, x + w / 2, y + 25, label, 16, weight=850, fill=color, anchor="middle")


def to_float(value: str | None) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except ValueError:
        return None


def load_time_series(path: Path) -> list[dict[str, float]]:
    """Load one time-series CSV with only the fields needed for plotting."""
    rows: list[dict[str, float]] = []
    with path.open("r", newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        for raw in reader:
            analysis_time = to_float(raw.get("analysis_time_sec"))
            queue = to_float(raw.get("total_queue_norm"))
            ns_ratio = to_float(raw.get("ns_queue_ratio"))
            if analysis_time is None or queue is None:
                continue
            rows.append(
                {
                    "relative_time_sec": analysis_time - SWAP_TIME_SEC,
                    "total_queue_norm": queue,
                    "ns_queue_ratio": ns_ratio if ns_ratio is not None else 0.0,
                }
            )
    return rows


def binned_series(rows: list[dict[str, float]], metric: str) -> list[tuple[float, float]]:
    """Build 60-second bin means over the pre/post demand-swap window."""
    bins: dict[int, list[float]] = defaultdict(list)
    for row in rows:
        rel_time = row["relative_time_sec"]
        if not (-WINDOW_SEC <= rel_time < WINDOW_SEC):
            continue
        value = row.get(metric)
        if value is None:
            continue
        bin_index = int((rel_time + WINDOW_SEC) // BIN_SEC)
        bins[bin_index].append(float(value))

    series: list[tuple[float, float]] = []
    bin_count = int((WINDOW_SEC * 2) // BIN_SEC)
    for bin_index in range(bin_count):
        values = bins.get(bin_index, [])
        if not values:
            continue
        center = -WINDOW_SEC + bin_index * BIN_SEC + BIN_SEC / 2
        series.append((center, sum(values) / len(values)))
    return series


def load_adaptability_rows(path: Path) -> dict[str, dict[str, float]]:
    """Load pre/post summary metrics created by generate_panel_analysis.py."""
    rows: dict[str, dict[str, float]] = {}
    with path.open("r", newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        for raw in reader:
            policy = raw.get("policy")
            if not policy:
                continue
            parsed: dict[str, float] = {}
            for key in [
                "pre_total_queue_norm",
                "post_total_queue_norm",
                "queue_change",
                "pre_ns_queue_ratio",
                "post_ns_queue_ratio",
                "ns_queue_ratio_change",
                "recovery_time_sec",
            ]:
                value = to_float(raw.get(key))
                if value is not None:
                    parsed[key] = value
            rows[policy] = parsed
    return rows


def scale_x(value: float, *, x: float, w: float) -> float:
    return x + (value + WINDOW_SEC) / (WINDOW_SEC * 2) * w


def scale_y(value: float, *, y: float, h: float, max_value: float) -> float:
    return y + h - value / max_value * h


def format_seconds(value: float) -> str:
    if value >= 600:
        return f"{value:.0f}s"
    return f"{value:.0f}s"


def build_svg() -> str:
    policy_by_key = {str(policy["key"]): policy for policy in POLICIES}
    time_series = {
        str(policy["key"]): binned_series(
            load_time_series(TIME_SERIES_DIR / str(policy["time_series"])),
            "total_queue_norm",
        )
        for policy in POLICIES
    }
    adaptability = load_adaptability_rows(PANEL_ANALYSIS_DIR / "adaptability.csv")

    max_queue = max(value for series in time_series.values() for _, value in series)
    y_max = max(0.45, math.ceil(max_queue * 10) / 10)

    main_x = 72.0
    main_y = 238.0
    main_w = 1108.0
    main_h = 742.0
    plot_x = 150.0
    plot_y = 340.0
    plot_w = 960.0
    plot_h = 470.0

    side_x = 1216.0
    side_y = 238.0
    side_w = 512.0
    side_h = 742.0

    svg: list[str] = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" viewBox="0 0 {WIDTH} {HEIGHT}" version="1.1">',
        f'<rect x="0" y="0" width="{WIDTH}" height="{HEIGHT}" fill="#FFFFFF" />',
    ]

    text(svg, 72, 72, "수요 변화 적응성 분석: Demand swap response", 42, weight=900)
    text(svg, 72, 110, "S3 수요축 전환 시점(분석시간 1800s)을 기준으로 queue 변화와 회복시간을 비교", 22, fill="#5B6673")
    draw_pill(svg, 1370, 48, 358, "Scenario 3 time-series", fill="#1F2933", color="#FFFFFF")

    rect(svg, 72, 145, 1656, 68, fill="#F6F8FA", stroke="#D7E0EA", sw=1.6, rx=8)
    text(svg, 104, 187, "차트 구성", 20, weight=900, fill="#26313D")
    text(svg, 225, 187, "좌측은 60초 bin 평균 total queue, 우측은 전환 후 회복시간과 queue 증가폭을 요약", 20, weight=700, fill="#344250")

    rect(svg, main_x, main_y, main_w, main_h, fill="#F8FAFC", stroke="#CFD8E3", sw=2, rx=8)
    rect(svg, side_x, side_y, side_w, side_h, fill="#F8FAFC", stroke="#CFD8E3", sw=2, rx=8)

    text(svg, main_x + 34, main_y + 45, "Swap-centered queue time series", 24, weight=900)
    text(svg, main_x + 34, main_y + 74, "x축은 demand swap 기준 상대시간, y축은 정규화된 전체 queue", 17, fill="#657282")

    # Pre/post window shading and grid.
    rect(svg, plot_x, plot_y, plot_w / 2, plot_h, fill="#EEF5FF", rx=0, opacity=0.65)
    rect(svg, plot_x + plot_w / 2, plot_y, plot_w / 2, plot_h, fill="#FFF4EF", rx=0, opacity=0.65)
    for tick in [0.0, 0.1, 0.2, 0.3, 0.4, y_max]:
        if tick > y_max:
            continue
        y = scale_y(tick, y=plot_y, h=plot_h, max_value=y_max)
        line(svg, plot_x, y, plot_x + plot_w, y, stroke="#DDE5EE", sw=1.3)
        text(svg, plot_x - 18, y + 6, f"{tick:.1f}", 15, weight=750, fill="#657282", anchor="end")
    for tick in [-600, -300, 0, 300, 600]:
        x = scale_x(tick, x=plot_x, w=plot_w)
        line(svg, x, plot_y, x, plot_y + plot_h, stroke="#E3EAF2", sw=1.2, dash="5 8")
        label = f"{tick:+.0f}s" if tick else "Swap"
        text(svg, x, plot_y + plot_h + 34, label, 15, weight=800, fill="#657282", anchor="middle")

    swap_x = scale_x(0.0, x=plot_x, w=plot_w)
    line(svg, swap_x, plot_y - 10, swap_x, plot_y + plot_h + 8, stroke="#A74827", sw=3)
    draw_pill(svg, swap_x - 82, plot_y - 48, 164, "EW → NS swap", fill="#A74827", color="#FFFFFF")

    line(svg, plot_x, plot_y, plot_x, plot_y + plot_h, stroke="#26313D", sw=2.2)
    line(svg, plot_x, plot_y + plot_h, plot_x + plot_w, plot_y + plot_h, stroke="#26313D", sw=2.2)
    text(svg, plot_x - 60, plot_y + 18, "total queue norm", 16, weight=850, fill="#344250")
    text(svg, plot_x + plot_w, plot_y + plot_h + 67, "relative analysis time from demand swap", 16, weight=850, fill="#344250", anchor="end")

    # Lines.
    for policy in POLICIES:
        key = str(policy["key"])
        color = str(policy["color"])
        points = [
            (
                scale_x(rel_time, x=plot_x, w=plot_w),
                scale_y(value, y=plot_y, h=plot_h, max_value=y_max),
            )
            for rel_time, value in time_series[key]
        ]
        polyline(svg, points, stroke=color, sw=4)

    # Legend.
    legend_y = main_y + main_h - 94
    legend_x = main_x + 54
    for index, policy in enumerate(POLICIES):
        lx = legend_x + index * 245
        color = str(policy["color"])
        line(svg, lx, legend_y, lx + 42, legend_y, stroke=color, sw=5)
        circle(svg, lx + 21, legend_y, 5, fill=color)
        text(svg, lx + 54, legend_y + 6, str(policy["label"]), 16, weight=850, fill="#344250")

    # Side summary panel.
    text(svg, side_x + 34, side_y + 45, "Recovery summary", 24, weight=900)
    text(svg, side_x + 34, side_y + 74, "post 600s window 기준 회복시간 및 증가폭", 17, fill="#657282")

    bar_x = side_x + 168
    bar_y = side_y + 145
    bar_w = 265
    max_recovery = 600.0
    text(svg, bar_x, bar_y - 32, "recovery time", 15, weight=850, fill="#344250")
    text(svg, side_x + 418, bar_y - 32, "Δqueue", 15, weight=850, fill="#344250", anchor="end")
    for index, key in enumerate(SUMMARY_ORDER):
        policy = policy_by_key[key]
        summary = adaptability[key]
        y = bar_y + index * 118
        color = str(policy["color"])
        recovery = float(summary.get("recovery_time_sec", 0.0))
        queue_change = float(summary.get("queue_change", 0.0))
        ns_change = float(summary.get("ns_queue_ratio_change", 0.0))

        text(svg, side_x + 34, y + 26, str(policy["label"]), 17, weight=900, fill="#1F2933")
        text(svg, side_x + 34, y + 51, str(policy["kr"]), 14, weight=600, fill="#657282")
        line(svg, bar_x, y + 22, bar_x + bar_w, y + 22, stroke="#D7E0EA", sw=8)
        width = max(5.0, recovery / max_recovery * bar_w)
        line(svg, bar_x, y + 22, bar_x + width, y + 22, stroke=color, sw=8)
        circle(svg, bar_x + width, y + 22, 7, fill=color)
        if width > bar_w * 0.72:
            text(svg, bar_x + width - 12, y + 27, format_seconds(recovery), 16, weight=900, fill="#FFFFFF", anchor="end")
        else:
            text(svg, bar_x + width + 12, y + 27, format_seconds(recovery), 16, weight=900, fill=color)
        text(svg, side_x + 418, y + 27, f"{queue_change:+.3f}", 16, weight=900, fill="#344250", anchor="end")
        text(svg, side_x + 418, y + 53, f"ΔNS {ns_change:+.3f}", 13, weight=750, fill="#657282", anchor="end")

    rect(svg, side_x + 34, side_y + side_h - 160, side_w - 68, 102, fill="#FFFFFF", stroke="#D7E0EA", sw=1.5, rx=8)
    text(svg, side_x + 58, side_y + side_h - 124, "읽는 법", 18, weight=900, fill="#26313D")
    text(svg, side_x + 58, side_y + side_h - 94, "회복시간이 짧고 Δqueue가 작을수록", 15, weight=700, fill="#344250")
    text(svg, side_x + 58, side_y + side_h - 68, "수요 전환 후 queue 안정화가 빠르다는 뜻", 15, weight=700, fill="#344250")

    # Bottom interpretation strip.
    bottom_y = 1034
    rect(svg, 72, bottom_y, 1656, 110, fill="#26313D", rx=8)
    text(svg, 108, bottom_y + 40, "결과 해석", 22, weight=900, fill="#FFFFFF")
    text(
        svg,
        238,
        bottom_y + 37,
        "Tuned DQN은 Δqueue +0.027, 회복시간 10s로 Full-actuated(0s, +0.015)에 가까운 빠른 queue 안정화를 보였다.",
        18,
        weight=700,
        fill="#FFFFFF",
    )
    text(
        svg,
        238,
        bottom_y + 72,
        "Fixed-time(540s, +0.065)과 Tabular Q(140s, +0.065)는 회복이 늦거나 post queue가 높아, 전체 queue 억제까지 함께 봐야 한다.",
        18,
        weight=700,
        fill="#FFFFFF",
    )

    svg.append("</svg>")
    return "\n".join(svg)


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(build_svg(), encoding="utf-8")
    print(f"Saved demand-swap adaptability chart to: {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
