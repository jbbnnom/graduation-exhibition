"""Generate an Illustrator-friendly Q-Learning definition illustration."""

from __future__ import annotations

from html import escape
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = ROOT / "outputs" / "panel_graphs"
OUTPUT_PATH = OUTPUT_DIR / "04_q_learning_definition_illustration_ai_safe.svg"

WIDTH = 1800
HEIGHT = 1120
FONT = "Pretendard, 'Noto Sans KR', 'Malgun Gothic', Arial, sans-serif"


def attrs(**kwargs: object) -> str:
    items: list[str] = []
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
        "<text "
        + attrs(
            x=x,
            y=y,
            fill=fill,
            font_family=FONT,
            font_size=size,
            font_weight=weight,
            text_anchor=anchor,
            opacity=opacity,
        )
        + f">{escape(value)}</text>"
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
        "<rect "
        + attrs(
            x=x,
            y=y,
            width=w,
            height=h,
            rx=rx,
            fill=fill,
            stroke=stroke,
            stroke_width=sw if stroke else None,
            opacity=opacity,
            vector_effect="non-scaling-stroke" if stroke else None,
        )
        + " />"
    )


def line(
    svg: list[str],
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    *,
    stroke: str = "#26313D",
    sw: float = 3,
    dash: str | None = None,
) -> None:
    svg.append(
        "<line "
        + attrs(
            x1=x1,
            y1=y1,
            x2=x2,
            y2=y2,
            stroke=stroke,
            stroke_width=sw,
            stroke_linecap="round",
            stroke_dasharray=dash,
            vector_effect="non-scaling-stroke",
        )
        + " />"
    )


def path(
    svg: list[str],
    d: str,
    *,
    fill: str = "none",
    stroke: str | None = None,
    sw: float = 2,
    opacity: float | None = None,
) -> None:
    svg.append(
        "<path "
        + attrs(
            d=d,
            fill=fill,
            stroke=stroke,
            stroke_width=sw if stroke else None,
            stroke_linecap="round" if stroke else None,
            stroke_linejoin="round" if stroke else None,
            opacity=opacity,
            vector_effect="non-scaling-stroke" if stroke else None,
        )
        + " />"
    )


def circle(
    svg: list[str],
    cx: float,
    cy: float,
    r: float,
    *,
    fill: str,
    stroke: str | None = None,
    sw: float = 2,
    opacity: float | None = None,
) -> None:
    svg.append(
        "<circle "
        + attrs(
            cx=cx,
            cy=cy,
            r=r,
            fill=fill,
            stroke=stroke,
            stroke_width=sw if stroke else None,
            opacity=opacity,
            vector_effect="non-scaling-stroke" if stroke else None,
        )
        + " />"
    )


def arrow(svg: list[str], x1: float, y1: float, x2: float, y2: float, *, color: str = "#26313D") -> None:
    line(svg, x1, y1, x2 - 22, y2, stroke=color, sw=4)
    svg.append(f'<polygon points="{x2 - 22},{y2 - 14} {x2 - 22},{y2 + 14} {x2 + 2},{y2}" fill="{color}" />')


def down_arrow(svg: list[str], x: float, y1: float, y2: float, *, color: str = "#26313D") -> None:
    line(svg, x, y1, x, y2 - 22, stroke=color, sw=4)
    svg.append(f'<polygon points="{x - 14},{y2 - 22} {x + 14},{y2 - 22} {x},{y2 + 2}" fill="{color}" />')


def pill(svg: list[str], x: float, y: float, w: float, label: str, *, fill: str, stroke: str, color: str) -> None:
    rect(svg, x, y, w, 42, fill=fill, stroke=stroke, sw=1.6, rx=21)
    text(svg, x + w / 2, y + 28, label, 18, weight=800, fill=color, anchor="middle")


