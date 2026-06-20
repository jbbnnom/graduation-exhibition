"""Generate an SVG summary table for RL state, action, and reward design."""

from __future__ import annotations

import html
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = ROOT / "outputs" / "panel_graphs"
OUTPUT_PATH = OUTPUT_DIR / "04_rl_state_action_reward_summary.svg"


WIDTH = 1600
HEIGHT = 1880
MARGIN_X = 72
TOP = 56
BOTTOM = 64


def esc(value: object) -> str:
    """Escape a value for SVG text output."""
    return html.escape(str(value), quote=True)


def wrap_text(text: str, max_chars: int) -> list[str]:
    """Wrap text by approximate character count for SVG tspans."""
    words = str(text).replace(" / ", " / ").split()
    if not words:
        return [""]

    lines: list[str] = []
    current = ""
    for word in words:
        candidate = word if not current else f"{current} {word}"
        if len(candidate) <= max_chars:
            current = candidate
        else:
            if current:
                lines.append(current)
            if len(word) > max_chars:
                chunks = [word[i : i + max_chars] for i in range(0, len(word), max_chars)]
                lines.extend(chunks[:-1])
                current = chunks[-1]
            else:
                current = word
    if current:
        lines.append(current)
    return lines


def text_block(
    x: float,
    y: float,
    text: str,
    *,
    max_chars: int,
    class_name: str,
    line_height: int = 24,
    anchor: str = "start",
) -> list[str]:
    """Return SVG text with wrapped tspans."""
    lines = wrap_text(text, max_chars)
    result = [
        f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{anchor}" class="{class_name}">'
    ]
    for index, line in enumerate(lines):
        dy = 0 if index == 0 else line_height
        result.append(f'<tspan x="{x:.1f}" dy="{dy}">{esc(line)}</tspan>')
    result.append("</text>")
    return result


def draw_table(
    svg: list[str],
    *,
    x: float,
    y: float,
    title: str,
    note: str,
    headers: list[str],
    rows: list[list[str]],
    col_widths: list[int],
    wrap_limits: list[int],
    accent: str,
) -> float:
    """Draw a rounded panel section containing a table."""
    table_width = sum(col_widths)
    title_h = 86
    header_h = 50
    pad_x = 18
    line_h = 24
    min_row_h = 56

    row_heights: list[int] = []
    for row in rows:
        max_lines = max(len(wrap_text(cell, wrap_limits[index])) for index, cell in enumerate(row))
        row_heights.append(max(min_row_h, 24 + max_lines * line_h))

    total_h = title_h + header_h + sum(row_heights)

    svg.append(
        f'<rect x="{x}" y="{y}" width="{table_width}" height="{total_h}" rx="14" '
        f'fill="#FFFFFF" stroke="#D9E1EA" stroke-width="1.5"/>'
    )
    svg.append(f'<rect x="{x}" y="{y}" width="{table_width}" height="10" rx="5" fill="{accent}"/>')
    svg.append(f'<text x="{x + 24}" y="{y + 40}" class="section-title">{esc(title)}</text>')
    svg.extend(
        text_block(
            x + 24,
            y + 66,
            note,
            max_chars=110,
            class_name="section-note",
            line_height=20,
        )
    )

    header_y = y + title_h
    svg.append(
        f'<rect x="{x}" y="{header_y}" width="{table_width}" height="{header_h}" fill="#F2F5F8"/>'
    )

    current_x = x
    for index, header in enumerate(headers):
        svg.append(
            f'<text x="{current_x + pad_x}" y="{header_y + 32}" class="table-head">{esc(header)}</text>'
        )
        if index > 0:
            svg.append(
                f'<line x1="{current_x}" y1="{header_y}" x2="{current_x}" y2="{y + total_h}" '
                f'class="col-line"/>'
            )
        current_x += col_widths[index]

    current_y = header_y + header_h
    for row_index, row in enumerate(rows):
        fill = "#FFFFFF" if row_index % 2 == 0 else "#FAFBFC"
        svg.append(
            f'<rect x="{x}" y="{current_y}" width="{table_width}" height="{row_heights[row_index]}" fill="{fill}"/>'
        )
        svg.append(
            f'<line x1="{x}" y1="{current_y}" x2="{x + table_width}" y2="{current_y}" class="row-line"/>'
        )

        current_x = x
        for col_index, cell in enumerate(row):
            class_name = "row-key" if col_index == 0 else "table-cell"
            svg.extend(
                text_block(
                    current_x + pad_x,
                    current_y + 33,
                    cell,
                    max_chars=wrap_limits[col_index],
                    class_name=class_name,
                    line_height=line_h,
                )
            )
            current_x += col_widths[col_index]
        current_y += row_heights[row_index]

    return y + total_h


