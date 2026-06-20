"""Generate an Illustrator-friendly approach-level fairness heatmap."""

from __future__ import annotations

import json
from html import escape
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
METRICS_DIR = ROOT / "outputs" / "metrics"
OUTPUT_DIR = ROOT / "outputs" / "panel_graphs"
OUTPUT_PATH = OUTPUT_DIR / "04_approach_fairness_mini_heatmap_ai_safe.svg"

WIDTH = 1800
HEIGHT = 1260
FONT = "'나눔스퀘어 OTF', 'NanumSquareOTF', 'NanumSquare OTF', Pretendard, 'Noto Sans KR', 'Malgun Gothic', Arial, sans-serif"

APPROACHES = [
    ("eb", "EB"),
    ("wb", "WB"),
    ("nb", "NB"),
    ("sb", "SB"),
]

POLICIES = [
    {
        "key": "fixed_time",
        "label": "고정",
        "sub": "Fixed",
        "color": "#6F7D8C",
        "file_suffix": "fixed_time_eval_current.json",
    },
    {
        "key": "full_actuated",
        "label": "감응식",
        "sub": "Actuated",
        "color": "#159A74",
        "file_suffix": "full_actuated_eval_current.json",
    },
    {
        "key": "tabular_q",
        "label": "Tabular Q",
        "sub": "Q-table",
        "color": "#D95F35",
        "file_suffix": "tabular_q_500_eval_current.json",
    },
    {
        "key": "dqn",
        "label": "Tuned DQN",
        "sub": "Deep RL",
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


def load_summary(path: Path) -> dict[str, object]:
    """Load one evaluation summary JSON."""
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def load_table() -> dict[tuple[str, str], dict[str, float]]:
    """Load approach delay values for all scenario-policy pairs."""
    table: dict[tuple[str, str], dict[str, float]] = {}
    for scenario in SCENARIOS:
        for policy in POLICIES:
            path = METRICS_DIR / f"{scenario['key']}_{policy['file_suffix']}"
            summary = load_summary(path)
            approach = summary.get("approach_avg_delay_seconds") or {}
            table[(str(scenario["key"]), str(policy["key"]))] = {
                key: float(approach[key]) for key, _ in APPROACHES
            }
    return table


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
    return rgb_to_hex(
        (
            round(ar + (br - ar) * t),
            round(ag + (bg - ag) * t),
            round(ab + (bb - ab) * t),
        )
    )


def heat_color(value: float, min_value: float, max_value: float) -> str:
    """Return a green-to-red heat color for one scenario panel."""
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


def draw_pill(svg: list[str], x: float, y: float, w: float, label: str, *, fill: str, color: str) -> None:
    rect(svg, x, y, w, 30, fill=fill, stroke=fill, sw=1, rx=15)
    text(svg, x + w / 2, y + 21, label, 14, weight=850, fill=color, anchor="middle")


def scenario_values(table: dict[tuple[str, str], dict[str, float]], scenario_key: str) -> list[float]:
    """Return all cell values for one scenario."""
    values: list[float] = []
    for policy in POLICIES:
        values.extend(table[(scenario_key, str(policy["key"]))].values())
    return values


def draw_panel(
    svg: list[str],
    table: dict[tuple[str, str], dict[str, float]],
    scenario: dict[str, str],
    x: float,
    y: float,
    w: float,
    h: float,
) -> None:
    """Draw one scenario mini heatmap."""
    group_color = "#2F6FDB" if scenario["group"] == "수요 패턴" else "#159A74"
    rect(svg, x, y, w, h, fill="#F8FAFC", stroke="#CFD8E3", sw=1.8, rx=8)
    rect(svg, x, y, w, 8, fill=group_color, rx=4)
    text(svg, x + 24, y + 38, scenario["label"], 22, weight=900)
    text(svg, x + 24, y + 64, scenario["sub"], 15, weight=650, fill="#657282")
    draw_pill(svg, x + w - 136, y + 25, 104, scenario["group"], fill=group_color, color="#FFFFFF")

    table_x = x + 68
    table_y = y + 90
    label_w = 54
    cell_w = (w - 48 - label_w) / 4
    cell_h = 36

    for col_index, policy in enumerate(POLICIES):
        cx = table_x + label_w + col_index * cell_w
        text(svg, cx + cell_w / 2, table_y - 18, policy["label"], 15, weight=900, fill="#344250", anchor="middle")
        rect(svg, cx + 14, table_y - 10, cell_w - 28, 4, fill=policy["color"], rx=2)

    values = scenario_values(table, str(scenario["key"]))
    min_value = min(values)
    max_value = max(values)

    for row_index, (approach_key, approach_label) in enumerate(APPROACHES):
        cy = table_y + row_index * cell_h
        text(svg, table_x + 36, cy + 25, approach_label, 15, weight=900, fill="#344250", anchor="end")
        for col_index, policy in enumerate(POLICIES):
            cx = table_x + label_w + col_index * cell_w
            value = table[(str(scenario["key"]), str(policy["key"]))][approach_key]
            fill = heat_color(value, min_value, max_value)
            label_fill = "#FFFFFF" if luminance(fill) < 135 else "#1F2933"
            rect(svg, cx + 4, cy + 3, cell_w - 8, cell_h - 6, fill=fill, stroke="#FFFFFF", sw=1.3, rx=5)
            text(svg, cx + cell_w / 2, cy + 26, f"{value:.0f}", 16, weight=900, fill=label_fill, anchor="middle")

    spread_y = table_y + 4 * cell_h + 18
    line(svg, table_x, spread_y - 15, table_x + label_w + 4 * cell_w, spread_y - 15, stroke="#D7E0EA", sw=1.5)
    text(svg, table_x + 36, spread_y + 6, "편차", 14, weight=900, fill="#657282", anchor="end")
    for col_index, policy in enumerate(POLICIES):
        policy_values = list(table[(str(scenario["key"]), str(policy["key"]))].values())
        spread = max(policy_values) - min(policy_values)
        cx = table_x + label_w + col_index * cell_w
        text(svg, cx + cell_w / 2, spread_y + 6, f"{spread:.0f}", 15, weight=900, fill="#344250", anchor="middle")


def build_svg() -> str:
    table = load_table()

    svg: list[str] = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" '
        f'viewBox="0 0 {WIDTH} {HEIGHT}" version="1.1">',
        f'<rect x="0" y="0" width="{WIDTH}" height="{HEIGHT}" fill="#FFFFFF" />',
    ]

    text(svg, 72, 72, "접근로 형평성 분석: Approach Delay Mini Heatmap", 40, weight=900)
    text(svg, 72, 110, "셀은 접근로별 평균 지체(s), 편차는 같은 정책 안에서 최대 접근로 지체와 최소 접근로 지체의 차이", 21, fill="#5B6673")
    draw_pill(svg, 1418, 48, 310, "Approach-level fairness", fill="#1F2933", color="#FFFFFF")

    rect(svg, 72, 145, 1656, 68, fill="#F6F8FA", stroke="#D7E0EA", sw=1.6, rx=8)
    text(svg, 104, 187, "색상은 각 시나리오 내부의 상대 지체를 의미하며, 붉을수록 해당 접근로에 지체가 집중됨", 20, weight=800, fill="#26313D")
    legend_x = 1138
    legend_colors = ["#4FA87A", "#87B36F", "#F0C567", "#E4934D", "#D95F35"]
    for index, color in enumerate(legend_colors):
        rect(svg, legend_x + index * 42, 166, 42, 26, fill=color, rx=0)
    text(svg, legend_x, 204, "낮음", 14, weight=750, fill="#657282")
    text(svg, legend_x + 210, 204, "높음", 14, weight=750, fill="#657282", anchor="end")

    panel_w = 810
    panel_h = 272
    start_x = 72
    start_y = 245
    gap_x = 36
    gap_y = 28

    for index, scenario in enumerate(SCENARIOS):
        col = index % 2
        row = index // 2
        x = start_x + col * (panel_w + gap_x)
        y = start_y + row * (panel_h + gap_y)
        draw_panel(svg, table, scenario, x, y, panel_w, panel_h)

    message_y = 1142
    rect(svg, 72, message_y, 1656, 92, fill="#26313D", rx=8)
    text(svg, 104, message_y + 38, "결과 해석", 20, weight=900, fill="#FFFFFF")
    text(
        svg,
        250,
        message_y + 35,
        "Full-actuated는 S1, S2, S4, S5에서 접근로 편차가 가장 작아 평균 지체뿐 아니라 접근로 간 형평성도 안정적인 편이었다.",
        18,
        weight=750,
        fill="#FFFFFF",
    )
    text(
        svg,
        250,
        message_y + 68,
        "반면 Tabular Q는 S1, S2, S5에서 특정 접근로 지체가 크게 집중되었고, Tuned DQN도 모든 조건에서 형평성을 보장하지는 못했다.",
        18,
        weight=750,
        fill="#FFFFFF",
    )

    svg.append("</svg>")
    return "\n".join(svg)


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(build_svg(), encoding="utf-8")
    print(f"Saved approach fairness heatmap to: {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
