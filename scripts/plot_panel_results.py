"""Generate panel-ready SVG charts for final comparison results.

This script uses only the Python standard library so it can run without
installing extra plotting packages such as matplotlib.
"""

from __future__ import annotations

import html
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = ROOT / "outputs" / "panel_graphs"


COLORS = {
    "Fixed": "#6F7D8C",
    "Full-actuated": "#2A9D8F",
    "Tabular Q": "#E76F51",
    "DQN v3": "#3A6EA5",
}


def esc(text: object) -> str:
    """Escape text for SVG."""
    return html.escape(str(text), quote=True)


def scale_y(value: float, y_max: float, plot_top: float, plot_height: float) -> float:
    """Map a data value to an SVG y coordinate."""
    return plot_top + plot_height - (value / y_max) * plot_height


def draw_grouped_bar_chart(
    *,
    title: str,
    subtitle: str,
    y_label: str,
    scenarios: list[str],
    series: dict[str, list[float]],
    y_max: float,
    y_step: float,
    output_path: Path,
    value_format: str = "{:.1f}",
    delta_against: str | None = None,
    lower_is_better: bool = False,
) -> None:
    """Draw a grouped bar chart as an editable SVG file."""
    width = 1120
    height = 720
    margin_left = 96
    margin_right = 48
    margin_top = 138
    margin_bottom = 104
    plot_left = margin_left
    plot_top = margin_top
    plot_width = width - margin_left - margin_right
    plot_height = height - margin_top - margin_bottom
    baseline_y = plot_top + plot_height

    series_names = list(series)
    group_count = len(scenarios)
    series_count = len(series_names)
    group_width = plot_width / group_count
    bar_gap = 9
    bar_width = min(64, (group_width * 0.72 - bar_gap * (series_count - 1)) / series_count)
    chart_bar_width = bar_width * series_count + bar_gap * (series_count - 1)

    svg: list[str] = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}" role="img" aria-label="{esc(title)}">'
        ),
        "<style>",
        "text { font-family: Pretendard, 'Noto Sans KR', 'Malgun Gothic', Arial, sans-serif; }",
        ".title { font-size: 30px; font-weight: 800; fill: #1F2933; }",
        ".subtitle { font-size: 15px; fill: #5B6673; }",
        ".axis { stroke: #2F3A45; stroke-width: 1.4; }",
        ".grid { stroke: #D7DEE6; stroke-width: 1; }",
        ".tick { font-size: 13px; fill: #56616F; }",
        ".xlabel { font-size: 15px; font-weight: 700; fill: #1F2933; }",
        ".ylabel { font-size: 14px; font-weight: 700; fill: #3E4A57; }",
        ".legend { font-size: 14px; fill: #2F3A45; }",
        ".value { font-size: 12px; font-weight: 700; fill: #2F3A45; }",
        ".delta { font-size: 12px; font-weight: 800; fill: #1F6F5B; }",
        "</style>",
        f'<rect width="{width}" height="{height}" fill="#FFFFFF"/>',
        f'<text x="{margin_left}" y="50" class="title">{esc(title)}</text>',
        f'<text x="{margin_left}" y="78" class="subtitle">{esc(subtitle)}</text>',
    ]

    legend_x = margin_left
    legend_y = 108
    for name in series_names:
        color = COLORS.get(name, "#4B5563")
        svg.append(f'<rect x="{legend_x}" y="{legend_y - 12}" width="16" height="16" rx="3" fill="{color}"/>')
        svg.append(f'<text x="{legend_x + 23}" y="{legend_y + 1}" class="legend">{esc(name)}</text>')
        legend_x += 28 + len(name) * 9 + 34

    tick = 0.0
    while tick <= y_max + 1e-9:
        y = scale_y(tick, y_max, plot_top, plot_height)
        svg.append(f'<line x1="{plot_left}" y1="{y:.2f}" x2="{plot_left + plot_width}" y2="{y:.2f}" class="grid"/>')
        svg.append(
            f'<text x="{plot_left - 12}" y="{y + 4:.2f}" text-anchor="end" class="tick">{esc(int(tick) if tick.is_integer() else tick)}</text>'
        )
        tick += y_step

    svg.append(f'<line x1="{plot_left}" y1="{plot_top}" x2="{plot_left}" y2="{baseline_y}" class="axis"/>')
    svg.append(f'<line x1="{plot_left}" y1="{baseline_y}" x2="{plot_left + plot_width}" y2="{baseline_y}" class="axis"/>')
    svg.append(
        f'<text x="28" y="{plot_top + plot_height / 2}" class="ylabel" '
        f'transform="rotate(-90 28 {plot_top + plot_height / 2})" text-anchor="middle">{esc(y_label)}</text>'
    )

    for group_index, scenario in enumerate(scenarios):
        group_start = plot_left + group_index * group_width
        bars_start = group_start + (group_width - chart_bar_width) / 2
        group_center = group_start + group_width / 2

        svg.append(
            f'<text x="{group_center:.2f}" y="{baseline_y + 34}" text-anchor="middle" class="xlabel">{esc(scenario)}</text>'
        )

        for series_index, name in enumerate(series_names):
            value = float(series[name][group_index])
            x = bars_start + series_index * (bar_width + bar_gap)
            y = scale_y(value, y_max, plot_top, plot_height)
            bar_height = baseline_y - y
            color = COLORS.get(name, "#4B5563")
            svg.append(
                f'<rect x="{x:.2f}" y="{y:.2f}" width="{bar_width:.2f}" height="{bar_height:.2f}" '
                f'rx="5" fill="{color}"/>'
            )
            svg.append(
                f'<text x="{x + bar_width / 2:.2f}" y="{y - 8:.2f}" text-anchor="middle" class="value">'
                f'{esc(value_format.format(value))}</text>'
            )

            if delta_against and name != delta_against and delta_against in series:
                base_value = float(series[delta_against][group_index])
                delta = value - base_value
                if lower_is_better:
                    label = f"{delta:.1f}" if delta < 0 else f"+{delta:.1f}"
                else:
                    label = f"+{delta:.1f}" if delta >= 0 else f"{delta:.1f}"
                svg.append(
                    f'<text x="{x + bar_width / 2:.2f}" y="{y - 25:.2f}" text-anchor="middle" class="delta">'
                    f'{esc(label)}</text>'
                )

    svg.append("</svg>")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(svg), encoding="utf-8")


