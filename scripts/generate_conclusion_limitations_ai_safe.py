"""Generate an Illustrator-friendly conclusion/limitations infographic SVG."""

from __future__ import annotations

import html
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = ROOT / "outputs" / "panel_graphs"
OUTPUT_PATH = OUTPUT_DIR / "07_conclusion_limitations_ai_safe.svg"

WIDTH = 1800
HEIGHT = 1280
FONT = "'나눔스퀘어 OTF', 'NanumSquareOTF', 'NanumSquare OTF', Pretendard, 'Noto Sans KR', 'Malgun Gothic', Arial, sans-serif"


def esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def text_attr(size: int, weight: str = "400", fill: str = "#26313D") -> str:
    return (
        f'font-family="{FONT}" font-size="{size}" '
        f'font-weight="{weight}" fill="{fill}"'
    )


def text(svg: list[str], x: int, y: int, value: str, size: int, weight: str = "400", fill: str = "#26313D", anchor: str = "start") -> None:
    svg.append(
        f'<text x="{x}" y="{y}" text-anchor="{anchor}" {text_attr(size, weight, fill)}>{esc(value)}</text>'
    )


def wrapped_text(svg: list[str], x: int, y: int, lines: list[str], size: int, weight: str = "400", fill: str = "#26313D", line_gap: int = 30, anchor: str = "start") -> int:
    current_y = y
    for line in lines:
        text(svg, x, current_y, line, size, weight, fill, anchor)
        current_y += line_gap
    return current_y


def rect(svg: list[str], x: int, y: int, w: int, h: int, fill: str, stroke: str = "#D7E0EA", sw: int = 3, rx: int = 24) -> None:
    svg.append(
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" '
        f'stroke="{stroke}" stroke-width="{sw}" vector-effect="non-scaling-stroke"/>'
    )


def line(svg: list[str], x1: int, y1: int, x2: int, y2: int, stroke: str = "#1F2933", sw: int = 4) -> None:
    svg.append(
        f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{stroke}" '
        f'stroke-width="{sw}" stroke-linecap="round" vector-effect="non-scaling-stroke"/>'
    )


def arrow(svg: list[str], x1: int, y1: int, x2: int, y2: int, stroke: str = "#1F2933", sw: int = 4) -> None:
    line(svg, x1, y1, x2 - 20, y2, stroke, sw)
    svg.append(f'<polygon points="{x2 - 20},{y2 - 14} {x2 - 20},{y2 + 14} {x2 + 8},{y2}" fill="{stroke}"/>')


