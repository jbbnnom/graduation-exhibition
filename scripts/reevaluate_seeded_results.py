"""Re-evaluate all scenario results with one shared SUMO seed set.

This script intentionally does not retrain Tabular Q or DQN models. It only
re-runs evaluation so each control policy sees the same stochastic demand
realizations within every scenario.
"""

from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.run_evaluate import aggregate_run_summaries, print_summary


SCENARIOS = [
    "scenario_1_random_arrivals",
    "scenario_2_platooned_mainline",
    "scenario_3_demand_swap",
    "scenario_4_traffic_congested",
    "scenario_5_traffic_moderate",
    "scenario_6_traffic_light",
]


def run_command(command: list[str], log_path: Path) -> None:
    """Run a command and tee all process output into a log file."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("w", encoding="utf-8") as log:
        log.write("command=" + " ".join(command) + "\n\n")
        log.flush()
        subprocess.run(
            command,
            cwd=ROOT,
            stdout=log,
            stderr=subprocess.STDOUT,
            check=True,
        )


def python_command(script: str, *args: str) -> list[str]:
    """Return a Python command using the current interpreter."""
    return [sys.executable, script, *args]


def evaluate_repeated_policy(
    scenario: str,
    policy: str,
    seed_base: int,
    runs: int,
    time_series_dir: Path | None = None,
) -> None:
    """Evaluate fixed-time, tabular Q, or DQN with shared seeded runs."""
    metrics_dir = ROOT / "outputs" / "metrics"
    logs_dir = ROOT / "outputs" / "logs"

    if policy == "fixed_time":
        command = python_command(
            "scripts/run_evaluate.py",
            "--sumocfg",
            f"scenarios/baselines/{scenario}_fixed_time.sumocfg",
            "--policy",
            "fixed_time",
            "--summary-path",
            str(metrics_dir / f"{scenario}_fixed_time_eval_current.json"),
            "--runs",
            str(runs),
            "--seed",
            str(seed_base),
        )
        time_series_name = f"{scenario}_fixed_time.csv"
    elif policy == "tabular_q_500":
        command = python_command(
            "scripts/run_evaluate.py",
            "--sumocfg",
            f"scenarios/{scenario}.sumocfg",
            "--policy",
            "trained",
            "--model-path",
            f"outputs/models/{scenario}_tabular_q_500_current.json",
            "--summary-path",
            str(metrics_dir / f"{scenario}_tabular_q_500_eval_current.json"),
            "--runs",
            str(runs),
            "--seed",
            str(seed_base),
        )
        time_series_name = f"{scenario}_tabular_q_500.csv"
    elif policy == "dqn_500_tuned":
        command = python_command(
            "scripts/run_evaluate_dqn.py",
            "--sumocfg",
            f"scenarios/{scenario}.sumocfg",
            "--model-path",
            f"outputs/models/{scenario}_dqn_500_tuned_best.pt",
            "--summary-path",
            str(metrics_dir / f"{scenario}_dqn_500_tuned_eval_current.json"),
            "--runs",
            str(runs),
            "--seed",
            str(seed_base),
            "--device",
            "cpu",
        )
        time_series_name = f"{scenario}_dqn_500_tuned.csv"
    else:
        raise ValueError(f"Unsupported repeated policy: {policy}")

    if time_series_dir is not None:
        command.extend(
            [
                "--time-series-path",
                str(time_series_dir / time_series_name),
            ]
        )

    print(f"evaluating scenario={scenario} policy={policy} seeds={seed_base}-{seed_base + runs - 1}")
    run_command(command, logs_dir / f"{scenario}_{policy}_seeded_eval.log")


def combine_full_actuated_time_series(
    temp_paths: list[Path],
    output_path: Path,
    seed_base: int,
) -> None:
    """Combine one-seed full-actuated time-series files into one repeated-run CSV."""
    rows: list[dict[str, str | int]] = []
    fieldnames: list[str] = []
    for run_index, path in enumerate(temp_paths, start=1):
        if not path.exists():
            continue
        with path.open("r", newline="", encoding="utf-8") as handle:
            reader = csv.DictReader(handle)
            if not fieldnames:
                fieldnames = list(reader.fieldnames or [])
            for row in reader:
                row["run_index"] = run_index
                row["seed"] = seed_base + run_index - 1
                rows.append(row)

    if not rows:
        return

    output_path.parent.mkdir(parents=True, exist_ok=True)
    for extra_field in ["seed"]:
        if extra_field not in fieldnames:
            fieldnames.append(extra_field)
    with output_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def evaluate_full_actuated(
    scenario: str,
    seed_base: int,
    runs: int,
    time_series_dir: Path | None = None,
) -> None:
    """Evaluate full-actuated one seed at a time and aggregate the summaries."""
    metrics_dir = ROOT / "outputs" / "metrics"
    logs_dir = ROOT / "outputs" / "logs"
    temp_dir = metrics_dir / "seeded_full_actuated_runs"
    temp_dir.mkdir(parents=True, exist_ok=True)

    summaries: list[dict] = []
    time_series_paths: list[Path] = []
    for run_index in range(runs):
        seed = seed_base + run_index
        temp_summary = temp_dir / f"{scenario}_full_actuated_seed_{seed}.json"
        command = python_command(
            "scripts/run_evaluate.py",
            "--sumocfg",
            f"scenarios/baselines/{scenario}_full_actuated.sumocfg",
            "--policy",
            "full_actuated",
            "--summary-path",
            str(temp_summary),
            "--seed",
            str(seed),
        )
        if time_series_dir is not None:
            temp_time_series_dir = time_series_dir / "seeded_full_actuated_runs"
            temp_time_series = temp_time_series_dir / f"{scenario}_full_actuated_seed_{seed}.csv"
            command.extend(["--time-series-path", str(temp_time_series)])
            time_series_paths.append(temp_time_series)
        print(f"evaluating scenario={scenario} policy=full_actuated seed={seed}")
        run_command(command, logs_dir / f"{scenario}_full_actuated_seed_{seed}_eval.log")
        summary = json.loads(temp_summary.read_text(encoding="utf-8"))
        summary["run_index"] = run_index + 1
        summary["seed"] = seed
        summaries.append(summary)

    aggregate = aggregate_run_summaries(summaries)
    print_summary(aggregate)
    output_path = metrics_dir / f"{scenario}_full_actuated_eval_current.json"
    output_path.write_text(json.dumps(aggregate, indent=2), encoding="utf-8")
    print(f"saved_summary={output_path}")
    if time_series_dir is not None:
        combine_full_actuated_time_series(
            time_series_paths,
            time_series_dir / f"{scenario}_full_actuated.csv",
            seed_base,
        )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Re-evaluate all six scenarios with shared policy-comparison seeds."
    )
    parser.add_argument(
        "--seed-base",
        type=int,
        default=12001,
        help="First evaluation seed. Repeated runs use seed-base, seed-base+1, ...",
    )
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--scenario", action="append", choices=SCENARIOS)
    parser.add_argument(
        "--time-series-dir",
        default=None,
        help="Optional directory for per-decision evaluation CSV files.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if args.runs < 1:
        raise ValueError("--runs must be at least 1")

    scenarios = args.scenario or SCENARIOS
    time_series_dir = Path(args.time_series_dir).resolve() if args.time_series_dir else None
    for scenario in scenarios:
        evaluate_repeated_policy(
            scenario,
            "fixed_time",
            args.seed_base,
            args.runs,
            time_series_dir,
        )
        evaluate_full_actuated(scenario, args.seed_base, args.runs, time_series_dir)
        evaluate_repeated_policy(
            scenario,
            "tabular_q_500",
            args.seed_base,
            args.runs,
            time_series_dir,
        )
        evaluate_repeated_policy(
            scenario,
            "dqn_500_tuned",
            args.seed_base,
            args.runs,
            time_series_dir,
        )


if __name__ == "__main__":
    main()