def main() -> None:
    scenarios = ["Random", "Platoon", "Demand shift"]

    draw_grouped_bar_chart(
        title="시나리오별 평균 지체",
        subtitle="낮을수록 좋은 지표: Full-actuated가 가장 낮고, DQN v3는 Tabular Q 대비 개선 경향",
        y_label="평균 지체 (초/대)",
        scenarios=scenarios,
        series={
            "Fixed": [100.5, 89.9, 89.5],
            "Full-actuated": [86.1, 74.6, 63.1],
            "Tabular Q": [198.7, 191.0, 171.0],
            "DQN v3": [191.2, 176.7, 162.2],
        },
        y_max=240,
        y_step=40,
        output_path=OUTPUT_DIR / "01_average_delay_by_scenario.svg",
        value_format="{:.1f}",
    )

    draw_grouped_bar_chart(
        title="처리교통량: Tabular Q vs DQN v3",
        subtitle="높을수록 좋은 지표: DQN v3가 세 시나리오 모두에서 더 많은 차량을 처리",
        y_label="처리교통량 (대)",
        scenarios=scenarios,
        series={
            "Tabular Q": [4849.0, 4778.0, 4606.7],
            "DQN v3": [5087.0, 5161.0, 5078.3],
        },
        y_max=6000,
        y_step=1000,
        output_path=OUTPUT_DIR / "02_throughput_tabular_vs_dqn.svg",
        value_format="{:.1f}",
        delta_against="Tabular Q",
    )

    draw_grouped_bar_chart(
        title="신호전환 횟수",
        subtitle="DQN v3는 반응성은 높지만 전환 횟수가 많아 황색/전적색 손실시간이 커질 수 있음",
        y_label="신호전환 횟수 (회)",
        scenarios=scenarios,
        series={
            "Fixed": [119.0, 119.0, 119.0],
            "Full-actuated": [80.0, 89.0, 103.0],
            "DQN v3": [192.7, 190.7, 192.3],
        },
        y_max=240,
        y_step=40,
        output_path=OUTPUT_DIR / "03_switch_count_by_scenario.svg",
        value_format="{:.1f}",
    )

    print(f"Saved SVG charts to: {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
