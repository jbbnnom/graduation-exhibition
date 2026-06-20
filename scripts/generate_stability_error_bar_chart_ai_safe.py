"""Generate an Illustrator-friendly stability error-bar chart."""

from __future__ import annotations

import json
import math
from html import escape
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
METRICS_DIR = ROOT / "outputs" / "metrics"
OUTPUT_DIR = ROOT / "outputs" / "panel_graphs"
OUTPUT_PATH = OUTPUT_DIR / "03_stability_error_bar_chart_ai_safe.svg"

WIDTH = 1800
HEIGHT = 980
FONT = "'나눔스퀘어 OTF', 'NanumSquareOTF', 'NanumSquare OTF', Pretendard, 'Noto Sans KR', 'Malgun Gothic', Arial, sans-serif"

SCENARIOS = [
    {"key": "scenario_1_random_arrivals", "label": "S1 무작위 도착", "sub": "Random"},
    {"key": "scenario_2_platooned_mainline", "label": "S2 주도로 군집", "sub": "Platoon"},
    {"key": "scenario_3_demand_swap", "label": "S3 수요축 전환", "sub": "Demand swap"},
    {"key": "scenario_4_traffic_congested", "label": "S4 혼잡", "sub": "Congested"},
    {"key": "scenario_5_traffic_moderate", "label": "S5 중간", "sub": "Moderate"},
    {"key": "scenario_6_traffic_light", "label": "S6 저교통량", "sub": "Light"},
]

