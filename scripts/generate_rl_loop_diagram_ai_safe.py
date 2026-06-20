"""Generate an Illustrator-friendly RL loop diagram with Tabular/DQN details."""

from __future__ import annotations

import html
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = ROOT / "outputs" / "panel_graphs"
OUTPUT_PATH = OUTPUT_DIR / "06_rl_loop_tabular_dqn_ai_safe.svg"

WIDTH = 1800
HEIGHT = 2760
FONT = "Pretendard, Noto Sans KR, Malgun Gothic, Arial, sans-serif"


def esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def attr_text(size: int, weight: str = "400", fill: str = "#26313D") -> str:
    return (
        f'font-family="{FONT}" font-size="{size}" '
        f'font-weight="{weight}" fill="{fill}"'
    )


def text(
    svg: list[str],
    x: int,
    y: int,
    content: str,
    size: int,
    weight: str = "400",
    fill: str = "#26313D",
    anchor: str = "start",
) -> None:
    svg.append(
        f'<text x="{x}" y="{y}" text-anchor="{anchor}" {attr_text(size, weight, fill)}>{esc(content)}</text>'
    )


def rect(
    svg: list[str],
    x: int,
    y: int,
    w: int,
    h: int,
    fill: str,
    stroke: str = "#CFD8E3",
    sw: int = 3,
    rx: int = 24,
) -> None:
    svg.append(
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" '
        f'stroke="{stroke}" stroke-width="{sw}" vector-effect="non-scaling-stroke"/>'
    )


def line(
    svg: list[str],
    x1: int,
    y1: int,
    x2: int,
    y2: int,
    stroke: str = "#1F2933",
    sw: int = 5,
) -> None:
    svg.append(
        f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{stroke}" '
        f'stroke-width="{sw}" stroke-linecap="round" vector-effect="non-scaling-stroke"/>'
    )


def arrow_down(svg: list[str], x: int, y1: int, y2: int) -> None:
    line(svg, x, y1, x, y2 - 18)
    svg.append(f'<polygon points="{x - 16},{y2 - 18} {x + 16},{y2 - 18} {x},{y2 + 14}" fill="#1F2933"/>')


def arrow_right(svg: list[str], x1: int, y: int, x2: int) -> None:
    line(svg, x1, y, x2 - 18, y)
    svg.append(f'<polygon points="{x2 - 18},{y - 16} {x2 - 18},{y + 16} {x2 + 14},{y}" fill="#1F2933"/>')


