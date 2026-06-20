"""Generate an Illustrator-friendly signal-operation analysis chart."""

from __future__ import annotations

import json
from html import escape
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
METRICS_DIR = ROOT / "outputs" / "metrics"
OUTPUT_DIR = ROOT / "outputs" / "panel_graphs"
OUTPUT_PATH = OUTPUT_DIR / "05_signal_operation_analysis_ai_safe.svg"

WIDTH = 1800
HEIGHT = 1180
FONT = "'나눔스퀘어 OTF', 'NanumSquareOTF', 'NanumSquare OTF', Pretendard, 'Noto Sans KR', 'Malgun Gothic', Arial, sans-serif"

SCENARIOS = [
    {
        "key": "scenario_3_demand_swap",
        "label": "S3 수요축 전환",
        "sub": "Demand swap: EW 중심 수요가 NS 중심 수요로 전환",
        "accent": "#D95F35",
    },
    {
        "key": "scenario_6_traffic_light",
        "label": "S6 저교통량",
        "sub": "Light traffic: 낮은 수요에서 불필요한 잦은 전환 여부 확인",
        "accent": "#159A74",
    },
]

POLICIES = [
    {
        "key": "fixed_time",
        "label": "고정시간",
        "sub": "Fixed",
        "file_suffix": "fixed_time_eval_current.json",
        "color": "#6F7D8C",
    },
    {
        "key": "full_actuated",
        "label": "완전 감응식",
        "sub": "Actuated",
        "file_suffix": "full_actuated_eval_current.json",
        "color": "#159A74",
    },
    {
        "key": "tabular_q",
        "label": "Tabular Q",
        "sub": "Q-table",
        "file_suffix": "tabular_q_500_eval_current.json",
        "color": "#D95F35",
    },
    {
        "key": "dqn",
        "label": "Tuned DQN",
        "sub": "Deep RL",
        "file_suffix": "dqn_500_tuned_eval_current.json",
        "color": "#2F6FDB",
    },
]

PHASES = [
    ("0", "EW 좌", "#6F7D8C"),
    ("1", "EW 직", "#2F6FDB"),
    ("2", "NS 좌", "#E8B34F"),
    ("3", "NS 직", "#159A74"),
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
    opacity: float | None = None,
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
        opacity=opacity,
    )
    svg.append(f"<line {attribute_text} />")


def draw_pill(svg: list[str], x: float, y: float, w: float, label: str, *, fill: str, color: str) -> None:
    rect(svg, x, y, w, 32, fill=fill, stroke=fill, sw=1, rx=16)
    text(svg, x + w / 2, y + 23, label, 14, weight=850, fill=color, anchor="middle")


def load_summary(path: Path) -> dict[str, object]:
    """Load one evaluation summary JSON."""
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def load_record(scenario_key: str, policy: dict[str, str]) -> dict[str, object]:
    """Load signal-operation metrics for one scenario-policy pair."""
    path = METRICS_DIR / f"{scenario_key}_{policy['file_suffix']}"
    summary = load_summary(path)
    phase_green_raw = summary.get("phase_green_seconds") or {}
    phase_green = {phase_id: float(phase_green_raw.get(phase_id, 0.0)) for phase_id, _, _ in PHASES}
    total_green = sum(phase_green.values())
    switch_count = float(summary.get("switch_count") or 0.0)
    extend_count = summary.get("extend_count")
    return {
        "phase_green": phase_green,
        "total_green": total_green,
        "switch_count": switch_count,
        "extend_count": float(extend_count) if isinstance(extend_count, (int, float)) else None,
        "avg_hold": total_green / switch_count if switch_count > 0 else 0.0,
    }


def load_all_records() -> dict[tuple[str, str], dict[str, object]]:
    """Load all representative scenario records."""
    records: dict[tuple[str, str], dict[str, object]] = {}
    for scenario in SCENARIOS:
        for policy in POLICIES:
            records[(str(scenario["key"]), str(policy["key"]))] = load_record(str(scenario["key"]), policy)
    return records


