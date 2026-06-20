"""Evaluation entry point for DQN signal-control policies."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.run_evaluate import (
    aggregate_run_summaries,
    build_artifact_paths,
    build_edge_free_flow_times,
    build_route_context,
    print_summary,
    resolve_run_seed,
    resolve_sumocfg_inputs,
    summarize_output_artifacts,
    build_time_series_row,
    write_time_series_rows,
)
from scripts.run_train import build_env, resolve_signal_profile_arg
from scripts.run_train_dqn import build_dqn_training_config
from src.agent.dqn_agent import DQNAgent
from src.utils.config_loader import load_config, resolve_signal_config
from src.utils.continuous_state_encoder import ContinuousStateEncoder


def action_label(action: int) -> str:
    """Return a stable label for DQN action summaries."""
    if action == 0:
        return "extend"
    return "switch"


def validate_dqn_state_schema(
    agent: DQNAgent,
    state_encoder: ContinuousStateEncoder,
    model_path: Path,
) -> None:
    """Fail fast when a DQN checkpoint does not match the current encoder."""
    if agent.state_size != state_encoder.state_size:
        raise ValueError(
            f"Model {model_path} uses state_size={agent.state_size}, "
            f"but the current DQN encoder emits {state_encoder.state_size} features."
        )
    if (
        agent.state_schema_version is not None
        and int(agent.state_schema_version) != state_encoder.state_schema_version
    ):
        raise ValueError(
            f"Model {model_path} uses state_schema_version="
            f"{agent.state_schema_version}, but the current DQN schema is "
            f"{state_encoder.state_schema_version}."
        )


def evaluate_once(
    args: argparse.Namespace,
    training_config: dict,
    signal_config: dict,
    state_encoder: ContinuousStateEncoder,
    route_free_flow_times: dict[str, float],
    flow_routes: dict[str, str],
    outbound_edges: set[str],
    run_index: int,
    run_seed: int | None,
) -> dict:
    """Run one DQN evaluation episode."""
    agent = DQNAgent.load(args.model_path, device=args.device, seed=run_seed)
    validate_dqn_state_schema(agent, state_encoder, Path(args.model_path))
    tripinfo_path, queue_path, edge_data_path = build_artifact_paths(
        args,
        run_index if args.runs > 1 else None,
    )
    env = build_env(
        training_config=training_config,
        signal_config=signal_config,
        sumo_binary=args.sumo_binary,
        sumocfg_path=Path(args.sumocfg),
        sumo_seed=run_seed,
    )
    env.tripinfo_output_path = str(tripinfo_path)
    env.queue_output_path = str(queue_path)
    env.edge_data_output_path = str(edge_data_path)

    try:
        env.reset()
        observation = env.get_observation()
        state = state_encoder.encode(env, observation)
        done = False
        total_reward = 0.0
        step_index = 0
        total_queue_sum = 0.0
        delay_sum = 0.0
        max_total_queue = 0.0
        action_counts: Counter[str] = Counter()
        phase_green_seconds: Counter[int] = Counter()
        time_series_rows: list[dict] = []

        while not done:
            valid_actions = env.get_valid_actions()
            action = agent.greedy_action(state, valid_actions)
            _, reward, done, info = env.step(action)
            observation = info["observation"]
            state = state_encoder.encode(env, observation)
            total_reward += reward
            step_index += 1

            total_queue = float(observation["total_queue_norm"])
            avg_delay = float(observation["avg_delay_norm"])
            total_queue_sum += total_queue
            delay_sum += avg_delay
            max_total_queue = max(max_total_queue, total_queue)
            action_counts[action_label(action)] += 1
            phase_green_seconds[int(observation["phase_id"])] += env.decision_interval_sec
            if args.time_series_path:
                time_series_rows.append(
                    build_time_series_row(
                        run_index + 1,
                        step_index,
                        env.step_count,
                        observation,
                        action,
                        reward,
                        info.get("elapsed_seconds"),
                    )
                )

            if args.step_log:
                action_text = "extend" if action == 0 else f"switch_to_phase_index_{action - 1}"
                print(
                    f"run={run_index + 1} "
                    f"step={step_index} "
                    f"phase={observation['phase_id']} "
                    f"action={action_text} "
                    f"reward={reward:.3f} "
                    f"total_reward={total_reward:.3f}"
                )
    finally:
        env.close()

    if step_index == 0:
        raise RuntimeError("No DQN evaluation steps were executed.")

    summary = {
        "policy": "dqn",
        "run_index": run_index + 1,
        "seed": run_seed,
        "steps": step_index,
        "total_reward": total_reward,
        "avg_reward": total_reward / step_index,
        "avg_total_queue": total_queue_sum / step_index,
        "max_total_queue": max_total_queue,
        "avg_delay": delay_sum / step_index,
        "extend_count": action_counts["extend"],
        "switch_count": action_counts["switch"],
        "phase_green_seconds": dict(sorted(phase_green_seconds.items())),
    }
    summarize_output_artifacts(
        summary,
        queue_path,
        tripinfo_path,
        edge_data_path,
        route_free_flow_times,
        flow_routes,
        outbound_edges,
    )
    if args.time_series_path:
        write_time_series_rows(
            Path(args.time_series_path).resolve(),
            time_series_rows,
            append=run_index > 0,
        )
    return summary


def evaluate(args: argparse.Namespace) -> None:
    """Run one or more DQN evaluation episodes."""
    training_config = build_dqn_training_config(load_config(Path(args.training_config)))
    signal_config = resolve_signal_config(
        load_config(Path(args.signal_config)),
        resolve_signal_profile_arg(args),
        control_mode="rl",
    )
    state_encoder = ContinuousStateEncoder(phase_count=len(signal_config["phases"]))
    net_path, route_paths = resolve_sumocfg_inputs(Path(args.sumocfg))
    edge_times = build_edge_free_flow_times(net_path)
    route_edges, route_free_flow_times, flow_routes = build_route_context(route_paths, edge_times)
    outbound_edges = {edges[-1] for edges in route_edges.values() if edges}

    summaries = [
        evaluate_once(
            args=args,
            training_config=training_config,
            signal_config=signal_config,
            state_encoder=state_encoder,
            route_free_flow_times=route_free_flow_times,
            flow_routes=flow_routes,
            outbound_edges=outbound_edges,
            run_index=run_index,
            run_seed=resolve_run_seed(args, run_index),
        )
        for run_index in range(args.runs)
    ]
    summary = aggregate_run_summaries(summaries)
    print_summary(summary)

    if args.summary_path:
        summary_path = Path(args.summary_path).resolve()
        summary_path.parent.mkdir(parents=True, exist_ok=True)
        summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
        print(f"saved_summary={summary_path}")


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(description="Evaluate a trained SUMO DQN agent.")
    parser.add_argument(
        "--training-config",
        default=str(ROOT / "configs" / "training.json"),
    )
    parser.add_argument(
        "--signal-config",
        default=str(ROOT / "configs" / "signal_config.json"),
    )
    parser.add_argument(
        "--signal-profile",
        default=None,
        help="Signal timing profile to use. If omitted, inferred from --sumocfg.",
    )
    parser.add_argument(
        "--scenario-config",
        default=str(ROOT / "configs" / "scenario_definitions.json"),
        help="Scenario definitions used to infer the signal profile.",
    )
    parser.add_argument("--sumocfg", required=True)
    parser.add_argument("--sumo-binary", default="sumo")
    parser.add_argument(
        "--model-path",
        default=str(ROOT / "outputs" / "models" / "dqn_model.pt"),
    )
    parser.add_argument("--summary-path", default=None)
    parser.add_argument(
        "--time-series-path",
        default=None,
        help="Optional CSV path for per-decision time-series metrics.",
    )
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--device", default="cpu", choices=["cpu", "cuda"])
    parser.add_argument("--step-log", action="store_true")
    args = parser.parse_args()
    args.policy = "dqn"
    if args.runs < 1:
        parser.error("--runs must be at least 1")
    return args


def main() -> None:
    """CLI entry point."""
    evaluate(parse_args())


if __name__ == "__main__":
    main()