def main() -> None:
    state_rows = [
        [
            "현시 정보",
            "phase_id",
            "phase one-hot",
        ],
        [
            "시간 정보",
            "elapsed_green_bin",
            "elapsed norm, episode progress",
        ],
        [
            "대기행렬 정보",
            "current / next / total queue bin",
            "current / next / total queue pressure, phase load ratios, approach queue ratios",
        ],
        [
            "방향 불균형",
            "EW-NS balance, balance_shift",
            "EW/NS ratio, balance, balance shift, approach imbalance",
        ],
        [
            "변화 추세",
            "balance_shift",
            "queue delta, demand-balance shift",
        ],
        [
            "위험 및 압력 상태",
            "spillback",
            "spillback, max phase load, pressure gap",
        ],
    ]

    action_rows = [
        ["action mode", "next_phase", "phase_select"],
        ["action 수", "2개", "5개"],
        [
            "기본 행동",
            "현재 녹색 5초 연장 / 다음 현시 전환",
            "현재 녹색 5초 연장 / 목표 현시 요청",
        ],
        [
            "전환 방식",
            "고정 현시순서에 따라 다음 현시로 이동",
            "목표 현시를 요청하되 안전제약과 action masking 후 실행",
        ],
        [
            "공통 제약",
            "최소녹색, 최대녹색, 황색, 전적색",
            "동일",
        ],
    ]

    reward_rows = [
        ["Queue cost", "공통", "-", "전체 대기행렬 및 queue growth 억제"],
        ["Delay cost", "공통", "-", "평균 지체 감소 유도"],
        ["Halt cost", "공통", "-", "정지 차량 수 감소 유도"],
        ["Spillback penalty", "공통", "-", "포화 및 역류 위험 억제"],
        ["Switch penalty", "공통, DQN weight 강화", "-", "과도한 현시전환 억제"],
        ["Throughput bonus", "공통", "+", "방출 차량 증가 유도"],
        ["Queue recovery bonus", "공통", "+", "대기행렬 감소 상태 보상"],
        [
            "Phase pressure / fairness",
            "DQN 추가 shaping",
            "-",
            "최대 현시 부하, 압력 차이, 접근로 불균형 억제",
        ],
        [
            "Bad hold / throughput deficit",
            "DQN 추가 shaping",
            "-",
            "불리한 녹색 유지와 방출량 부족 억제",
        ],
    ]

    svg: list[str] = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" '
            f'viewBox="0 0 {WIDTH} {HEIGHT}" role="img" '
            'aria-label="Tabular Q-Learning and DQN state action reward summary">'
        ),
        "<style>",
        "text { font-family: Pretendard, 'Noto Sans KR', 'Malgun Gothic', Arial, sans-serif; }",
        ".main-title { font-size: 42px; font-weight: 850; fill: #1F2933; }",
        ".main-subtitle { font-size: 20px; fill: #56616F; }",
        ".section-title { font-size: 26px; font-weight: 850; fill: #1F2933; }",
        ".section-note { font-size: 15px; fill: #66717F; }",
        ".table-head { font-size: 17px; font-weight: 800; fill: #25313D; }",
        ".row-key { font-size: 17px; font-weight: 800; fill: #25313D; }",
        ".table-cell { font-size: 16px; fill: #2F3A45; }",
        ".footnote { font-size: 16px; fill: #53606D; }",
        ".row-line { stroke: #E1E7EE; stroke-width: 1; }",
        ".col-line { stroke: #D7DEE6; stroke-width: 1; }",
        "</style>",
        f'<rect width="{WIDTH}" height="{HEIGHT}" fill="#F6F8FA"/>',
        f'<text x="{MARGIN_X}" y="{TOP}" class="main-title">Tabular Q-Learning vs DQN: State / Action / Reward</text>',
        (
            f'<text x="{MARGIN_X}" y="{TOP + 36}" class="main-subtitle">'
            "현재 구현 기준 요약: 두 에이전트는 같은 SUMO 관측에서 출발하지만, 상태 표현과 행동 공간, DQN 전용 보상 shaping이 다르다."
            "</text>"
        ),
    ]

    y = TOP + 78
    y = draw_table(
        svg,
        x=MARGIN_X,
        y=y,
        title="State",
        note="Tabular는 Q-table key로 쓰기 위해 상태를 이산화하고, DQN은 신경망 입력을 위해 연속 정규화 feature를 사용한다.",
        headers=["기능", "Tabular Q-Learning", "DQN"],
        rows=state_rows,
        col_widths=[230, 500, 726],
        wrap_limits=[12, 38, 58],
        accent="#3A6EA5",
    )

    y += 34
    y = draw_table(
        svg,
        x=MARGIN_X,
        y=y,
        title="Action",
        note="두 방식 모두 행동 선택 전에 Signal Controller가 최소/최대 녹색, 황색, 전적색 제약을 action masking으로 적용한다.",
        headers=["구분", "Tabular Q-Learning", "DQN"],
        rows=action_rows,
        col_widths=[230, 500, 726],
        wrap_limits=[13, 38, 58],
        accent="#2A9D8F",
    )

    y += 34
    y = draw_table(
        svg,
        x=MARGIN_X,
        y=y,
        title="Reward",
        note="Reward 계산 함수는 공유하지만, DQN은 phase pressure와 bad hold 등 전용 shaping 항목을 추가로 적용한다.",
        headers=["항목", "적용", "방향", "의미"],
        rows=reward_rows,
        col_widths=[390, 300, 110, 656],
        wrap_limits=[28, 20, 4, 50],
        accent="#E76F51",
    )

    svg.append(
        f'<text x="{MARGIN_X}" y="{y + 38}" class="footnote">'
        "Correction note: 보상 표에는 사용자가 제시한 공통 항목에 더해 실제 DQN 설정의 추가 shaping 항목을 반영했다."
        "</text>"
    )
    svg.append("</svg>")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text("\n".join(svg), encoding="utf-8")
    print(f"Saved SVG table to: {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