def pill(svg: list[str], x: int, y: int, w: int, label: str, fill: str, color: str = "#FFFFFF") -> None:
    rect(svg, x, y, w, 38, fill, fill, 2, 19)
    text(svg, x + w // 2, y + 26, label, 18, "850", color, "middle")


def icon_circle(svg: list[str], cx: int, cy: int, r: int, fill: str, label: str) -> None:
    svg.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{fill}" stroke="#FFFFFF" stroke-width="4"/>')
    text(svg, cx, cy + 12, label, 36, "900", "#FFFFFF", "middle")


def draw_result_card(svg: list[str], x: int, y: int, w: int, h: int, number: str, title: str, lines: list[str], accent: str) -> None:
    rect(svg, x, y, w, h, "#FFFFFF", "#D7E0EA", 3, 24)
    rect(svg, x, y, w, 12, accent, accent, 2, 6)
    icon_circle(svg, x + 54, y + 70, 34, accent, number)
    text(svg, x + 105, y + 58, title, 26, "850", "#1F2933")
    wrapped_text(svg, x + 105, y + 94, lines, 20, "500", "#53606D", 28)


def draw_limit_item(svg: list[str], x: int, y: int, title: str, body: str, accent: str) -> None:
    svg.append(f'<circle cx="{x + 14}" cy="{y + 13}" r="9" fill="{accent}"/>')
    text(svg, x + 34, y + 20, title, 21, "850", "#1F2933")
    text(svg, x + 34, y + 50, body, 18, "500", "#53606D")


def draw_future_step(svg: list[str], x: int, y: int, w: int, number: str, title: str, body: str, accent: str) -> None:
    rect(svg, x, y, w, 118, "#FFFFFF", "#D7E0EA", 3, 22)
    rect(svg, x + 22, y + 25, 44, 44, accent, accent, 2, 22)
    text(svg, x + 44, y + 56, number, 21, "900", "#FFFFFF", "middle")
    text(svg, x + 84, y + 44, title, 21, "850", "#1F2933")
    text(svg, x + 84, y + 76, body, 17, "500", "#53606D")


def build_svg() -> str:
    svg: list[str] = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" '
            f'viewBox="0 0 {WIDTH} {HEIGHT}" role="img" '
            'aria-label="Conclusion limitations and future work infographic" '
            'shape-rendering="geometricPrecision" text-rendering="geometricPrecision" preserveAspectRatio="xMidYMid meet">'
        ),
        f'<rect width="{WIDTH}" height="{HEIGHT}" fill="#F6F8FA"/>',
    ]

    text(svg, 70, 72, "Conclusion & Limitations", 46, "900", "#1F2933")
    text(svg, 70, 112, "공정 seed 재평가 이후의 핵심 결론, 해석, 한계, 향후 개선 방향", 23, "500", "#5D6A78")
    pill(svg, 1390, 54, 330, "Scenario-based SUMO Study", "#1F2933")

    # Top conclusion strip.
    rect(svg, 70, 150, 1660, 116, "#FFFFFF", "#D7E0EA", 3, 26)
    text(svg, 110, 202, "핵심 결론", 26, "900", "#159A74")
    wrapped_text(
        svg,
        260,
        192,
        [
            "강화학습 제어가 항상 우수하다는 결론이 아니라,",
            "동일 seed 평가 조건에서 수요 패턴과 교통량 수준별로 적합한 제어전략이 달라짐을 확인했다.",
        ],
        25,
        "750",
        "#1F2933",
        34,
    )

    # Result cards.
    draw_result_card(
        svg,
        70,
        308,
        520,
        210,
        "1",
        "조건별 최적 전략 분리",
        ["S1-S4: Full-actuated 우세", "S5: Tuned DQN 최저 지체", "S6: Fixed-time 최저 지체"],
        "#159A74",
    )
    draw_result_card(
        svg,
        640,
        308,
        520,
        210,
        "2",
        "Tuned DQN의 유효 구간",
        ["S1-S5에서 Tabular 대비 지체 개선", "S5에서 76.882s와 최고 throughput", "S6에서는 Tabular·Fixed보다 불리"],
        "#2F6FDB",
    )
    draw_result_card(
        svg,
        1210,
        308,
        520,
        210,
        "3",
        "Demand swap 적응성",
        ["회복시간: Full 0s, Tuned DQN 10s", "Tabular 140s, Fixed-time 540s", "방향 전환과 queue 억제를 함께 해석"],
        "#D95F35",
    )

    # Mechanism flow.
    rect(svg, 70, 560, 1060, 250, "#FFFFFF", "#D7E0EA", 3, 26)
    text(svg, 110, 610, "성능 차이가 발생한 원인", 27, "900", "#1F2933")
    text(svg, 110, 642, "전환 손실뿐 아니라 수요 수준에 맞는 녹색시간 배분과 유지시간 조절이 결과를 좌우함", 19, "500", "#5D6A78")

    flow_y = 710
    labels = [
        ("수요 패턴·교통량", "#159A74"),
        ("녹색시간 배분", "#2F6FDB"),
        ("전환·유지시간", "#F2A03D"),
        ("지체·queue 변화", "#D95F35"),
    ]
    node_x = [150, 390, 650, 910]
    for index, (label, color) in enumerate(labels):
        rect(svg, node_x[index], flow_y - 42, 170, 84, "#FFF8F4" if index != 2 else "#F4F6F8", color, 3, 20)
        text(svg, node_x[index] + 85, flow_y + 8, label, 20, "850", "#1F2933", "middle")
        if index < len(labels) - 1:
            arrow(svg, node_x[index] + 178, flow_y, node_x[index + 1] - 18, flow_y, "#1F2933", 4)

    # Scope / limitations.
    rect(svg, 1180, 560, 550, 250, "#FFFFFF", "#D7E0EA", 3, 26)
    text(svg, 1220, 610, "연구 범위와 한계", 27, "900", "#1F2933")
    draw_limit_item(svg, 1220, 654, "통제 시뮬레이션", "현장 교통량 보정 실증 연구는 아님", "#7A869A")
    draw_limit_item(svg, 1220, 724, "단일 독립교차로", "연동, offset, 네트워크 혼잡 전파 미반영", "#7A869A")
    draw_limit_item(svg, 1220, 794, "학습 seed 민감도", "평가 seed는 통제, 학습 반복성은 별도 검증 필요", "#7A869A")

    # Future work.
    rect(svg, 70, 854, 1660, 330, "#EEF3F8", "#D7E0EA", 3, 26)
    text(svg, 110, 908, "향후 개선 방향", 30, "900", "#1F2933")
    text(svg, 110, 940, "학습 정책의 안정성과 일반화 가능성을 높이기 위한 다음 단계", 20, "500", "#5D6A78")

    draw_future_step(svg, 110, 990, 370, "01", "전환·유지 reward", "yellow/all-red와 short hold 비용 반영", "#D95F35")
    draw_future_step(svg, 515, 990, 370, "02", "행동공간 개선", "목표 녹색시간 또는 hold-duration 행동 추가", "#2F6FDB")
    draw_future_step(svg, 920, 990, 370, "03", "검지기형 feature", "도착률·방출률·녹색 유지 효과 반영", "#159A74")
    draw_future_step(svg, 1325, 990, 365, "04", "일반화 검증", "학습 seed·수요 전환 시점 민감도 분석", "#8A5CF6")

    text(svg, 900, 1238, "요약: S1-S4는 Full-actuated, S5는 Tuned DQN, S6는 Fixed-time이 유리하며 핵심은 조건부 전략 선택과 일반화 검증", 22, "850", "#1F2933", "middle")

    svg.append("</svg>")
    return "\n".join(svg)


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(build_svg(), encoding="utf-8")
    print(f"Saved conclusion infographic to: {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
