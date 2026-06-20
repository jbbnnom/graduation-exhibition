"""Generate an Illustrator-friendly improvement-rate bar chart."""

from __future__ import annotations

import json
from html import escape
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
METRICS_DIR = ROOT / "outputs" / "metrics"
OUTPUT_DIR = ROOT / "outputs" / "panel_graphs"
OUTPUT_PATH = OUTPUT_DIR / "02_improvement_rate_bar_chart_ai_safe.svg"

WIDTH = 1800
HEIGHT = 1120
FONT = "'나눔스퀘어 OTF', 'NanumSquareOTF', 'NanumSquare OTF', Pretendard, 'Noto Sans KR', 'Malgun Gothic', Arial, sans-serif"

SCENARIOS = [
    {
        "key": "scenario_1_random_arrivals",
        "label": "S1 무작위 도착",
        "sub": "Random arrivals",
        "group": "수요 패턴",
    },
    {
        "key": "scenario_2_platooned_mainline",
        "label": "S2 주도로 군집 도착",
        "sub": "Platooned mainline",
        "group": "수요 패턴",
    },
    {
        "key": "scenario_3_demand_swap",
        "label": "S3 수요축 전환",
        "sub": "Demand swap",
        "group": "수요 패턴",
    },
    {
        "key": "scenario_4_traffic_congested",
        "label": "S4 혼잡 교통량",
        "sub": "Congested level",
        "group": "교통량 수준",
    },
    {
        "key": "scenario_5_traffic_moderate",
        "label": "S5 중간 교통량",
        "sub": "Moderate level",
        "group": "교통량 수준",
    },
    {
        "key": "scenario_6_traffic_light",
        "label": "S6 저교통량",
        "sub": "Light level",
        "group": "교통량 수준",
    },
]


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
    attribute_text = attrs(
        x=x,
        y=y,
        fill=fill,
        font_family=FONT,
        font_size=size,
        font_weight=weight,
        text_anchor=anchor,
        opacity=opacity,
    )
    svg.append(f"<text {attribute_text}>{escape(value)}</text>")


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
    attribute_text = attrs(
        x=x,
        y=y,
        width=w,
        height=h,
        rx=rx,
        fill=fill,
        stroke=stroke,
        stroke_width=sw if stroke else None,
        opacity=opacity,
    )
    svg.append(f"<rect {attribute_text} />")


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
) -> None:
    attribute_text = attrs(
        x1=x1,
        y1=y1,
        x2=x2,
        y2=y2,
        stroke=stroke,
        stroke_width=sw,
        stroke_linecap="round",
        stroke_dasharray=dash,
    )
    svg.append(f"<line {attribute_text} />")


def load_delay(path: Path) -> float:
    """Read average delay seconds from a summary JSON file."""
    with path.open("r", encoding="utf-8") as handle:
        return float(json.load(handle)["avg_delay_seconds"])


def improvement_percent(baseline_delay: float, dqn_delay: float) -> float:
    """Return DQN delay reduction rate against a baseline delay."""
    return (baseline_delay - dqn_delay) / baseline_delay * 100.0


def load_rows() -> list[dict[str, object]]:
    """Load improvement rows from current evaluation results."""
    rows: list[dict[str, object]] = []
    for scenario in SCENARIOS:
        key = str(scenario["key"])
        fixed = load_delay(METRICS_DIR / f"{key}_fixed_time_eval_current.json")
        full = load_delay(METRICS_DIR / f"{key}_full_actuated_eval_current.json")
        tabular = load_delay(METRICS_DIR / f"{key}_tabular_q_500_eval_current.json")
        dqn = load_delay(METRICS_DIR / f"{key}_dqn_500_tuned_eval_current.json")
        rows.append(
            {
                **scenario,
                "dqn_vs_tabular": improvement_percent(tabular, dqn),
                "dqn_vs_fixed": improvement_percent(fixed, dqn),
                "dqn_vs_full": improvement_percent(full, dqn),
                "fixed_delay": fixed,
                "full_delay": full,
                "tabular_delay": tabular,
                "dqn_delay": dqn,
            }
        )
    return rows


def scale_x(value: float, *, x: float, w: float, min_value: float, max_value: float) -> float:
    """Scale a data value into the chart coordinate system."""
    return x + (value - min_value) / (max_value - min_value) * w


def draw_pill(svg: list[str], x: float, y: float, w: float, label: str, *, fill: str, color: str) -> None:
    rect(svg, x, y, w, 34, fill=fill, stroke=fill, sw=1, rx=17)
    text(svg, x + w / 2, y + 24, label, 15, weight=850, fill=color, anchor="middle")


def draw_bar(
    svg: list[str],
    zero_x: float,
    value_x: float,
    y: float,
    h: float,
    *,
    fill: str,
    label: str,
    label_fill: str,
) -> None:
    left = min(zero_x, value_x)
    width = abs(value_x - zero_x)
    if width < 3:
        width = 3
    rect(svg, left, y, width, h, fill=fill, rx=5)
    if value_x >= zero_x:
        text(svg, value_x + 10, y + h - 6, label, 17, weight=900, fill=label_fill)
    else:
        text(svg, value_x - 10, y + h - 6, label, 17, weight=900, fill=label_fill, anchor="end")


