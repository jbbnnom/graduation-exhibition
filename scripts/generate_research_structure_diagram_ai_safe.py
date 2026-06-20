"""Generate an Illustrator-friendly research structure diagram for the panel."""

from __future__ import annotations

from html import escape
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = ROOT / "outputs" / "panel_graphs"
OUTPUT_PATH = OUTPUT_DIR / "00_research_structure_diagram_ai_safe.svg"

WIDTH = 1800
HEIGHT = 860
FONT = "'나눔스퀘어 OTF', 'NanumSquareOTF', 'NanumSquare OTF', Pretendard, 'Noto Sans KR', 'Malgun Gothic', Arial, sans-serif"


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
    svg.append(
        f"<text {attribute_text}>{escape(value)}</text>"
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
    svg.append(
        f"<rect {attribute_text} />"
    )


def line(
    svg: list[str],
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    *,
    stroke: str = "#1F2933",
    sw: float = 3,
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
    svg.append(
        f"<line {attribute_text} />"
    )


def arrow(svg: list[str], x1: float, y1: float, x2: float, y2: float, *, color: str = "#26313D") -> None:
    """Draw a horizontal arrow using a line and polygon head."""
    head = 16
    if x2 >= x1:
        line(svg, x1, y1, x2 - head, y2, stroke=color, sw=3)
        points = f"{x2 - head},{y2 - 10} {x2 - head},{y2 + 10} {x2 + 2},{y2}"
    else:
        line(svg, x1, y1, x2 + head, y2, stroke=color, sw=3)
        points = f"{x2 + head},{y2 - 10} {x2 + head},{y2 + 10} {x2 - 2},{y2}"
    svg.append(f'<polygon points="{points}" fill="{color}" />')


def pill(svg: list[str], x: float, y: float, w: float, label: str, *, fill: str, stroke: str, color: str) -> None:
    rect(svg, x, y, w, 40, fill=fill, stroke=stroke, sw=1.6, rx=20)
    text(svg, x + w / 2, y + 27, label, 18, weight=750, fill=color, anchor="middle")


def card_title(svg: list[str], x: float, y: float, label: str, color: str) -> None:
    svg.append(f'<circle cx="{x}" cy="{y - 8}" r="8" fill="{color}" />')
    text(svg, x + 20, y, label, 24, weight=850)


def draw_random_icon(svg: list[str], x: float, y: float, color: str) -> None:
    for cx, cy, r in [(x, y, 5), (x + 18, y - 10, 4), (x + 34, y + 3, 5), (x + 12, y + 14, 3.5)]:
        svg.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{color}" />')


def draw_platoon_icon(svg: list[str], x: float, y: float, color: str) -> None:
    for i in range(3):
        rect(svg, x + i * 18, y - 10, 13, 20, fill=color, rx=3)
    line(svg, x - 6, y + 18, x + 56, y + 18, stroke=color, sw=2)


def draw_swap_icon(svg: list[str], x: float, y: float, color: str) -> None:
    arrow(svg, x - 4, y - 11, x + 50, y - 11, color=color)
    arrow(svg, x + 50, y + 11, x - 4, y + 11, color=color)


def draw_level_icon(svg: list[str], x: float, y: float, color: str, level: int) -> None:
    heights = [14, 24, 34]
    for i, h in enumerate(heights):
        fill = color if i < level else "#D8E0E8"
        rect(svg, x + i * 17, y + 18 - h, 11, h, fill=fill, rx=2)


def draw_clock_icon(svg: list[str], x: float, y: float, color: str) -> None:
    svg.append(f'<circle cx="{x}" cy="{y}" r="20" fill="#FFFFFF" stroke="{color}" stroke-width="3" />')
    line(svg, x, y, x, y - 12, stroke=color, sw=3)
    line(svg, x, y, x + 11, y + 7, stroke=color, sw=3)


def draw_sensor_icon(svg: list[str], x: float, y: float, color: str) -> None:
    svg.append(f'<circle cx="{x}" cy="{y}" r="7" fill="{color}" />')
    for r in [15, 24]:
        svg.append(
            f'<path d="M {x - r} {y} A {r} {r} 0 0 1 {x + r} {y}" '
            f'fill="none" stroke="{color}" stroke-width="3" stroke-linecap="round" />'
        )


def draw_table_icon(svg: list[str], x: float, y: float, color: str) -> None:
    rect(svg, x - 24, y - 20, 48, 40, fill="#FFFFFF", stroke=color, sw=3, rx=4)
    line(svg, x - 8, y - 20, x - 8, y + 20, stroke=color, sw=2)
    line(svg, x + 8, y - 20, x + 8, y + 20, stroke=color, sw=2)
    line(svg, x - 24, y - 7, x + 24, y - 7, stroke=color, sw=2)
    line(svg, x - 24, y + 7, x + 24, y + 7, stroke=color, sw=2)


def draw_network_icon(svg: list[str], x: float, y: float, color: str) -> None:
    points = [(x - 24, y - 14), (x - 24, y + 14), (x, y), (x + 24, y - 14), (x + 24, y + 14)]
    for a, b in [(0, 2), (1, 2), (2, 3), (2, 4)]:
        line(svg, points[a][0], points[a][1], points[b][0], points[b][1], stroke=color, sw=2)
    for cx, cy in points:
        svg.append(f'<circle cx="{cx}" cy="{cy}" r="6" fill="{color}" />')


def scenario_card(
    svg: list[str],
    x: float,
    y: float,
    title: str,
    subtitle: str,
    accent: str,
    icon: str,
    level: int = 0,
) -> None:
    rect(svg, x, y, 285, 78, fill="#FFFFFF", stroke="#D6DEE8", sw=1.6, rx=8)
    rect(svg, x, y, 7, 78, fill=accent, rx=4)
    icon_x = x + 42
    icon_y = y + 39
    if icon == "random":
        draw_random_icon(svg, icon_x - 12, icon_y, accent)
    elif icon == "platoon":
        draw_platoon_icon(svg, icon_x - 20, icon_y, accent)
    elif icon == "swap":
        draw_swap_icon(svg, icon_x - 24, icon_y, accent)
    elif icon == "level":
        draw_level_icon(svg, icon_x - 24, icon_y, accent, level)
    text(svg, x + 82, y + 32, title, 20, weight=820)
    text(svg, x + 82, y + 58, subtitle, 15, weight=500, fill="#657282")


def policy_card(svg: list[str], x: float, y: float, title: str, subtitle: str, accent: str, icon: str) -> None:
    rect(svg, x, y, 340, 76, fill="#FFFFFF", stroke="#D6DEE8", sw=1.6, rx=8)
    rect(svg, x, y, 340, 8, fill=accent, rx=4)
    icon_x = x + 50
    icon_y = y + 43
    if icon == "clock":
        draw_clock_icon(svg, icon_x, icon_y, accent)
    elif icon == "sensor":
        draw_sensor_icon(svg, icon_x, icon_y + 3, accent)
    elif icon == "table":
        draw_table_icon(svg, icon_x, icon_y, accent)
    else:
        draw_network_icon(svg, icon_x, icon_y, accent)
    text(svg, x + 92, y + 35, title, 21, weight=850)
    text(svg, x + 92, y + 59, subtitle, 15, weight=500, fill="#657282")


def metric_item(svg: list[str], x: float, y: float, label: str, detail: str, accent: str) -> None:
    rect(svg, x, y, 360, 58, fill="#FFFFFF", stroke="#D6DEE8", sw=1.4, rx=8)
    svg.append(f'<circle cx="{x + 28}" cy="{y + 29}" r="10" fill="{accent}" />')
    text(svg, x + 50, y + 27, label, 18, weight=820)
    text(svg, x + 50, y + 48, detail, 13, weight=500, fill="#657282")


def build_svg() -> str:
    svg: list[str] = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" '
        f'viewBox="0 0 {WIDTH} {HEIGHT}" version="1.1">',
        '<rect x="0" y="0" width="1800" height="860" fill="#FFFFFF" />',
    ]

    # Title and scope.
    text(svg, 72, 72, "Research Structure Diagram", 40, weight=900)
    text(svg, 72, 108, "통제된 SUMO 환경에서 6개 시나리오와 4개 신호제어 전략을 동일 평가 파이프라인으로 비교", 21, fill="#5B6673")
    pill(svg, 1395, 48, 330, "6 Scenarios × 4 Controllers", fill="#1F2933", stroke="#1F2933", color="#FFFFFF")

    rect(svg, 72, 138, 1656, 72, fill="#F5F7FA", stroke="#D8E0E8", sw=1.6, rx=8)
    text(svg, 104, 180, "Controlled constants", 21, weight=850, fill="#26313D")
    constants = [
        "same intersection geometry",
        "same phase order",
        "same yellow / all-red safety",
        "same 5-seed evaluation",
    ]
    chip_x = 365
    for label in constants:
        pill(svg, chip_x, 154, 270, label, fill="#FFFFFF", stroke="#C9D3DF", color="#344250")
        chip_x += 300

    # Main panels.
    rect(svg, 72, 245, 700, 500, fill="#F8FAFC", stroke="#CFD8E3", sw=2, rx=8)
    rect(svg, 830, 245, 430, 500, fill="#F8FAFC", stroke="#CFD8E3", sw=2, rx=8)
    rect(svg, 1310, 245, 418, 500, fill="#F8FAFC", stroke="#CFD8E3", sw=2, rx=8)

    card_title(svg, 112, 296, "Scenario Set", "#2F6FDB")
    text(svg, 112, 326, "수요 패턴 3개 + 교통량 수준 3개", 17, fill="#657282")

    rect(svg, 112, 360, 300, 326, fill="#EEF5FF", stroke="#B8CAE4", sw=1.4, rx=8)
    text(svg, 138, 400, "Demand-pattern scenarios", 20, weight=850, fill="#245B91")
    scenario_card(svg, 122, 425, "S1 Random arrivals", "congested demand", "#2F6FDB", "random")
    scenario_card(svg, 122, 515, "S2 Platooned mainline", "clustered EW flow", "#2F6FDB", "platoon")
    scenario_card(svg, 122, 605, "S3 Demand swap", "EW → NS at 2400s", "#2F6FDB", "swap")

    rect(svg, 438, 360, 294, 326, fill="#F1FAF5", stroke="#B7D9C5", sw=1.4, rx=8)
    text(svg, 464, 400, "Traffic-level scenarios", 20, weight=850, fill="#1E6F54")
    scenario_card(svg, 448, 425, "S4 Congested", "v/c ≥ 0.9", "#159A74", "level", 3)
    scenario_card(svg, 448, 515, "S5 Moderate", "v/c = 0.77", "#159A74", "level", 2)
    scenario_card(svg, 448, 605, "S6 Light", "v/c = 0.68", "#159A74", "level", 1)

    arrow(svg, 782, 495, 825, 495)

    card_title(svg, 870, 296, "Control Strategies", "#D95F35")
    text(svg, 870, 326, "각 시나리오를 네 가지 신호제어 방식으로 평가", 17, fill="#657282")
    policy_card(svg, 875, 360, "Fixed-time", "document-based timing", "#6F7D8C", "clock")
    policy_card(svg, 875, 450, "Full-actuated", "detector responsive baseline", "#159A74", "sensor")
    policy_card(svg, 875, 540, "Tabular Q-Learning", "discrete state-action table", "#D95F35", "table")
    policy_card(svg, 875, 630, "Tuned DQN", "conservative timing pass", "#2F6FDB", "network")

    rect(svg, 895, 270, 300, 48, fill="#FFFFFF", stroke="#D6DEE8", sw=1.4, rx=8)
    text(svg, 1045, 302, "24 policy averages", 20, weight=850, fill="#26313D", anchor="middle")

    arrow(svg, 1268, 495, 1306, 495)

    card_title(svg, 1350, 296, "Panel Analysis Outputs", "#8A5CF6")
    text(svg, 1350, 326, "원시 결과를 해석 중심 지표로 재구성", 17, fill="#657282")
    metric_item(svg, 1340, 365, "Winner table", "best delay per scenario", "#159A74")
    metric_item(svg, 1340, 435, "Improvement rates", "vs fixed-time and actuated baselines", "#2F6FDB")
    metric_item(svg, 1340, 505, "Stability", "repeated-run variation", "#7A869A")
    metric_item(svg, 1340, 575, "Adaptability", "demand-swap time-series response", "#D95F35")
    metric_item(svg, 1340, 645, "Fairness & operation", "approach delay, green ratio, switch count", "#8A5CF6")

    # Bottom interpretation strip.
    rect(svg, 72, 778, 1656, 48, fill="#26313D", rx=8)
    text(
        svg,
        900,
        809,
        "Interpretation path: scenario winner → improvement size → stability → adaptability → approach fairness → signal operation",
        20,
        weight=800,
        fill="#FFFFFF",
        anchor="middle",
    )

    svg.append("</svg>")
    return "\n".join(svg)


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(build_svg(), encoding="utf-8")
    print(f"Saved research structure diagram to: {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