def card(svg: list[str], x: float, y: float, w: float, h: float, title: str, subtitle: str, accent: str) -> None:
    rect(svg, x, y, w, h, fill="#FFFFFF", stroke="#CFD8E3", sw=2, rx=8)
    rect(svg, x, y, w, 10, fill=accent, rx=5)
    text(svg, x + 28, y + 48, title, 28, weight=900)
    text(svg, x + 28, y + 80, subtitle, 17, weight=500, fill="#647284")


def draw_intersection(svg: list[str], x: float, y: float) -> None:
    rect(svg, x + 96, y + 18, 128, 330, fill="#E8EDF3", rx=4)
    rect(svg, x + 8, y + 116, 304, 128, fill="#E8EDF3", rx=4)
    rect(svg, x + 104, y + 126, 112, 108, fill="#D7DEE8", rx=3)
    line(svg, x + 160, y + 24, x + 160, y + 340, stroke="#FFFFFF", sw=4, dash="14 14")
    line(svg, x + 14, y + 180, x + 306, y + 180, stroke="#FFFFFF", sw=4, dash="14 14")

    # Queues: north/south is heavier in this state.
    for idx, yy in enumerate([42, 70, 98]):
        rect(svg, x + 126, y + yy, 24, 16, fill="#2F6FDB", rx=3)
        rect(svg, x + 170, y + yy, 24, 16, fill="#2F6FDB", rx=3)
        if idx < 2:
            rect(svg, x + 198, y + yy, 24, 16, fill="#8AB4E8", rx=3)

    for xx in [42, 70]:
        rect(svg, x + xx, y + 202, 24, 16, fill="#A8B5C4", rx=3)
    for xx in [242, 270]:
        rect(svg, x + xx, y + 142, 24, 16, fill="#A8B5C4", rx=3)

    circle(svg, x + 104, y + 104, 14, fill="#FFFFFF", stroke="#AFC0D3", sw=2)
    circle(svg, x + 104, y + 104, 7, fill="#159A74")
    circle(svg, x + 216, y + 256, 14, fill="#FFFFFF", stroke="#AFC0D3", sw=2)
    circle(svg, x + 216, y + 256, 7, fill="#E76F51")


def draw_state_card(svg: list[str]) -> None:
    x, y, w, h = 72, 178, 470, 514
    card(svg, x, y, w, h, "현재 상태 s_t", "교차로에서 관측한 대기열, 신호, 흐름 정보", "#3A6EA5")
    draw_intersection(svg, x + 72, y + 116)
    chip_y = y + 414
    chips = [
        ("대기열: NS 높음", "#EEF5FF", "#B8CAE4", "#245B91"),
        ("현재 신호: NS", "#F1FAF5", "#B7D9C5", "#1E6F54"),
        ("불균형: 증가", "#FFF4ED", "#F4C6B4", "#B95533"),
    ]
    chip_x = x + 34
    for label, fill, stroke, color in chips:
        pill(svg, chip_x, chip_y, 128 if label != "대기열: NS 높음" else 150, label, fill=fill, stroke=stroke, color=color)
        chip_x += 144 if label != "대기열: NS 높음" else 166


