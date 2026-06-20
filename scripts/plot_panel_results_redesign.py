"""Generate a redesigned panel-ready SVG results dashboard.

The chart is built as an information graphic rather than plain grouped bars:
- delay: heatmap matrix, so best/worst policies are visible at a glance
- throughput: dumbbell/slope comparison, highlighting DQN improvement over Tabular Q
- switch count: dot plot, highlighting excessive DQN switching
"""

from __future__ import annotations

import html
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = ROOT / "outputs" / "panel_graphs"
OUTPUT_PATH = OUTPUT_DIR / "05_results_dashboard_redesign.svg"

WIDTH = 1800
HEIGHT = 1180

SCENARIOS = ["Random", "Platoon", "Demand shift"]
POLICIES = ["Fixed", "Full-actuated", "Tabular Q", "DQN v3"]

DELAY = {
    "Fixed": [100.5, 89.9, 89.5],
    "Full-actuated": [86.1, 74.6, 63.1],
    "Tabular Q": [198.7, 191.0, 171.0],
    "DQN v3": [191.2, 176.7, 162.2],
}

THROUGHPUT = {
    "Tabular Q": [4849.0, 4778.0, 4606.7],
    "DQN v3": [5087.0, 5161.0, 5078.3],
}

SWITCH = {
    "Fixed": [119.0, 119.0, 119.0],
    "Full-actuated": [80.0, 89.0, 103.0],
    "DQN v3": [192.7, 190.7, 192.3],
}

COLORS = {
    "Fixed": "#7A869A",
    "Full-actuated": "#159A74",
    "Tabular Q": "#D95F35",
    "DQN v3": "#2F6FDB",
}


def esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def hex_to_rgb(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    return tuple(int(value[index : index + 2], 16) for index in (0, 2, 4))


def rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    return "#" + "".join(f"{channel:02X}" for channel in rgb)


def lerp(a: int, b: int, t: float) -> int:
    return round(a + (b - a) * t)


def blend(c1: str, c2: str, t: float) -> str:
    r1, g1, b1 = hex_to_rgb(c1)
    r2, g2, b2 = hex_to_rgb(c2)
    return rgb_to_hex((lerp(r1, r2, t), lerp(g1, g2, t), lerp(b1, b2, t)))


def delay_color(value: float) -> str:
    values = [item for values in DELAY.values() for item in values]
    min_v = min(values)
    max_v = max(values)
    ratio = (value - min_v) / (max_v - min_v)
    if ratio <= 0.5:
        return blend("#2A9D8F", "#F2C94C", ratio / 0.5)
    return blend("#F2C94C", "#E76F51", (ratio - 0.5) / 0.5)


def luminance(hex_color: str) -> float:
    r, g, b = hex_to_rgb(hex_color)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def text(
    svg: list[str],
    x: float,
    y: float,
    content: str,
    class_name: str,
    *,
    anchor: str = "start",
    fill: str | None = None,
) -> None:
    fill_attr = f' fill="{fill}"' if fill else ""
    svg.append(
        f'<text x="{x:.1f}" y="{y:.1f}" class="{class_name}" text-anchor="{anchor}"{fill_attr}>{esc(content)}</text>'
    )


def rect(
    svg: list[str],
    x: float,
    y: float,
    width: float,
    height: float,
    *,
    fill: str,
    stroke: str | None = None,
    rx: float = 0,
    opacity: float | None = None,
) -> None:
    stroke_attr = f' stroke="{stroke}" stroke-width="1.4"' if stroke else ""
    opacity_attr = f' opacity="{opacity}"' if opacity is not None else ""
    svg.append(
        f'<rect x="{x:.1f}" y="{y:.1f}" width="{width:.1f}" height="{height:.1f}" rx="{rx:.1f}" '
        f'fill="{fill}"{stroke_attr}{opacity_attr}/>'
    )


def line(
    svg: list[str],
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    *,
    stroke: str = "#AEB8C4",
    width: float = 1,
    dash: str | None = None,
) -> None:
    dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
    svg.append(
        f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
        f'stroke="{stroke}" stroke-width="{width}"{dash_attr}/>'
    )


def circle(svg: list[str], cx: float, cy: float, r: float, *, fill: str, stroke: str = "#FFFFFF") -> None:
    svg.append(
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="{fill}" stroke="{stroke}" stroke-width="3"/>'
    )


def panel(svg: list[str], x: float, y: float, w: float, h: float) -> None:
    rect(svg, x, y, w, h, fill="#FFFFFF", stroke="#DAE2EA", rx=20)


def draw_delay_heatmap(svg: list[str], x: float, y: float, w: float, h: float) -> None:
    panel(svg, x, y, w, h)
    text(svg, x + 28, y + 42, "1. 평균 지체 Heatmap", "panel-title")
    text(svg, x + 28, y + 70, "낮을수록 좋음 · 색이 초록에 가까울수록 지체가 낮음", "panel-note")

    label_w = 155
    grid_x = x + 34 + label_w
    grid_y = y + 112
    cell_w = (w - 68 - label_w) / len(POLICIES)
    cell_h = 82

    for col_index, policy in enumerate(POLICIES):
        cx = grid_x + col_index * cell_w + cell_w / 2
        text(svg, cx, grid_y - 22, policy, "axis-label", anchor="middle")

    for row_index, scenario in enumerate(SCENARIOS):
        row_y = grid_y + row_index * cell_h
        text(svg, x + 34, row_y + 49, scenario, "axis-label")
        row_values = [DELAY[policy][row_index] for policy in POLICIES]
        best = min(row_values)

        for col_index, policy in enumerate(POLICIES):
            value = DELAY[policy][row_index]
            cell_x = grid_x + col_index * cell_w
            color = delay_color(value)
            rect(svg, cell_x + 5, row_y + 5, cell_w - 10, cell_h - 10, fill=color, rx=14)
            label_fill = "#FFFFFF" if luminance(color) < 145 else "#1F2933"
            text(svg, cell_x + cell_w / 2, row_y + 51, f"{value:.1f}", "heat-value", anchor="middle", fill=label_fill)
            if value == best:
                rect(svg, cell_x + 16, row_y + 13, 60, 23, fill="#173F35", rx=11, opacity=0.9)
                text(svg, cell_x + 46, row_y + 30, "BEST", "mini-pill", anchor="middle", fill="#FFFFFF")


def x_scale(value: float, min_v: float, max_v: float, x: float, w: float) -> float:
    return x + ((value - min_v) / (max_v - min_v)) * w


def draw_throughput_dumbbell(svg: list[str], x: float, y: float, w: float, h: float) -> None:
    panel(svg, x, y, w, h)
    text(svg, x + 28, y + 42, "2. 처리교통량 개선", "panel-title")
    text(svg, x + 28, y + 70, "Tabular Q에서 DQN v3로 갈 때 처리량이 얼마나 늘었는지 표시", "panel-note")

    plot_x = x + 178
    plot_y = y + 125
    plot_w = w - 260
    min_v = 4400
    max_v = 5300

    for tick in [4400, 4600, 4800, 5000, 5200]:
        tx = x_scale(tick, min_v, max_v, plot_x, plot_w)
        line(svg, tx, plot_y - 20, tx, plot_y + 210, stroke="#E1E7EE", width=1)
        text(svg, tx, plot_y + 245, f"{tick}", "tick", anchor="middle")

    text(svg, plot_x + plot_w, plot_y + 285, "처리교통량 (대)", "axis-label", anchor="end")

    for row_index, scenario in enumerate(SCENARIOS):
        cy = plot_y + row_index * 82
        tab = THROUGHPUT["Tabular Q"][row_index]
        dqn = THROUGHPUT["DQN v3"][row_index]
        x1 = x_scale(tab, min_v, max_v, plot_x, plot_w)
        x2 = x_scale(dqn, min_v, max_v, plot_x, plot_w)

        text(svg, x + 34, cy + 6, scenario, "axis-label")
        line(svg, x1, cy, x2, cy, stroke="#A9B7C6", width=8)
        line(svg, x1, cy, x2, cy, stroke="#2F6FDB", width=3)
        circle(svg, x1, cy, 10, fill=COLORS["Tabular Q"])
        circle(svg, x2, cy, 12, fill=COLORS["DQN v3"])
        text(svg, x1, cy - 22, f"{tab:.0f}", "value-small", anchor="middle")
        text(svg, x2, cy - 22, f"{dqn:.0f}", "value-small", anchor="middle")
        rect(svg, x2 + 20, cy - 18, 92, 34, fill="#EAF3FF", rx=17)
        text(svg, x2 + 66, cy + 5, f"+{dqn - tab:.0f}", "delta-text", anchor="middle")

    legend_y = y + h - 44
    circle(svg, x + 38, legend_y, 8, fill=COLORS["Tabular Q"])
    text(svg, x + 54, legend_y + 5, "Tabular Q", "legend")
    circle(svg, x + 158, legend_y, 8, fill=COLORS["DQN v3"])
    text(svg, x + 174, legend_y + 5, "DQN v3", "legend")


def draw_switch_dotplot(svg: list[str], x: float, y: float, w: float, h: float) -> None:
    panel(svg, x, y, w, h)
    text(svg, x + 28, y + 42, "3. 신호전환 횟수", "panel-title")
    text(svg, x + 28, y + 70, "전환이 많을수록 황색·전적색 손실시간이 커질 수 있음", "panel-note")

    plot_x = x + 164
    plot_y = y + 125
    plot_w = w - 238
    min_v = 60
    max_v = 210

    for tick in [80, 120, 160, 200]:
        tx = x_scale(tick, min_v, max_v, plot_x, plot_w)
        line(svg, tx, plot_y - 20, tx, plot_y + 210, stroke="#E1E7EE", width=1)
        text(svg, tx, plot_y + 245, f"{tick}", "tick", anchor="middle")

    for row_index, scenario in enumerate(SCENARIOS):
        cy = plot_y + row_index * 82
        text(svg, x + 34, cy + 6, scenario, "axis-label")
        line(svg, plot_x, cy, plot_x + plot_w, cy, stroke="#ECF0F4", width=2)
        for policy in ["Full-actuated", "Fixed", "DQN v3"]:
            value = SWITCH[policy][row_index]
            px = x_scale(value, min_v, max_v, plot_x, plot_w)
            circle(svg, px, cy, 11 if policy == "DQN v3" else 9, fill=COLORS[policy])
            text(svg, px, cy - 20, f"{value:.0f}", "value-small", anchor="middle")

    text(svg, plot_x + plot_w, plot_y + 285, "신호전환 횟수 (회)", "axis-label", anchor="end")

    legend_y = y + h - 44
    lx = x + 38
    for policy in ["Full-actuated", "Fixed", "DQN v3"]:
        circle(svg, lx, legend_y, 8, fill=COLORS[policy])
        text(svg, lx + 16, legend_y + 5, policy, "legend")
        lx += 142 if policy != "Full-actuated" else 180


def draw_takeaway(svg: list[str], x: float, y: float, w: float, h: float) -> None:
    panel(svg, x, y, w, h)
    text(svg, x + 30, y + 42, "Key Takeaways", "panel-title")
    text(svg, x + 30, y + 70, "그래프를 읽는 핵심 메시지", "panel-note")

    cards = [
        ("3/3", "Full-actuated", "모든 시나리오에서 평균 지체 최저", "#E9F7F2", "#159A74"),
        ("+364", "DQN v3", "Tabular Q 대비 평균 처리량 증가", "#EAF3FF", "#2F6FDB"),
        ("≈192", "DQN v3", "평균 전환 횟수로 손실시간 위험", "#FFF3EA", "#D95F35"),
    ]

    card_y = y + 104
    for value, label, desc, fill, accent in cards:
        rect(svg, x + 30, card_y, w - 60, 88, fill=fill, rx=18)
        text(svg, x + 58, card_y + 50, value, "big-number", fill=accent)
        text(svg, x + 190, card_y + 34, label, "take-label")
        text(svg, x + 190, card_y + 62, desc, "take-desc")
        card_y += 108

    rect(svg, x + 30, y + h - 112, w - 60, 78, fill="#F4F6F8", rx=18)
    text(svg, x + 58, y + h - 75, "결론", "take-label")
    text(svg, x + 114, y + h - 82, "DQN은 Tabular보다 개선됐지만,", "take-desc")
    text(svg, x + 114, y + h - 56, "현재 조건에서는 Full-actuated가 가장 안정적", "take-desc")


def build_svg() -> str:
    svg: list[str] = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" viewBox="0 0 {WIDTH} {HEIGHT}" role="img" aria-label="Panel results dashboard">',
        "<style>",
        "text { font-family: Pretendard, 'Noto Sans KR', 'Malgun Gothic', Arial, sans-serif; }",
        ".title { font-size: 42px; font-weight: 850; fill: #1F2933; }",
        ".subtitle { font-size: 20px; fill: #56616F; }",
        ".panel-title { font-size: 25px; font-weight: 850; fill: #1F2933; }",
        ".panel-note { font-size: 15px; fill: #66717F; }",
        ".axis-label { font-size: 16px; font-weight: 750; fill: #2F3A45; }",
        ".tick { font-size: 13px; fill: #73808E; }",
        ".legend { font-size: 14px; fill: #344250; }",
        ".heat-value { font-size: 24px; font-weight: 850; }",
        ".mini-pill { font-size: 11px; font-weight: 900; letter-spacing: 0.3px; }",
        ".value-small { font-size: 13px; font-weight: 800; fill: #2F3A45; }",
        ".delta-text { font-size: 14px; font-weight: 900; fill: #2F6FDB; }",
        ".big-number { font-size: 38px; font-weight: 900; }",
        ".take-label { font-size: 18px; font-weight: 850; fill: #1F2933; }",
        ".take-desc { font-size: 16px; fill: #4E5C6B; }",
        "</style>",
        f'<rect width="{WIDTH}" height="{HEIGHT}" fill="#F6F8FA"/>',
        '<defs>',
        '<filter id="shadow" x="-10%" y="-10%" width="120%" height="130%">',
        '<feDropShadow dx="0" dy="8" stdDeviation="8" flood-color="#1F2933" flood-opacity="0.08"/>',
        "</filter>",
        "</defs>",
    ]

    text(svg, 70, 64, "Signal Control Strategy Results", "title")
    text(
        svg,
        70,
        98,
        "시나리오별 성능 비교: 평균 지체 · 처리교통량 · 신호전환 횟수",
        "subtitle",
    )
    rect(svg, 1430, 44, 300, 56, fill="#FFFFFF", stroke="#DAE2EA", rx=18)
    text(svg, 1580, 79, "Green = better delay", "legend", anchor="middle")

    draw_delay_heatmap(svg, 70, 140, 1070, 430)
    draw_takeaway(svg, 1170, 140, 560, 430)
    draw_throughput_dumbbell(svg, 70, 610, 800, 430)
    draw_switch_dotplot(svg, 930, 610, 800, 430)

    text(
        svg,
        70,
        1100,
        "Note. 평균 지체는 낮을수록, 처리교통량은 높을수록 좋다. 전환 횟수는 제어 반응성을 보여주지만, 과도하면 황색·전적색 손실시간을 증가시킬 수 있다.",
        "subtitle",
    )
    svg.append("</svg>")
    return "\n".join(svg)


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(build_svg(), encoding="utf-8")
    print(f"Saved redesigned dashboard to: {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
