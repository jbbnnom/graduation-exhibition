"""Build panel-analysis tables from evaluation summary JSON files."""

from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SCENARIO_CONFIG = ROOT / "configs" / "scenario_definitions.json"
DEFAULT_METRICS_DIR = ROOT / "outputs" / "metrics"
DEFAULT_OUTPUT_DIR = ROOT / "outputs" / "panel_analysis"
DEFAULT_TIME_SERIES_DIR = ROOT / "outputs" / "time_series"

LOWER_IS_BETTER = {
    "avg_delay_seconds",
    "avg_queue_length_m",
    "max_queue_length_m",
    "p95_queue_length_m",
    "avg_waiting_time_seconds",
    "avg_waiting_count_per_vehicle",
    "avg_travel_time_seconds",
    "total_co2_mg",
    "avg_co2_mg_per_vehicle",
    "total_fuel_ml",
    "avg_fuel_ml_per_vehicle",
    "switch_count",
}

HIGHER_IS_BETTER = {
    "throughput_vehicles",
    "completed_vehicles",
}

POLICY_LABELS = {
    "fixed_time": "Fixed-time",
    "full_actuated": "Full-actuated",
    "trained": "Tabular Q-Learning",
    "tabular_q": "Tabular Q-Learning",
    "dqn": "DQN",
}


def load_json(path: Path) -> dict[str, Any]:
    """Load a JSON object from disk."""
    return json.loads(path.read_text(encoding="utf-8"))


def load_scenarios(path: Path) -> list[dict[str, Any]]:
    """Load scenario definitions in configured order."""
    return list(load_json(path).get("scenarios", []))


def infer_scenario_name(path: Path, scenarios: list[dict[str, Any]]) -> str | None:
    """Infer scenario name from a summary filename."""
    stem = path.stem
    names = sorted((str(scenario["name"]) for scenario in scenarios), key=len, reverse=True)
    for name in names:
        if stem.startswith(name):
            return name
    return None


def normalize_policy(raw_policy: str | None, path: Path) -> str:
    """Normalize project policy names to stable table labels."""
    stem = path.stem.lower()
    policy = (raw_policy or "").lower()
    if "full_actuated" in policy or "full_actuated" in stem:
        return "full_actuated"
    if "fixed_time" in policy or "fixed_time" in stem:
        return "fixed_time"
    if "dqn" in policy or "dqn" in stem:
        return "dqn"
    if policy in {"trained", "tabular_q"} or "trained" in stem or "tabular" in stem:
        return "tabular_q"
    return policy or "unknown"


def metric_value(summary: dict[str, Any], metric: str) -> float | None:
    """Return a numeric metric value if present."""
    value = summary.get(metric)
    if isinstance(value, (int, float)) and value is not None:
        return float(value)
    return None


def stddev(values: list[float]) -> float:
    """Return sample standard deviation for repeated runs."""
    if len(values) < 2:
        return 0.0
    mean = sum(values) / len(values)
    variance = sum((value - mean) ** 2 for value in values) / (len(values) - 1)
    return math.sqrt(variance)