def draw_q_table(svg: list[str]) -> None:
    x, y, w, h = 622, 178, 556, 514
    card(svg, x, y, w, h, "행동별 장기 가치 Q(s_t, a)", "각 행동이 가져올 미래 누적 보상을 값으로 비교", "#D95F35")

    rect(svg, x + 34, y + 116, w - 68, 58, fill="#F5F7FA", stroke="#D8E0E8", sw=1.4, rx=6)
    text(svg, x + 60, y + 153, "가능한 행동", 18, weight=850, fill="#26313D")
    text(svg, x + 314, y + 153, "Q값", 18, weight=850, fill="#26313D", anchor="middle")
    text(svg, x + 438, y + 153, "상대 크기", 18, weight=850, fill="#26313D", anchor="middle")

    rows = [
        ("A1: 현재 녹색 연장", 38, "#7A869A"),
        ("A2: 다음 현시 전환", 52, "#2F6FDB"),
        ("A3: 혼잡축 우선", 74, "#159A74"),
    ]
    row_y = y + 194
    for label, value, color in rows:
        is_best = value == 74
        fill = "#ECF8F4" if is_best else "#FFFFFF"
        stroke = "#78BFA9" if is_best else "#D8E0E8"
        rect(svg, x + 34, row_y, w - 68, 68, fill=fill, stroke=stroke, sw=1.6, rx=6)
        if is_best:
            rect(svg, x + 34, row_y, 8, 68, fill="#159A74", rx=4)
        text(svg, x + 60, row_y + 43, label, 19, weight=850 if is_best else 650, fill="#26313D")
        text(svg, x + 314, row_y + 43, f"{value}", 25, weight=900, fill=color, anchor="middle")
        rect(svg, x + 372, row_y + 24, 128, 18, fill="#EEF2F6", rx=9)
        rect(svg, x + 372, row_y + 24, value * 1.55, 18, fill=color, rx=9)
        row_y += 82

    rect(svg, x + 54, y + 455, w - 108, 38, fill="#26313D", rx=8)
    text(svg, x + w / 2, y + 481, "가장 큰 Q값 = 장기적으로 가장 높은 누적 보상", 18, weight=850, fill="#FFFFFF", anchor="middle")


def draw_selected_action(svg: list[str]) -> None:
    x, y, w, h = 1258, 178, 470, 514
    card(svg, x, y, w, h, "행동 선택", "Q값이 가장 큰 행동을 정책으로 실행", "#159A74")

    rect(svg, x + 58, y + 126, 354, 180, fill="#F8FAFC", stroke="#D8E0E8", sw=1.6, rx=8)
    text(svg, x + 235, y + 177, "a* = argmax_a Q(s_t, a)", 30, weight=900, fill="#1F2933", anchor="middle")
    text(svg, x + 235, y + 223, "A3: 혼잡축 우선", 31, weight=900, fill="#159A74", anchor="middle")
    text(svg, x + 235, y + 262, "누적 보상 최대", 20, weight=850, fill="#53606D", anchor="middle")

    # Future reward stack.
    base_x = x + 94
    base_y = y + 382
    values = [64, 84, 112, 142]
    colors = ["#B8CAE4", "#8AB4E8", "#2F6FDB", "#159A74"]
    for idx, val in enumerate(values):
        rect(svg, base_x + idx * 68, base_y - val, 42, val, fill=colors[idx], rx=5)
        text(svg, base_x + idx * 68 + 21, base_y + 28, f"t+{idx}", 14, weight=800, fill="#647284", anchor="middle")
    line(svg, base_x - 18, base_y, base_x + 286, base_y, stroke="#AFC0D3", sw=2)
    line(svg, base_x - 18, base_y, base_x - 18, base_y - 162, stroke="#AFC0D3", sw=2)
    path(svg, f"M {base_x - 6} {base_y - 142} C {base_x + 76} {base_y - 116}, {base_x + 166} {base_y - 88}, {base_x + 280} {base_y - 42}", stroke="#159A74", sw=4)
    text(svg, x + 235, y + 432, "미래 보상까지 고려한 선택", 18, weight=850, fill="#26313D", anchor="middle")