def build_svg() -> str:
    rows = load_rows()
    min_value = -40.0
    max_value = 65.0
    plot_x = 515.0
    plot_y = 260.0
    plot_w = 1135.0
    row_h = 104.0
    chart_h = row_h * len(rows)
    zero_x = scale_x(0, x=plot_x, w=plot_w, min_value=min_value, max_value=max_value)

    svg: list[str] = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" '
        f'viewBox="0 0 {WIDTH} {HEIGHT}" version="1.1">',
        f'<rect x="0" y="0" width="{WIDTH}" height="{HEIGHT}" fill="#FFFFFF" />',
    ]

    text(svg, 72, 72, "개선율 분석: Tuned DQN 평균 지체 감소율", 42, weight=900)
    text(svg, 72, 110, "양수는 Tuned DQN이 기준 제어보다 평균 지체를 줄였음을 의미", 22, weight=500, fill="#5B6673")
    draw_pill(svg, 1396, 48, 332, "Improvement-rate analysis", fill="#1F2933", color="#FFFFFF")

    # Formula and legend.
    rect(svg, 72, 145, 1656, 74, fill="#F6F8FA", stroke="#D7E0EA", sw=1.6, rx=8)
    text(svg, 104, 189, "개선율 = (기준 지체 - Tuned DQN 지체) / 기준 지체 × 100", 20, weight=850, fill="#26313D")
    rect(svg, 682, 166, 24, 24, fill="#2F6FDB", rx=5)
    text(svg, 718, 186, "vs Tabular Q", 18, weight=750, fill="#344250")
    rect(svg, 920, 166, 24, 24, fill="#159A74", rx=5)
    text(svg, 956, 186, "vs Fixed-time", 18, weight=750, fill="#344250")
    rect(svg, 1170, 166, 24, 24, fill="#8A5CF6", rx=5)
    text(svg, 1206, 186, "vs Full-actuated", 18, weight=750, fill="#344250")
    text(svg, 1480, 186, "0% 왼쪽: Tuned DQN 불리", 18, weight=750, fill="#A74827")

    # Main chart container.
    rect(svg, 72, 242, 1656, 680, fill="#F8FAFC", stroke="#CFD8E3", sw=2, rx=8)

    # Grid and x-axis.
    ticks = [-40, -20, 0, 20, 40, 60]
    for tick in ticks:
        tx = scale_x(tick, x=plot_x, w=plot_w, min_value=min_value, max_value=max_value)
        stroke = "#26313D" if tick == 0 else "#DDE5EE"
        sw = 3 if tick == 0 else 1.4
        line(svg, tx, plot_y - 28, tx, plot_y + chart_h - 10, stroke=stroke, sw=sw)
        text(svg, tx, plot_y + chart_h + 28, f"{tick}%", 16, weight=750, fill="#657282", anchor="middle")
    line(svg, plot_x, plot_y + chart_h - 10, plot_x + plot_w, plot_y + chart_h - 10, stroke="#BFC9D6", sw=1.6)
    text(svg, plot_x + plot_w, plot_y + chart_h + 66, "평균 지체 개선율(%)", 18, weight=850, fill="#344250", anchor="end")
    text(svg, zero_x + 12, plot_y - 42, "0% 기준선", 16, weight=850, fill="#26313D")

    for index, row in enumerate(rows):
        base_y = plot_y + index * row_h
        group_color = "#2F6FDB" if row["group"] == "수요 패턴" else "#159A74"
        row_bg = "#FFFFFF" if index % 2 == 0 else "#F2F5F8"
        rect(svg, 92, base_y - 10, 1616, row_h - 8, fill=row_bg, stroke="#E1E7EF", sw=1.0, rx=8)

        text(svg, 120, base_y + 24, str(row["label"]), 22, weight=900)
        text(svg, 120, base_y + 52, str(row["sub"]), 15, weight=600, fill="#657282")
        draw_pill(svg, 345, base_y + 18, 112, str(row["group"]), fill=group_color, color="#FFFFFF")

        tab_value = float(row["dqn_vs_tabular"])
        fixed_value = float(row["dqn_vs_fixed"])
        full_value = float(row["dqn_vs_full"])
        tab_x = scale_x(tab_value, x=plot_x, w=plot_w, min_value=min_value, max_value=max_value)
        fixed_x = scale_x(fixed_value, x=plot_x, w=plot_w, min_value=min_value, max_value=max_value)
        full_x = scale_x(full_value, x=plot_x, w=plot_w, min_value=min_value, max_value=max_value)

        draw_bar(
            svg,
            zero_x,
            tab_x,
            base_y + 7,
            22,
            fill="#2F6FDB",
            label=f"{tab_value:+.1f}%",
            label_fill="#1E4E8C",
        )
        draw_bar(
            svg,
            zero_x,
            fixed_x,
            base_y + 36,
            22,
            fill="#159A74",
            label=f"{fixed_value:+.1f}%",
            label_fill="#126348",
        )
        draw_bar(
            svg,
            zero_x,
            full_x,
            base_y + 65,
            22,
            fill="#8A5CF6",
            label=f"{full_value:+.1f}%",
            label_fill="#5B3EC7",
        )

    # Bottom interpretation strip.
    bottom_y = 990
    rect(svg, 72, bottom_y, 1656, 96, fill="#26313D", rx=8)
    text(svg, 108, bottom_y + 38, "결과 해석", 22, weight=900, fill="#FFFFFF")
    text(
        svg,
        238,
        bottom_y + 35,
        "Tuned DQN은 S1-S5에서 Tabular Q-Learning 대비 평균 지체를 줄였고, S5 중간 교통량에서 +58.4%로 가장 큰 개선율을 보였다.",
        18,
        weight=700,
        fill="#FFFFFF",
    )
    text(
        svg,
        238,
        bottom_y + 68,
        "반면 Fixed-time 및 Full-actuated 대비 우위는 S5에 집중되어, 학습형 제어의 효과가 교통 조건에 따라 달라짐을 보여준다.",
        18,
        weight=700,
        fill="#FFFFFF",
    )

    svg.append("</svg>")
    return "\n".join(svg)


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(build_svg(), encoding="utf-8")
    print(f"Saved improvement-rate chart to: {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
