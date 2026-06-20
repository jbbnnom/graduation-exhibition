"""Generate an Illustrator-friendly 6x4 scenario winner heatmap."""

from __future__ import annotations

import json
from html import escape
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
METRICS_DIR = ROOT / "outputs" / "metrics"
OUTPUT_DIR = ROOT / "outputs" / "panel_graphs"
OUTPUT_PATH = OUTPUT_DIR / "01_scenario_winner_heatmap_ai_safe.svg"

WIDTH = 1800
HEIGHT = 1180
FONT = "'나눔스퀘어 OTF', 'NanumSquareOTF', 'NanumSquare OTF', Pretendard, 'Noto Sans KR', 'Malgun Gothic', Arial, sans-serif"

POLICIES = [
    {
        "key": "fixed_time",
        "label": "고정시간 제어",
        "sub": "Fixed-time",
        "color": "#6F7D8C",
        "file_suffix": "fixed_time_eval_current.json",
    },
    {
        "key": "full_actuated",
        "label": "완전 감응식 제어",
        "sub": "Full-actuated",
        "color": "#159A74",
        "file_suffix": "full_actuated_eval_current.json",
    },
    {
        "key": "tabular_q",
        "label": "표 기반 Q-Learning",
        "sub": "Tabular Q",
        "color": "#D95F35",
        "file_suffix": "tabular_q_500_eval_current.json",
    },
    {
        "key": "dqn",
        "label": "Tuned DQN 기반 제어",
        "sub": "Tuned DQN",
        "color": "#2F6FDB",
        "file_suffix": "dqn_500_tuned_eval_current.json",
    },
]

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
) -> None:
    attribute_text = attrs(
        x1=x1,
        y1=y1,
        x2=x2,
        y2=y2,
        stroke=stroke,
        stroke_width=sw,
        stroke_linecap="round",
    )
    svg.append(f"<line {attribute_text} />")


def load_delay(scenario_key: str, policy: dict[str, str]) -> float:
    """Load average delay seconds from the current evaluation JSON file."""
    path = METRICS_DIR / f"{scenario_key}_{policy['file_suffix']}"
    with path.open("r", encoding="utf-8") as handle:
        summary = json.load(handle)
    return float(summary["avg_delay_seconds"])


def load_table() -> dict[tuple[str, str], float]:
    """Load all heatmap values."""
    values = {}
    for scenario in SCENARIOS:
        for policy in POLICIES:
            values[(scenario["key"], policy["key"])] = load_delay(scenario["key"], policy)
    return values


def hex_to_rgb(color: str) -> tuple[int, int, int]:
    """Convert hex color to RGB tuple."""
    color = color.lstrip("#")
    return int(color[0:2], 16), int(color[2:4], 16), int(color[4:6], 16)


def rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    """Convert RGB tuple to hex color."""
    return "#" + "".join(f"{channel:02X}" for channel in rgb)


def mix(a: str, b: str, t: float) -> str:
    """Linearly mix two hex colors."""
    ar, ag, ab = hex_to_rgb(a)
    br, bg, bb = hex_to_rgb(b)
    rgb = (
        round(ar + (br - ar) * t),
        round(ag + (bg - ag) * t),
        round(ab + (bb - ab) * t),
    )
    return rgb_to_hex(rgb)


def heat_color(value: float, min_value: float, max_value: float) -> str:
    """Return a discrete green-to-red heat color without SVG gradients."""
    if max_value <= min_value:
        return "#7DBE75"
    t = (value - min_value) / (max_value - min_value)
    if t <= 0.5:
        return mix("#4FA87A", "#F0C567", t / 0.5)
    return mix("#F0C567", "#D95F35", (t - 0.5) / 0.5)


def luminance(color: str) -> float:
    """Approximate relative luminance for label color choice."""
    r, g, b = hex_to_rgb(color)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def pill(svg: list[str], x: float, y: float, w: float, label: str, *, fill: str, color: str) -> None:
    rect(svg, x, y, w, 36, fill=fill, stroke=fill, sw=1, rx=18)
    text(svg, x + w / 2, y + 25, label, 16, weight=850, fill=color, anchor="middle")