def draw_stacked_bar(
    svg: list[str],
    x: float,
    y: float,
    w: float,
    h: float,
    record: dict[str, object],
) -> None:
    """Draw phase green allocation as a 100 percent stacked bar."""
    phase_green = record["phase_green"]
    total_green = float(record["total_green"])
    if not isinstance(phase_green, dict) or total_green <= 0:
        rect(svg, x, y, w, h, fill="#E7EDF4", rx=6)
        return
    cursor = x
    for index, (phase_id, _, color) in enumerate(PHASES):
        seconds = float(phase_green.get(phase_id, 0.0))
        segment_w = w * seconds / total_green
        if index == len(PHASES) - 1:
            segment_w = x + w - cursor
        rect(svg, cursor, y, segment_w, h, fill=color, stroke="#FFFFFF", sw=1.2, rx=6 if index in {0, len(PHASES) - 1} else 0)
        if segment_w > 54:
            text(svg, cursor + segment_w / 2, y + 24, f"{seconds / total_green * 100:.0f}%", 13, weight=900, fill="#FFFFFF", anchor="middle")
        cursor += segment_w


def draw_metric_bar(
    svg: list[str],
    x: float,
    y: float,
    w: float,
    value: float,
    max_value: float,
    *,
    fill: str,
) -> None:
    """Draw one horizontal metric bar."""
    rect(svg, x, y, w, 18, fill="#E7EDF4", rx=9)
    bar_w = max(3.0, w * value / max_value) if max_value > 0 else 3.0
    rect(svg, x, y, bar_w, 18, fill=fill, rx=9)


def draw_scenario_panel(
    svg: list[str],
    records: dict[tuple[str, str], dict[str, object]],
    scenario: dict[str, str],
    x: float,
    y: float,
    w: float,
    h: float,
    max_switch: float,
    max_extend: float,
    max_hold: float,
) -> None:
    """Draw one representative scenario panel."""
    accent = scenario["accent"]
    rect(svg, x, y, w, h, fill="#F8FAFC", stroke="#CFD8E3", sw=2, rx=8)
    rect(svg, x, y, w, 9, fill=accent, rx=4)
    text(svg, x + 28, y + 43, scenario["label"], 25, weight=900)
    text(svg, x + 28, y + 72, scenario["sub"], 16, weight=600, fill="#657282")

    # Column headers.
    header_y = y + 110
    label_x = x + 30
    bar_x = x + 220
    bar_w = 610
    switch_x = x + 870
    extend_x = x + 1060
    hold_x = x + 1250
    text(svg, label_x, header_y, "제어 방식", 16, weight=900, fill="#344250")
    text(svg, bar_x, header_y, "현시별 녹색시간 배분", 16, weight=900, fill="#344250")
    text(svg, switch_x, header_y, "전환 횟수", 16, weight=900, fill="#344250")
    text(svg, extend_x, header_y, "연장 횟수", 16, weight=900, fill="#344250")
    text(svg, hold_x, header_y, "평균 유지", 16, weight=900, fill="#344250")
    line(svg, x + 26, header_y + 16, x + w - 26, header_y + 16, stroke="#D7E0EA", sw=1.6)

    row_y = header_y + 38
    row_h = 72
    for index, policy in enumerate(POLICIES):
        cy = row_y + index * row_h
        if index % 2 == 1:
            rect(svg, x + 20, cy - 20, w - 40, 56, fill="#FFFFFF", stroke="#E5ECF3", sw=1.0, rx=8)
        record = records[(str(scenario["key"]), str(policy["key"]))]
        color = str(policy["color"])
        rect(svg, label_x, cy - 6, 10, 32, fill=color, rx=5)
        text(svg, label_x + 22, cy + 9, policy["label"], 18, weight=900)
        text(svg, label_x + 22, cy + 31, policy["sub"], 13, weight=650, fill="#657282")

        draw_stacked_bar(svg, bar_x, cy - 4, bar_w, 32, record)

        switch_count = float(record["switch_count"])
        draw_metric_bar(svg, switch_x, cy + 1, 92, switch_count, max_switch, fill=color)
        text(svg, switch_x + 106, cy + 17, f"{switch_count:.0f}", 15, weight=900, fill="#344250")

        extend_count = record["extend_count"]
        if extend_count is None:
            text(svg, extend_x + 46, cy + 17, "-", 18, weight=900, fill="#657282", anchor="middle")
        else:
            extend_value = float(extend_count)
            draw_metric_bar(svg, extend_x, cy + 1, 92, extend_value, max_extend, fill=color)
            text(svg, extend_x + 106, cy + 17, f"{extend_value:.0f}", 15, weight=900, fill="#344250")

        avg_hold = float(record["avg_hold"])
        draw_metric_bar(svg, hold_x, cy + 1, 92, avg_hold, max_hold, fill=color)
        text(svg, hold_x + 106, cy + 17, f"{avg_hold:.1f}s", 15, weight=900, fill="#344250")