POLICIES = [
    {
        "key": "fixed_time",
        "label": "고정시간 제어",
        "short": "Fixed",
        "color": "#6F7D8C",
        "file_suffix": "fixed_time_eval_current.json",
        "shape": "circle",
    },
    {
        "key": "full_actuated",
        "label": "완전 감응식 제어",
        "short": "Actuated",
        "color": "#159A74",
        "file_suffix": "full_actuated_eval_current.json",
        "shape": "diamond",
    },
    {
        "key": "tabular_q",
        "label": "표 기반 Q-Learning",
        "short": "Tabular Q",
        "color": "#D95F35",
        "file_suffix": "tabular_q_500_eval_current.json",
        "shape": "circle",
    },
    {
        "key": "dqn",
        "label": "Tuned DQN 기반 제어",
        "short": "Tuned DQN",
        "color": "#2F6FDB",
        "file_suffix": "dqn_500_tuned_eval_current.json",
        "shape": "circle",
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


def circle(svg: list[str], cx: float, cy: float, r: float, *, fill: str, stroke: str = "#FFFFFF", sw: float = 2) -> None:
    svg.append(
        f"<circle {attrs(cx=cx, cy=cy, r=r, fill=fill, stroke=stroke, stroke_width=sw)} />"
    )


def diamond(svg: list[str], cx: float, cy: float, r: float, *, fill: str, stroke: str = "#FFFFFF", sw: float = 2) -> None:
    points = f"{cx},{cy - r} {cx + r},{cy} {cx},{cy + r} {cx - r},{cy}"
    svg.append(f"<polygon {attrs(points=points, fill=fill, stroke=stroke, stroke_width=sw)} />")


def marker(svg: list[str], policy: dict[str, object], x: float, y: float, r: float) -> None:
    """Draw a policy marker using the configured shape."""
    color = str(policy["color"])
    if policy.get("shape") == "diamond":
        diamond(svg, x, y, r + 2, fill=color)
    else:
        circle(svg, x, y, r, fill=color)


def draw_pill(svg: list[str], x: float, y: float, w: float, label: str, *, fill: str, color: str) -> None:
    rect(svg, x, y, w, 34, fill=fill, stroke=fill, sw=1, rx=17)
    text(svg, x + w / 2, y + 24, label, 15, weight=850, fill=color, anchor="middle")


def sample_stddev(values: list[float]) -> float:
    """Return sample standard deviation."""
    if len(values) < 2:
        return 0.0
    mean = sum(values) / len(values)
    variance = sum((value - mean) ** 2 for value in values) / (len(values) - 1)
    return math.sqrt(variance)


def load_summary(path: Path) -> dict[str, object]:
    """Load one evaluation summary JSON."""
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def load_records() -> list[dict[str, object]]:
    """Load mean, standard deviation, and run count for each scenario-policy pair."""
    records: list[dict[str, object]] = []
    for scenario in SCENARIOS:
        for policy in POLICIES:
            path = METRICS_DIR / f"{scenario['key']}_{policy['file_suffix']}"
            summary = load_summary(path)
            run_summaries = summary.get("run_summaries") or []
            values = [
                float(run["avg_delay_seconds"])
                for run in run_summaries
                if isinstance(run.get("avg_delay_seconds"), (int, float))
            ]
            if values:
                mean = sum(values) / len(values)
                stddev = sample_stddev(values)
                runs = len(values)
            else:
                mean = float(summary["avg_delay_seconds"])
                stddev = None
                runs = 1
            records.append(
                {
                    "scenario": scenario,
                    "policy": policy,
                    "mean": mean,
                    "stddev": stddev,
                    "runs": runs,
                }
            )
    return records


def scale_y(value: float, *, y: float, h: float, max_value: float) -> float:
    """Scale a delay value into chart y coordinate."""
    return y + h - value / max_value * h


def policy_record(records: list[dict[str, object]], scenario_key: str, policy_key: str) -> dict[str, object]:
    """Return one loaded record."""
    for record in records:
        scenario = record["scenario"]
        policy = record["policy"]
        if isinstance(scenario, dict) and isinstance(policy, dict):
            if scenario["key"] == scenario_key and policy["key"] == policy_key:
                return record
    raise KeyError((scenario_key, policy_key))


def build_svg() -> str:
    records = load_records()
    max_value = max(
        float(record["mean"]) + (float(record["stddev"]) if record["stddev"] is not None else 0.0)
        for record in records
    )
    y_max = math.ceil(max_value / 50.0) * 50.0
    y_max = max(y_max, 300.0)

    plot_x = 190.0
    plot_y = 260.0
    plot_w = 1450.0
    plot_h = 520.0
    scenario_gap = plot_w / len(SCENARIOS)
    policy_offsets = [-54.0, -18.0, 18.0, 54.0]

    svg: list[str] = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" '
        f'viewBox="0 0 {WIDTH} {HEIGHT}" version="1.1">',
        f'<rect x="0" y="0" width="{WIDTH}" height="{HEIGHT}" fill="#FFFFFF" />',
    ]

    text(svg, 72, 72, "안정성 분석: 반복 실행 평균 지체 변동성", 42, weight=900)
    text(svg, 72, 110, "점은 5회 평가 평균, error bar는 seed 12001-12005 반복 실행의 표준편차를 의미", 22, fill="#5B6673")
    draw_pill(svg, 1406, 48, 322, "Stability analysis", fill="#1F2933", color="#FFFFFF")

    rect(svg, 72, 145, 1656, 74, fill="#F6F8FA", stroke="#D7E0EA", sw=1.6, rx=8)
    text(svg, 104, 189, "해석 기준", 20, weight=900, fill="#26313D")
    text(svg, 220, 189, "error bar가 짧을수록 동일 평가 seed set에서 결과 변동성이 작으며, 모든 제어방식은 같은 5회 반복 기준으로 표시", 20, weight=700, fill="#344250")

    # Legend.
    legend_x = 1060
    for index, policy in enumerate(POLICIES):
        lx = legend_x + index * 160
        color = str(policy["color"])
        if policy["shape"] == "diamond":
            diamond(svg, lx, 176, 10, fill=color)
        else:
            circle(svg, lx, 176, 9, fill=color)
        text(svg, lx + 18, 182, str(policy["short"]), 16, weight=800, fill="#344250")

    rect(svg, 72, 242, 1656, 610, fill="#F8FAFC", stroke="#CFD8E3", sw=2, rx=8)

    # Grid.
    tick_step = 50
    tick = 0
    while tick <= y_max:
        y = scale_y(tick, y=plot_y, h=plot_h, max_value=y_max)
        line(svg, plot_x, y, plot_x + plot_w, y, stroke="#DDE5EE", sw=1.4)
        text(svg, plot_x - 18, y + 6, f"{tick}", 16, weight=750, fill="#657282", anchor="end")
        tick += tick_step

    line(svg, plot_x, plot_y, plot_x, plot_y + plot_h, stroke="#26313D", sw=2.2)
    line(svg, plot_x, plot_y + plot_h, plot_x + plot_w, plot_y + plot_h, stroke="#26313D", sw=2.2)
    text(svg, 98, plot_y + 18, "평균 지체(s)", 18, weight=850, fill="#344250")

    # Scenario separators and labels.
    for index, scenario in enumerate(SCENARIOS):
        center_x = plot_x + scenario_gap * index + scenario_gap / 2
        if index > 0:
            sep_x = plot_x + scenario_gap * index
            line(svg, sep_x, plot_y, sep_x, plot_y + plot_h, stroke="#E7EDF4", sw=1.2, dash="6 8")
        text(svg, center_x, plot_y + plot_h + 44, str(scenario["label"]), 18, weight=900, fill="#1F2933", anchor="middle")
        text(svg, center_x, plot_y + plot_h + 69, str(scenario["sub"]), 14, weight=600, fill="#657282", anchor="middle")

    # Error bars and means.
    for scenario_index, scenario in enumerate(SCENARIOS):
        center_x = plot_x + scenario_gap * scenario_index + scenario_gap / 2
        for policy_index, policy in enumerate(POLICIES):
            record = policy_record(records, str(scenario["key"]), str(policy["key"]))
            mean = float(record["mean"])
            stddev = record["stddev"]
            x = center_x + policy_offsets[policy_index]
            y = scale_y(mean, y=plot_y, h=plot_h, max_value=y_max)
            color = str(policy["color"])

            if stddev is not None:
                top_y = scale_y(mean + float(stddev), y=plot_y, h=plot_h, max_value=y_max)
                bottom_y = scale_y(max(0.0, mean - float(stddev)), y=plot_y, h=plot_h, max_value=y_max)
                line(svg, x, top_y, x, bottom_y, stroke=color, sw=3, opacity=0.9)
                line(svg, x - 10, top_y, x + 10, top_y, stroke=color, sw=3, opacity=0.9)
                line(svg, x - 10, bottom_y, x + 10, bottom_y, stroke=color, sw=3, opacity=0.9)
                marker(svg, policy, x, y, 9)
            else:
                marker(svg, policy, x, y, 9)
            text(svg, x, y - 18, f"{mean:.0f}", 13, weight=850, fill=color, anchor="middle")

    # Bottom interpretation strip.
    bottom_y = 872
    rect(svg, 72, bottom_y, 1656, 88, fill="#26313D", rx=8)
    text(svg, 108, bottom_y + 36, "결과 해석", 22, weight=900, fill="#FFFFFF")
    text(
        svg,
        238,
        bottom_y + 33,
        "동일 seed 12001-12005의 5회 평가에서 S3와 S6은 error bar가 짧았고, S5의 Tuned DQN은 최저 평균 지체와 6.4s 표준편차를 함께 보였다.",
        18,
        weight=700,
        fill="#FFFFFF",
    )
    text(
        svg,
        238,
        bottom_y + 64,
        "따라서 안정성은 성능 우수성이 아니라 재현성 지표이며, 평균 지체와 함께 해석해야 한다.",
        18,
        weight=700,
        fill="#FFFFFF",
    )

    svg.append("</svg>")
    return "\n".join(svg)


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(build_svg(), encoding="utf-8")
    print(f"Saved stability error-bar chart to: {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