def build_svg() -> str:
    table = load_table()
    all_values = list(table.values())
    min_delay = min(all_values)
    max_delay = max(all_values)

    svg: list[str] = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" '
        f'viewBox="0 0 {WIDTH} {HEIGHT}" version="1.1">',
        f'<rect x="0" y="0" width="{WIDTH}" height="{HEIGHT}" fill="#FFFFFF" />',
    ]

    # Title area.
    text(svg, 72, 72, "시나리오별 최적 전략 Heatmap", 42, weight=900)
    text(svg, 72, 110, "6개 시나리오에서 4개 제어방식의 평균 지체를 비교한 winner table", 22, fill="#5B6673")
    pill(svg, 1412, 48, 316, "낮은 평균 지체 = 우수", fill="#1F2933", color="#FFFFFF")

    # Legend.
    legend_x = 72
    legend_y = 150
    text(svg, legend_x, legend_y + 24, "색상 기준", 17, weight=850, fill="#344250")
    legend_colors = ["#4FA87A", "#87B36F", "#F0C567", "#E4934D", "#D95F35"]
    for index, color in enumerate(legend_colors):
        rect(svg, legend_x + 100 + index * 44, legend_y, 44, 28, fill=color, rx=0)
    text(svg, legend_x + 100, legend_y + 50, "낮음", 15, weight=700, fill="#657282")
    text(svg, legend_x + 320, legend_y + 50, "높음", 15, weight=700, fill="#657282", anchor="end")
    text(svg, 1380, 174, "단위: 평균 지체 초(s)", 18, weight=800, fill="#344250")
    text(svg, 1380, 203, "모든 제어방식은 seed 12001-12005의 5회 평가 평균", 16, weight=500, fill="#657282")

    # Table layout.
    x0 = 72
    y0 = 250
    row_label_w = 390
    cell_w = 305
    header_h = 92
    row_h = 108
    gap = 10
    table_w = row_label_w + 4 * cell_w + 5 * gap
    table_h = header_h + 6 * row_h + 7 * gap

    rect(svg, x0, y0, table_w, table_h, fill="#F6F8FA", stroke="#CFD8E3", sw=2, rx=8)
    rect(svg, x0 + gap, y0 + gap, row_label_w, header_h, fill="#26313D", rx=8)
    text(svg, x0 + gap + 28, y0 + 48, "시나리오", 23, weight=900, fill="#FFFFFF")
    text(svg, x0 + gap + 28, y0 + 75, "Scenario", 15, weight=600, fill="#C8D2DE")

    for col_index, policy in enumerate(POLICIES):
        x = x0 + row_label_w + gap * (col_index + 2) + cell_w * col_index
        y = y0 + gap
        rect(svg, x, y, cell_w, header_h, fill="#FFFFFF", stroke="#D6DEE8", sw=1.6, rx=8)
        rect(svg, x, y, cell_w, 8, fill=policy["color"], rx=4)
        text(svg, x + cell_w / 2, y + 44, policy["label"], 21, weight=900, anchor="middle")
        text(svg, x + cell_w / 2, y + 70, policy["sub"], 15, weight=600, fill="#657282", anchor="middle")

    winners: list[tuple[str, str, float]] = []
    for row_index, scenario in enumerate(SCENARIOS):
        y = y0 + header_h + gap * (row_index + 2) + row_h * row_index
        group_fill = "#EEF5FF" if scenario["group"] == "수요 패턴" else "#F1FAF5"
        group_color = "#2F6FDB" if scenario["group"] == "수요 패턴" else "#159A74"
        rect(svg, x0 + gap, y, row_label_w, row_h, fill=group_fill, stroke="#D6DEE8", sw=1.6, rx=8)
        rect(svg, x0 + gap, y, 8, row_h, fill=group_color, rx=4)
        text(svg, x0 + gap + 30, y + 37, scenario["label"], 23, weight=900)
        text(svg, x0 + gap + 30, y + 65, scenario["sub"], 15, weight=600, fill="#657282")
        pill(svg, x0 + row_label_w - 112, y + 60, 94, scenario["group"], fill=group_color, color="#FFFFFF")

        row_values = [(policy, table[(scenario["key"], policy["key"])]) for policy in POLICIES]
        winner_policy, winner_value = min(row_values, key=lambda item: item[1])
        winners.append((scenario["label"], winner_policy["label"], winner_value))

        for col_index, (policy, value) in enumerate(row_values):
            x = x0 + row_label_w + gap * (col_index + 2) + cell_w * col_index
            fill = heat_color(value, min_delay, max_delay)
            label_fill = "#FFFFFF" if luminance(fill) < 135 else "#1F2933"
            rect(svg, x, y, cell_w, row_h, fill=fill, stroke="#FFFFFF", sw=2, rx=8)
            if policy["key"] == winner_policy["key"]:
                rect(svg, x + 18, y + 15, 72, 28, fill="#173F35", stroke="#173F35", sw=1, rx=14, opacity=0.96)
                text(svg, x + 54, y + 35, "BEST", 14, weight=900, fill="#FFFFFF", anchor="middle")
            text(svg, x + cell_w / 2, y + 66, f"{value:.1f}", 32, weight=900, fill=label_fill, anchor="middle")
            text(svg, x + cell_w / 2, y + 91, "초", 15, weight=850, fill=label_fill, anchor="middle", opacity=0.9)

    # Bottom interpretation strip.
    bottom_y = 1080
    rect(svg, 72, bottom_y, 1656, 72, fill="#26313D", rx=8)
    text(svg, 108, bottom_y + 45, "결과 해석", 22, weight=900, fill="#FFFFFF")
    text(
        svg,
        238,
        bottom_y + 45,
        "평균 지체 기준 winner: S1-S4 Full-actuated, S5 Tuned DQN, S6 Fixed-time. 전략 우위는 교통 조건에 따라 달라진다.",
        20,
        weight=700,
        fill="#FFFFFF",
    )

    # Subtle guide lines around the table body.
    line(svg, x0 + gap, y0 + header_h + gap + 1, x0 + table_w - gap, y0 + header_h + gap + 1, stroke="#CBD5E1", sw=1.4)

    svg.append("</svg>")
    return "\n".join(svg)


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(build_svg(), encoding="utf-8")
    print(f"Saved winner heatmap to: {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