def draw_update_loop(svg: list[str]) -> None:
    y = 760
    rect(svg, 72, y, 1656, 272, fill="#FFFFFF", stroke="#CFD8E3", sw=2, rx=8)
    rect(svg, 72, y, 1656, 10, fill="#8A5CF6", rx=5)
    text(svg, 104, y + 52, "보상과 다음 상태로 Q값 업데이트", 28, weight=900)
    text(svg, 104, y + 84, "선택 후 받은 보상 r_t와 다음 상태 s_(t+1)의 최대 Q값으로 현재 Q값을 보정합니다.", 18, weight=500, fill="#647284")

    steps = [
        ("1", "상태 관측", "s_t"),
        ("2", "행동 실행", "a_t"),
        ("3", "보상 확인", "r_t"),
        ("4", "다음 상태", "s_(t+1)"),
    ]
    start_x = 120
    step_y = y + 136
    for idx, (num, label, symbol) in enumerate(steps):
        box_x = start_x + idx * 224
        rect(svg, box_x, step_y, 170, 92, fill="#F8FAFC", stroke="#D8E0E8", sw=1.6, rx=8)
        circle(svg, box_x + 32, step_y + 34, 18, fill="#8A5CF6")
        text(svg, box_x + 32, step_y + 41, num, 18, weight=900, fill="#FFFFFF", anchor="middle")
        text(svg, box_x + 66, step_y + 35, label, 18, weight=850)
        text(svg, box_x + 66, step_y + 64, symbol, 18, weight=800, fill="#647284")
        if idx < len(steps) - 1:
            arrow(svg, box_x + 178, step_y + 46, box_x + 222, step_y + 46, color="#8A5CF6")

    formula_x = 1042
    rect(svg, formula_x, y + 124, 620, 108, fill="#F5F7FA", stroke="#D8E0E8", sw=1.6, rx=8)
    text(svg, formula_x + 28, y + 164, "Q(s,a) <- Q(s,a) + alpha [r + gamma max Q(s',a') - Q(s,a)]", 21, weight=850, fill="#1F2933")
    text(svg, formula_x + 28, y + 200, "반복할수록 상태별 행동 가치가 누적 보상 기준으로 정렬됩니다.", 17, weight=650, fill="#647284")

    path(svg, "M 1518 812 C 1635 666, 1590 520, 1486 482", stroke="#159A74", sw=4)
    svg.append('<polygon points="1478,468 1498,488 1469,496" fill="#159A74" />')


def build_svg() -> str:
    svg: list[str] = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" '
            f'viewBox="0 0 {WIDTH} {HEIGHT}" version="1.1" role="img" '
            'aria-label="Q-Learning definition illustration showing state, action Q-values, maximum cumulative reward action selection, and Q-value update" '
            'shape-rendering="geometricPrecision" text-rendering="geometricPrecision" preserveAspectRatio="xMidYMid meet">'
        ),
        f'<rect x="0" y="0" width="{WIDTH}" height="{HEIGHT}" fill="#F6F8FA" />',
    ]

    text(svg, 72, 72, "Q-Learning 정의 일러스트", 42, weight=900)
    text(
        svg,
        72,
        112,
        "현재 상태에서 각 행동의 장기적 Q값을 학습하고, 누적 보상이 가장 커지는 행동을 선택한다.",
        22,
        weight=600,
        fill="#5D6A78",
    )
    pill(svg, 1320, 52, 360, "Q(s,a) = 상태 s에서 행동 a의 장기 가치", fill="#1F2933", stroke="#1F2933", color="#FFFFFF")

    draw_state_card(svg)
    draw_q_table(svg)
    draw_selected_action(svg)

    arrow(svg, 560, 435, 608, 435, color="#26313D")
    arrow(svg, 1196, 435, 1244, 435, color="#26313D")

    text(svg, 584, 400, "Q값 계산", 17, weight=850, fill="#26313D", anchor="middle")
    text(svg, 1220, 400, "최대값 선택", 17, weight=850, fill="#26313D", anchor="middle")

    draw_update_loop(svg)

    text(
        svg,
        900,
        1076,
        "핵심: Q값은 즉시 보상만이 아니라 다음 상태에서 얻을 수 있는 미래 보상까지 반영한 행동의 장기적 가치입니다.",
        21,
        weight=800,
        fill="#26313D",
        anchor="middle",
    )

    svg.append("</svg>")
    return "\n".join(svg)


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(build_svg(), encoding="utf-8")
    print(f"Saved Q-Learning definition illustration to: {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