def draw_diamond(
    svg: list[str],
    *,
    cx: int,
    cy: int,
    w: int,
    h: int,
    fill: str,
    stroke: str,
) -> None:
    points = [
        (cx, cy - h // 2),
        (cx + w // 2, cy),
        (cx, cy + h // 2),
        (cx - w // 2, cy),
    ]
    point_text = " ".join(f"{x},{y}" for x, y in points)
    svg.append(
        f'<polygon points="{point_text}" fill="{fill}" stroke="{stroke}" '
        'stroke-width="3" vector-effect="non-scaling-stroke"/>'
    )


def draw_bullets(svg: list[str], x: int, y: int, lines: list[str], color: str) -> int:
    current_y = y
    for item in lines:
        svg.append(f'<circle cx="{x}" cy="{current_y - 6}" r="5" fill="{color}"/>')
        text(svg, x + 18, current_y, item, 22, "500", "#2F3A45")
        current_y += 34
    return current_y


def draw_box(
    svg: list[str],
    *,
    x: int,
    y: int,
    w: int,
    h: int,
    title: str,
    desc_lines: list[str],
    tabular_lines: list[str],
    dqn_lines: list[str],
    accent: str,
) -> None:
    rect(svg, x, y, w, h, "#FFFFFF", "#C9D3DF", 3, 30)
    svg.append(f'<rect x="{x}" y="{y}" width="{w}" height="14" rx="7" fill="{accent}"/>')

    text(svg, x + w // 2, y + 50, title, 33, "850", "#1F2933", "middle")

    desc_y = y + 88
    for desc in desc_lines:
        text(svg, x + w // 2, desc_y, desc, 23, "500", "#53606D", "middle")
        desc_y += 30

    divider_y = y + 142
    line(svg, x + 34, divider_y, x + w - 34, divider_y, "#E0E6ED", 3)

    col_y = divider_y + 50
    col_gap = 28
    col_w = (w - 90 - col_gap) // 2
    left_x = x + 45
    right_x = left_x + col_w + col_gap
    card_h = h - (col_y - y) + 8

    rect(svg, left_x, col_y - 34, col_w, card_h, "#F8FAFC", "#DEE6EF", 2, 18)
    rect(svg, right_x, col_y - 34, col_w, card_h, "#F8FAFC", "#DEE6EF", 2, 18)

    text(svg, left_x + 24, col_y, "Tabular Q-Learning", 25, "850", "#D95F35")
    text(svg, right_x + 24, col_y, "Tuned DQN", 25, "850", "#2F6FDB")
    draw_bullets(svg, left_x + 28, col_y + 44, tabular_lines, "#D95F35")
    draw_bullets(svg, right_x + 28, col_y + 44, dqn_lines, "#2F6FDB")


def build_svg() -> str:
    svg: list[str] = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" '
            f'viewBox="0 0 {WIDTH} {HEIGHT}" role="img" '
            'aria-label="RL signal control loop with Tabular Q-Learning and Tuned DQN implementation details" '
            'shape-rendering="geometricPrecision" text-rendering="geometricPrecision" preserveAspectRatio="xMidYMid meet">'
        ),
        f'<rect width="{WIDTH}" height="{HEIGHT}" fill="#F6F8FA"/>',
    ]

    text(svg, 900, 70, "강화학습 기반 신호제어 루프", 48, "900", "#1F2933", "middle")
    text(
        svg,
        900,
        112,
        "한 episode 안에서 상태 관측, 행동 선택, 보상 계산, Q-value 업데이트, 종료 조건 판단을 반복",
        24,
        "500",
        "#5D6A78",
        "middle",
    )
    text(
        svg,
        900,
        148,
        "DQN 최신 기준: Tuned DQN, Conservative Timing Pass",
        23,
        "800",
        "#2F6FDB",
        "middle",
    )

    box_x = 130
    box_w = 1540
    box_h = 348
    start_y = 190
    gap = 74
    center_x = box_x + box_w // 2

    boxes = [
        {
            "title": "[SUMO 환경 초기화]",
            "desc": [
                "모든 시나리오는 같은 교차로, 현시 순서, 황색/전적색 안전 조건을 사용",
                "600초 warm-up 이후 3600초 분석 구간에서 학습 및 평가 수행",
            ],
            "tabular": [
                "동일 SUMO/TraCI 환경 사용",
                "Q-table 초기화 또는 저장 모델 로드",
                "action mode: next_phase",
            ],
            "dqn": [
                "Tuned DQN checkpoint 로드",
                "6개 시나리오 500-episode 기준",
                "phase_select + next_or_max_pressure",
            ],
            "accent": "#7A869A",
        },
        {
            "title": "[상태(State) 관측]",
            "desc": [
                "State Encoder가 SUMO 관측값을 에이전트 입력 상태로 변환",
                "queue, delay, phase, imbalance, trend, progress 정보를 포함",
            ],
            "tabular": [
                "8개 이산 state tuple",
                "phase, elapsed bin, current/next/total queue",
                "EW-NS balance, shift, spillback",
            ],
            "dqn": [
                "32-dim continuous feature vector",
                "phase one-hot, elapsed green, progress",
                "queue pressure, load ratio, trend/balance",
            ],
            "accent": "#3A6EA5",
        },
        {
            "title": "[행동(Action) 선택]",
            "desc": [
                "Signal Controller가 valid actions를 만들고 에이전트가 epsilon-greedy로 선택",
                "전환 행동 선택 시 yellow 3초와 all-red 1초가 자동 적용",
            ],
            "tabular": [
                "2 actions: extend_5s / switch",
                "switch는 고정 순서의 다음 현시로 이동",
                "min/max green 기반 action masking",
            ],
            "dqn": [
                "5 actions: extend / target phase request",
                "valid: extend, sequential next, max-pressure",
                "cooldown + phase별 min/max guardrail",
            ],
            "accent": "#2A9D8F",
        },
        {
            "title": "[보상(Reward) 계산]",
            "desc": [
                "선택된 행동으로 SUMO를 진행한 뒤 변화된 교통 상태를 관측",
                "queue, delay, halt, throughput, switch cost를 기반으로 reward 계산",
            ],
            "tabular": [
                "공통 reward weight 사용",
                "queue, delay, halt, spillback, switch cost",
                "throughput 및 queue recovery bonus",
            ],
            "dqn": [
                "공통 reward에 DQN shaping 추가",
                "lost-time / short-green switch penalty",
                "hold-serving bonus와 throughput 정규화",
            ],
            "accent": "#E76F51",
        },
        {
            "title": "[Q-value 업데이트]",
            "desc": [
                "현재 보상과 다음 상태의 예상 미래 보상을 이용해 Q값을 보정",
                "업데이트 후 episode 종료 조건을 확인하고 다음 decision step 반복 여부를 결정",
            ],
            "tabular": [
                "Bellman update로 Q-table 직접 수정",
                "Q(s,a) <- Q + alpha[r + gamma maxQ' - Q]",
                "epsilon은 episode마다 감소",
            ],
            "dqn": [
                "Dueling Double DQN (192/128) 학습",
                "prioritized replay + 3-step return",
                "time-aware discount + balanced checkpoint",
            ],
            "accent": "#8A5CF6",
        },
    ]

    y_positions: list[int] = []
    current_y = start_y
    for box in boxes:
        y_positions.append(current_y)
        draw_box(
            svg,
            x=box_x,
            y=current_y,
            w=box_w,
            h=box_h,
            title=box["title"],
            desc_lines=box["desc"],
            tabular_lines=box["tabular"],
            dqn_lines=box["dqn"],
            accent=box["accent"],
        )
        current_y += box_h + gap

    for index in range(len(y_positions) - 1):
        arrow_down(svg, center_x, y_positions[index] + box_h + 10, y_positions[index + 1] - 20)

    # Termination branch after Q-value update.
    decision_cx = center_x
    decision_cy = y_positions[-1] + box_h + 142
    decision_w = 500
    decision_h = 156
    decision_top = decision_cy - decision_h // 2
    decision_bottom = decision_cy + decision_h // 2
    decision_left = decision_cx - decision_w // 2

    arrow_down(svg, center_x, y_positions[-1] + box_h + 12, decision_top - 2)
    draw_diamond(
        svg,
        cx=decision_cx,
        cy=decision_cy,
        w=decision_w,
        h=decision_h,
        fill="#FFF7ED",
        stroke="#F4A261",
    )
    text(svg, decision_cx, decision_cy - 12, "분석 구간 3600초 도달?", 29, "850", "#1F2933", "middle")
    text(svg, decision_cx, decision_cy + 24, "warm-up 이후 누적 진행 시간 기준", 21, "650", "#53606D", "middle")
    text(svg, decision_cx, decision_cy + 52, "도달 전에는 다음 decision step 반복", 20, "550", "#53606D", "middle")

    end_y = decision_bottom + 92
    end_w = 520
    end_h = 104
    end_x = center_x - end_w // 2
    text(svg, center_x + 32, decision_bottom + 42, "예", 22, "850", "#1F2933", "start")
    arrow_down(svg, center_x, decision_bottom + 18, end_y - 18)
    rect(svg, end_x, end_y, end_w, end_h, "#FFFFFF", "#C9D3DF", 3, 28)
    svg.append(f'<rect x="{end_x}" y="{end_y}" width="{end_w}" height="12" rx="6" fill="#4A5568"/>')
    text(svg, center_x, end_y + 46, "1 episode 종료", 30, "850", "#1F2933", "middle")
    text(svg, center_x, end_y + 78, "episode 보상 집계 후 다음 episode 진행", 21, "500", "#53606D", "middle")

    # Feedback loop when the termination condition is not met.
    feedback_x = 78
    state_mid_y = y_positions[1] + box_h // 2
    line(svg, decision_left, decision_cy, feedback_x, decision_cy, "#1F2933", 5)
    line(svg, feedback_x, decision_cy, feedback_x, state_mid_y, "#1F2933", 5)
    arrow_right(svg, feedback_x, state_mid_y, box_x - 16)
    text(svg, feedback_x + 20, decision_cy - 24, "아니오: 다음 decision step 반복", 22, "850", "#1F2933")

    foot_y = HEIGHT - 56
    text(
        svg,
        900,
        foot_y,
        "학습 전체에서는 위 episode 루프를 500회 반복하고, 선택된 best checkpoint를 3회 평가해 평균 성능을 산출한다.",
        24,
        "700",
        "#1F2933",
        "middle",
    )

    svg.append("</svg>")
    return "\n".join(svg)


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(build_svg(), encoding="utf-8")
    print(f"Saved RL loop diagram to: {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