def load_summary_records(metrics_dir: Path, scenarios: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Load and normalize evaluation summaries from a metrics directory."""
    records: list[dict[str, Any]] = []
    scenario_by_name = {str(scenario["name"]): scenario for scenario in scenarios}
    for path in sorted(metrics_dir.glob("*.json")):
        try:
            summary = load_json(path)
        except (OSError, json.JSONDecodeError):
            continue
        scenario_name = infer_scenario_name(path, scenarios)
        if scenario_name is None:
            continue
        policy = normalize_policy(summary.get("policy"), path)
        if policy == "unknown":
            continue
        scenario = scenario_by_name[scenario_name]
        records.append(
            {
                "path": path,
                "scenario": scenario_name,
                "scenario_group": scenario.get("scenario_group", ""),
                "traffic_level": scenario.get("traffic_level", ""),
                "policy": policy,
                "policy_label": POLICY_LABELS.get(policy, policy),
                "summary": summary,
                "mtime": path.stat().st_mtime,
            }
        )
    return records


def choose_latest_records(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Keep the most recently modified summary for each scenario-policy pair."""
    latest: dict[tuple[str, str], dict[str, Any]] = {}
    for record in records:
        key = (record["scenario"], record["policy"])
        if key not in latest or record["mtime"] > latest[key]["mtime"]:
            latest[key] = record
    return list(latest.values())


def build_core_results(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Build one compact row per scenario-policy result."""
    rows = []
    for record in records:
        summary = record["summary"]
        rows.append(
            {
                "scenario": record["scenario"],
                "scenario_group": record["scenario_group"],
                "traffic_level": record["traffic_level"],
                "policy": record["policy"],
                "policy_label": record["policy_label"],
                "source_file": str(record["path"]),
                "avg_delay_seconds": summary.get("avg_delay_seconds"),
                "avg_queue_length_m": summary.get("avg_queue_length_m"),
                "p95_queue_length_m": summary.get("p95_queue_length_m"),
                "avg_waiting_time_seconds": summary.get("avg_waiting_time_seconds"),
                "avg_waiting_count_per_vehicle": summary.get("avg_waiting_count_per_vehicle"),
                "throughput_vehicles": summary.get("throughput_vehicles", summary.get("completed_vehicles")),
                "completed_vehicles": summary.get("completed_vehicles"),
                "avg_travel_time_seconds": summary.get("avg_travel_time_seconds"),
                "intersection_los": summary.get("intersection_los"),
                "switch_count": summary.get("switch_count"),
                "extend_count": summary.get("extend_count"),
            }
        )
    return rows


def is_better(metric: str, candidate: float, incumbent: float) -> bool:
    """Return whether candidate improves on incumbent for the metric."""
    if metric in HIGHER_IS_BETTER:
        return candidate > incumbent
    return candidate < incumbent


def build_winners(records: list[dict[str, Any]], metric: str) -> list[dict[str, Any]]:
    """Build winner rows for a chosen primary metric."""
    by_scenario: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        by_scenario[record["scenario"]].append(record)

    rows = []
    for scenario, scenario_records in sorted(by_scenario.items()):
        best_record = None
        best_value = None
        for record in scenario_records:
            value = metric_value(record["summary"], metric)
            if value is None:
                continue
            if best_value is None or is_better(metric, value, best_value):
                best_record = record
                best_value = value
        if best_record is None:
            continue
        rows.append(
            {
                "scenario": scenario,
                "metric": metric,
                "winner_policy": best_record["policy"],
                "winner_label": best_record["policy_label"],
                "winner_value": best_value,
            }
        )
    return rows


def improvement_percent(metric: str, baseline: float, target: float) -> float | None:
    """Compute improvement percentage with metric direction awareness."""
    if baseline == 0:
        return None
    if metric in HIGHER_IS_BETTER:
        return (target - baseline) / baseline * 100.0
    return (baseline - target) / baseline * 100.0


def build_improvements(
    records: list[dict[str, Any]],
    metrics: list[str],
    baseline_policy: str = "fixed_time",
) -> list[dict[str, Any]]:
    """Build improvement rows against a baseline policy."""
    by_key = {(record["scenario"], record["policy"]): record for record in records}
    rows = []
    for record in records:
        if record["policy"] == baseline_policy:
            continue
        baseline = by_key.get((record["scenario"], baseline_policy))
        if baseline is None:
            continue
        for metric in metrics:
            base_value = metric_value(baseline["summary"], metric)
            target_value = metric_value(record["summary"], metric)
            if base_value is None or target_value is None:
                continue
            rows.append(
                {
                    "scenario": record["scenario"],
                    "metric": metric,
                    "baseline_policy": baseline_policy,
                    "target_policy": record["policy"],
                    "baseline_value": base_value,
                    "target_value": target_value,
                    "improvement_percent": improvement_percent(metric, base_value, target_value),
                }
            )
    return rows


def build_stability(records: list[dict[str, Any]], metrics: list[str]) -> list[dict[str, Any]]:
    """Build repeated-run stability statistics when run_summaries exist."""
    rows = []
    for record in records:
        run_summaries = record["summary"].get("run_summaries") or []
        if not run_summaries:
            continue
        for metric in metrics:
            values = [
                float(run[metric])
                for run in run_summaries
                if isinstance(run.get(metric), (int, float))
            ]
            if not values:
                continue
            rows.append(
                {
                    "scenario": record["scenario"],
                    "policy": record["policy"],
                    "metric": metric,
                    "runs": len(values),
                    "mean": sum(values) / len(values),
                    "stddev": stddev(values),
                    "min": min(values),
                    "max": max(values),
                }
            )
    return rows


def build_fairness(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Build approach and axis fairness rows from approach delay metrics."""
    rows = []
    for record in records:
        approach = record["summary"].get("approach_avg_delay_seconds") or {}
        if not approach:
            continue
        values = [float(value) for value in approach.values()]
        ew_values = [float(approach[key]) for key in ("eb", "wb") if key in approach]
        ns_values = [float(approach[key]) for key in ("nb", "sb") if key in approach]
        ew_avg = sum(ew_values) / len(ew_values) if ew_values else None
        ns_avg = sum(ns_values) / len(ns_values) if ns_values else None
        rows.append(
            {
                "scenario": record["scenario"],
                "policy": record["policy"],
                "eb_delay": approach.get("eb"),
                "wb_delay": approach.get("wb"),
                "nb_delay": approach.get("nb"),
                "sb_delay": approach.get("sb"),
                "max_approach_delay": max(values),
                "min_approach_delay": min(values),
                "approach_spread": max(values) - min(values),
                "ew_avg_delay": ew_avg,
                "ns_avg_delay": ns_avg,
                "axis_imbalance": abs(ew_avg - ns_avg) if ew_avg is not None and ns_avg is not None else None,
            }
        )
    return rows


def build_signal_ops(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Build signal-operation rows from phase green and switch metrics."""
    rows = []
    for record in records:
        phase_green = record["summary"].get("phase_green_seconds") or {}
        total_green = sum(float(value) for value in phase_green.values())
        row = {
            "scenario": record["scenario"],
            "policy": record["policy"],
            "switch_count": record["summary"].get("switch_count"),
            "extend_count": record["summary"].get("extend_count"),
            "total_green_seconds": total_green,
        }
        for phase_id in sorted(phase_green, key=lambda value: int(value)):
            seconds = float(phase_green[phase_id])
            row[f"phase_{phase_id}_green_seconds"] = seconds
            row[f"phase_{phase_id}_green_ratio"] = seconds / total_green if total_green else None
        switch_count = metric_value(record["summary"], "switch_count")
        if switch_count is not None and switch_count > 0 and total_green:
            row["avg_green_seconds_per_switch"] = total_green / switch_count
        rows.append(row)
    return rows


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    """Write rows to CSV with a unioned header."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    fieldnames = sorted({key for row in rows for key in row})
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def write_outputs(output_dir: Path, tables: dict[str, list[dict[str, Any]]]) -> None:
    """Write JSON and CSV panel-analysis outputs."""
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "panel_analysis.json").write_text(
        json.dumps(tables, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    for name, rows in tables.items():
        write_csv(output_dir / f"{name}.csv", rows)


def load_time_series_rows(path: Path) -> list[dict[str, Any]]:
    """Load time-series CSV rows with numeric conversion where possible."""
    rows: list[dict[str, Any]] = []
    with path.open("r", newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        for raw_row in reader:
            row: dict[str, Any] = {}
            for key, value in raw_row.items():
                if value is None or value == "":
                    row[key] = None
                    continue
                try:
                    row[key] = float(value)
                except ValueError:
                    row[key] = value
            rows.append(row)
    return rows


def mean_metric(rows: list[dict[str, Any]], metric: str) -> float | None:
    """Return a mean for one metric over rows."""
    values = [float(row[metric]) for row in rows if isinstance(row.get(metric), (int, float))]
    if not values:
        return None
    return sum(values) / len(values)


def build_adaptability(
    time_series_dir: Path,
    scenarios: list[dict[str, Any]],
    window_sec: int = 600,
) -> list[dict[str, Any]]:
    """Build pre/post demand-shift adaptation rows from time-series CSVs."""
    if not time_series_dir.exists():
        return []

    scenario_by_name = {str(scenario["name"]): scenario for scenario in scenarios}
    rows = []
    for path in sorted(time_series_dir.glob("*.csv")):
        scenario_name = infer_scenario_name(path, scenarios)
        if scenario_name is None:
            continue
        scenario = scenario_by_name[scenario_name]
        if scenario.get("pattern") != "axis_swap":
            continue
        warmup_sec = 600
        swap_time = float(scenario.get("swap_time_sec", warmup_sec)) - warmup_sec
        policy = normalize_policy(None, path)
        series = load_time_series_rows(path)
        pre_rows = [
            row
            for row in series
            if swap_time - window_sec <= float(row.get("analysis_time_sec", 0.0)) < swap_time
        ]
        post_rows = [
            row
            for row in series
            if swap_time <= float(row.get("analysis_time_sec", 0.0)) < swap_time + window_sec
        ]
        if not pre_rows or not post_rows:
            continue

        pre_queue = mean_metric(pre_rows, "total_queue_norm")
        post_queue = mean_metric(post_rows, "total_queue_norm")
        pre_balance = mean_metric(pre_rows, "ns_queue_ratio")
        post_balance = mean_metric(post_rows, "ns_queue_ratio")
        recovery_time = None
        if pre_queue is not None:
            for row in post_rows:
                if isinstance(row.get("total_queue_norm"), (int, float)) and float(row["total_queue_norm"]) <= pre_queue:
                    recovery_time = float(row.get("analysis_time_sec", swap_time)) - swap_time
                    break

        rows.append(
            {
                "scenario": scenario_name,
                "policy": policy,
                "source_file": str(path),
                "swap_analysis_time_sec": swap_time,
                "window_sec": window_sec,
                "pre_total_queue_norm": pre_queue,
                "post_total_queue_norm": post_queue,
                "queue_change": (
                    post_queue - pre_queue
                    if pre_queue is not None and post_queue is not None
                    else None
                ),
                "pre_ns_queue_ratio": pre_balance,
                "post_ns_queue_ratio": post_balance,
                "ns_queue_ratio_change": (
                    post_balance - pre_balance
                    if pre_balance is not None and post_balance is not None
                    else None
                ),
                "recovery_time_sec": recovery_time,
            }
        )
    return rows


def build_tables(
    records: list[dict[str, Any]],
    scenarios: list[dict[str, Any]],
    time_series_dir: Path,
) -> dict[str, list[dict[str, Any]]]:
    """Build all panel-analysis tables."""
    core_metrics = [
        "avg_delay_seconds",
        "avg_queue_length_m",
        "avg_waiting_time_seconds",
        "throughput_vehicles",
        "completed_vehicles",
    ]
    return {
        "core_results": build_core_results(records),
        "winners": build_winners(records, "avg_delay_seconds"),
        "improvements_vs_fixed": build_improvements(records, core_metrics),
        "stability": build_stability(
            records,
            ["avg_delay_seconds", "avg_queue_length_m", "throughput_vehicles"],
        ),
        "fairness": build_fairness(records),
        "signal_operations": build_signal_ops(records),
        "adaptability": build_adaptability(time_series_dir, scenarios),
    }


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(description="Generate panel-analysis tables from metric summaries.")
    parser.add_argument("--metrics-dir", default=str(DEFAULT_METRICS_DIR))
    parser.add_argument("--scenario-config", default=str(DEFAULT_SCENARIO_CONFIG))
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR))
    parser.add_argument("--time-series-dir", default=str(DEFAULT_TIME_SERIES_DIR))
    parser.add_argument(
        "--include-all-versions",
        action="store_true",
        help="Use every matching summary instead of latest scenario-policy pairs.",
    )
    return parser.parse_args()


def main() -> None:
    """CLI entry point."""
    args = parse_args()
    scenarios = load_scenarios(Path(args.scenario_config))
    records = load_summary_records(Path(args.metrics_dir), scenarios)
    if not args.include_all_versions:
        records = choose_latest_records(records)
    tables = build_tables(records, scenarios, Path(args.time_series_dir))
    write_outputs(Path(args.output_dir), tables)
    print(f"saved_panel_analysis={Path(args.output_dir) / 'panel_analysis.json'}")


if __name__ == "__main__":
    main()