def build_svg() -> str:
    records = load_all_records()
    max_switch = max(float(record["switch_count"]) for record in records.values())
    max_extend = max(float(record["extend_count"] or 0.0) for record in records.values())
    max_hold = max(float(record["avg_hold"]) for record in records.values())

    svg: list[str] = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" '
        f'viewBox="0 0 {WIDTH} {HEIGHT}" version="1.1">',
        f'<rect x="0" y="0" width="{WIDTH}" height="{HEIGHT}" fill="#FFFFFF" />',
    ]

    text(svg, 72, 72, "신호운영 분석: 녹색시간 배분 · 전환 · 유지시간", 40, weight=900)
    text(svg, 72, 110, "대표 시나리오 2개에서 제어방식별 현시 운영 특성과 성능 차이의 원인을 비교", 21, fill="#5B6673")
    draw_pill(svg, 1390, 48, 338, "Signal-operation analysis", fill="#1F2933", color="#FFFFFF")

    # Legend.
    rect(svg, 72, 145, 1656, 70, fill="#F6F8FA", stroke="#D7E0EA", sw=1.6, rx=8)
    text(svg, 104, 188, "Phase", 19, weight=900, fill="#26313D")
    legend_x = 190
    for index, (_, label, color) in enumerate(PHASES):
        lx = legend_x + index * 150
        rect(svg, lx, 166, 26, 22, fill=color, rx=5)
        text(svg, lx + 36, 184, label, 17, weight=850, fill="#344250")
    text(svg, 890, 185, "전환 = switch count", 17, weight=850, fill="#344250")
    text(svg, 1090, 185, "연장 = 동일 현시 유지/연장 횟수", 17, weight=850, fill="#344250")
    text(svg, 1378, 185, "평균 유지 = 총 green / switch", 17, weight=850, fill="#344250")

    draw_scenario_panel(svg, records, SCENARIOS[0], 72, 250, 1656, 365, max_switch, max_extend, max_hold)
    draw_scenario_panel(svg, records, SCENARIOS[1], 72, 650, 1656, 365, max_switch, max_extend, max_hold)

    message_y = 1045
    rect(svg, 72, message_y, 1656, 82, fill="#26313D", rx=8)
    text(svg, 104, message_y + 34, "결과 해석", 20, weight=900, fill="#FFFFFF")
    text(
        svg,
        250,
        message_y + 31,
        "S3에서는 Full-actuated가 평균 유지 27.2s와 NS 직진 녹색비율 33.4%를 유지해 수요축 전환 후 가장 안정적인 운영을 보였다.",
        16,
        weight=750,
        fill="#FFFFFF",
    )
    text(
        svg,
        250,
        message_y + 61,
        "S6에서는 Fixed-time이 최저 지체를 보였고, Full-actuated는 180.6회 전환과 14.9s 유지로 낮은 수요에서 과도한 전환의 한계를 드러냈다.",
        16,
        weight=750,
        fill="#FFFFFF",
    )

    text(svg, 72, 1160, "주: Full-actuated는 SUMO 감응식 제어 결과이므로 연장 횟수 값이 별도로 산출되지 않음", 15, weight=650, fill="#657282")

    svg.append("</svg>")
    return "\n".join(svg)


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(build_svg(), encoding="utf-8")
    print(f"Saved signal-operation analysis chart to: {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
