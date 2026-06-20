"""Evaluation entry point for trained, untrained, and fixed-time policies."""

from __future__ import annotations

import argparse
import csv
import json
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from typing import Iterable

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.run_train import build_agent, build_env
from scripts.run_train import resolve_signal_profile_arg
from src.agent.q_learning_agent import QLearningAgent
from src.controller.signal_controller import Action
from src.env.sumo_env import SumoEnv, traci
from src.utils.config_loader import load_config, resolve_signal_config
from src.utils.state_encoder import StateEncoder


def build_policy_agent(
    args: argparse.Namespace,
    training_config: dict,
    seed: int | None = None,
) -> QLearningAgent | None:
    """Build either a trained or fresh Q-learning agent."""
    if args.policy == "full_actuated":
        return None

    if args.policy == "trained":
        agent = QLearningAgent.load(args.model_path, seed=seed)
        validate_agent_state_schema(agent, Path(args.model_path))
        return agent

    agent = build_agent(training_config, seed=seed)
    agent.epsilon = 0.0
    return agent


def validate_agent_state_schema(agent: QLearningAgent, model_path: Path) -> None:
    """Fail fast when an old Q-table cannot represent the current state encoder."""
    expected_size = StateEncoder.STATE_SIZE
    expected_schema = StateEncoder.STATE_SCHEMA_VERSION

    if agent.state_size is not None and int(agent.state_size) != expected_size:
        raise ValueError(
            f"Model {model_path} was trained with state_size={agent.state_size}, "
            f"but the current encoder emits state_size={expected_size}. "
            "Retrain the model with the current code before evaluating it."
        )

    if (
        agent.state_schema_version is not None
        and int(agent.state_schema_version) != expected_schema
    ):
        raise ValueError(
            f"Model {model_path} was trained with state_schema_version="
            f"{agent.state_schema_version}, but the current schema is "
            f"{expected_schema}. Retrain the model with the current code."
        )

    observed_sizes = {len(state) for state in agent.q_table}
    if observed_sizes and observed_sizes != {expected_size}:
        raise ValueError(
            f"Model {model_path} contains Q-table state lengths "
            f"{sorted(observed_sizes)}, but the current encoder emits "
            f"{expected_size} values. Retrain the model with the current code."
        )

    if agent.state_size is None or agent.state_schema_version is None:
        print(
            "warning=model_missing_state_schema_metadata "
            f"path={model_path} inferred_state_sizes={sorted(observed_sizes)}"
        )


def choose_action(args: argparse.Namespace, env, agent: QLearningAgent, state: tuple) -> int:
    """Select the next action for the requested policy."""
    valid_actions = env.get_valid_actions()
    if args.policy == "fixed_time":
        preferred = (
            int(Action.SWITCH)
            if env.signal_controller.elapsed_green >= env.signal_controller.current_phase.base_green
            else int(Action.EXTEND_5S)
        )
        if preferred in valid_actions:
            return preferred
        return valid_actions[0]

    return agent.greedy_action(state, valid_actions)


def classify_los(delay_seconds: float) -> str:
    """Map delay to an FHWA-style LOS grade."""
    if delay_seconds <= 10:
        return "A"
    if delay_seconds <= 20:
        return "B"
    if delay_seconds <= 35:
        return "C"
    if delay_seconds <= 55:
        return "D"
    if delay_seconds <= 80:
        return "E"
    return "F"


def percentile(values: list[float], ratio: float) -> float:
    """Compute a percentile without external dependencies."""
    if not values:
        return 0.0
    ordered = sorted(values)
    index = int(round((len(ordered) - 1) * ratio))
    return ordered[index]


def resolve_sumocfg_inputs(sumocfg_path: Path) -> tuple[Path, list[Path]]:
    """Resolve network and route file paths from a SUMO config."""
    tree = ET.parse(sumocfg_path)
    root = tree.getroot()
    input_node = root.find("input")
    if input_node is None:
        raise ValueError(f"Missing <input> section in {sumocfg_path}")

    net_node = input_node.find("net-file")
    route_node = input_node.find("route-files")
    if net_node is None or "value" not in net_node.attrib:
        raise ValueError(f"Missing net-file in {sumocfg_path}")
    if route_node is None or "value" not in route_node.attrib:
        raise ValueError(f"Missing route-files in {sumocfg_path}")

    net_path = (sumocfg_path.parent / net_node.attrib["value"]).resolve()
    route_paths = [
        (sumocfg_path.parent / route_name.strip()).resolve()
        for route_name in route_node.attrib["value"].split(",")
        if route_name.strip()
    ]
    return net_path, route_paths


def build_edge_free_flow_times(net_path: Path) -> dict[str, float]:
    """Build free-flow travel times for non-internal edges."""
    tree = ET.parse(net_path)
    root = tree.getroot()
    edge_times: dict[str, float] = {}

    for edge in root.findall("edge"):
        edge_id = edge.attrib.get("id", "")
        if not edge_id or edge_id.startswith(":"):
            continue

        lanes = edge.findall("lane")
        lane_times: list[float] = []
        for lane in lanes:
            length = float(lane.attrib.get("length", 0.0))
            speed = float(lane.attrib.get("speed", 0.0))
            if length > 0 and speed > 0:
                lane_times.append(length / speed)
        if lane_times:
            edge_times[edge_id] = sum(lane_times) / len(lane_times)

    return edge_times


def build_route_context(
    route_paths: Iterable[Path],
    edge_times: dict[str, float],
) -> tuple[dict[str, tuple[str, ...]], dict[str, float], dict[str, str]]:
    """Return route definitions, free-flow times, and flow-to-route mapping."""
    route_edges: dict[str, tuple[str, ...]] = {}
    route_free_flow_times: dict[str, float] = {}
    flow_routes: dict[str, str] = {}

    for route_path in route_paths:
        tree = ET.parse(route_path)
        root = tree.getroot()
        for route in root.findall("route"):
            route_id = route.attrib.get("id", "")
            edges = tuple(edge for edge in route.attrib.get("edges", "").split() if edge)
            if not route_id or not edges:
                continue
            route_edges[route_id] = edges
            route_free_flow_times[route_id] = sum(edge_times.get(edge, 0.0) for edge in edges)
        for flow in root.findall("flow"):
            flow_id = flow.attrib.get("id", "")
            route_id = flow.attrib.get("route", "")
            if flow_id and route_id:
                flow_routes[flow_id] = route_id
        for vehicle in root.findall("vehicle"):
            vehicle_id = vehicle.attrib.get("id", "")
            route_id = vehicle.attrib.get("route", "")
            if vehicle_id and route_id:
                flow_routes[vehicle_id] = route_id

    return route_edges, route_free_flow_times, flow_routes


def resolve_trip_route_id(
    trip: ET.Element,
    route_free_flow_times: dict[str, float],
    flow_routes: dict[str, str],
) -> str:
    """Resolve a SUMO tripinfo element to the route id used in the route file."""
    route_id = str(trip.attrib.get("route", ""))
    if route_id in route_free_flow_times:
        return route_id

    vehicle_id = str(trip.attrib.get("id", ""))
    if vehicle_id in flow_routes:
        return flow_routes[vehicle_id]

    if "." in vehicle_id:
        flow_id = vehicle_id.rsplit(".", 1)[0]
        if flow_id in flow_routes:
            return flow_routes[flow_id]

    return route_id


def summarize_tripinfo_metrics(
    path: Path,
    route_free_flow_times: dict[str, float],
    flow_routes: dict[str, str],
) -> dict:
    """Parse tripinfo.xml into project metrics."""
    tree = ET.parse(path)
    root = tree.getroot()
    trips = root.findall("tripinfo")
    if not trips:
        return {}

    grouped: dict[str, list[ET.Element]] = {"eb": [], "wb": [], "nb": [], "sb": []}
    total_duration = 0.0
    total_time_loss = 0.0
    total_delay = 0.0
    total_waiting_time = 0.0
    total_waiting_count = 0.0
    emission_totals = {
        "co2_mg": 0.0,
        "co_mg": 0.0,
        "hc_mg": 0.0,
        "nox_mg": 0.0,
        "pmx_mg": 0.0,
        "fuel_ml": 0.0,
        "electricity_wh": 0.0,
    }
    finished_vehicles = 0

    for trip in trips:
        route_id = resolve_trip_route_id(trip, route_free_flow_times, flow_routes)
        prefix = route_id[:2].lower()
        if prefix in grouped:
            grouped[prefix].append(trip)

        duration = float(trip.attrib.get("duration", 0.0))
        time_loss = float(trip.attrib.get("timeLoss", 0.0))
        free_flow = route_free_flow_times.get(route_id, 0.0)
        delay = max(0.0, duration - free_flow)

        total_duration += duration
        total_time_loss += time_loss
        total_delay += delay
        total_waiting_time += float(trip.attrib.get("waitingTime", 0.0))
        total_waiting_count += float(trip.attrib.get("waitingCount", 0.0))
        if float(trip.attrib.get("arrival", -1.0)) >= 0.0:
            finished_vehicles += 1

        emissions = trip.find("emissions")
        if emissions is not None:
            emission_totals["co2_mg"] += float(emissions.attrib.get("CO2_abs", 0.0))
            emission_totals["co_mg"] += float(emissions.attrib.get("CO_abs", 0.0))
            emission_totals["hc_mg"] += float(emissions.attrib.get("HC_abs", 0.0))
            emission_totals["nox_mg"] += float(emissions.attrib.get("NOx_abs", 0.0))
            emission_totals["pmx_mg"] += float(emissions.attrib.get("PMx_abs", 0.0))
            emission_totals["fuel_ml"] += float(emissions.attrib.get("fuel_abs", 0.0))
            emission_totals["electricity_wh"] += float(
                emissions.attrib.get("electricity_abs", 0.0)
            )

    def group_delay(items: list[ET.Element]) -> float:
        if not items:
            return 0.0
        delay_sum = 0.0
        for item in items:
            route_id = resolve_trip_route_id(item, route_free_flow_times, flow_routes)
            duration = float(item.attrib.get("duration", 0.0))
            free_flow = route_free_flow_times.get(route_id, 0.0)
            delay_sum += max(0.0, duration - free_flow)
        return delay_sum / len(items)

    avg_delay_seconds = total_delay / len(trips)
    approach_avg_delay_seconds = {
        approach: group_delay(items) for approach, items in grouped.items()
    }

    summary = {
        "completed_vehicles": finished_vehicles,
        "avg_delay_seconds": avg_delay_seconds,
        "avg_time_loss_seconds": total_time_loss / len(trips),
        "avg_travel_time_seconds": total_duration / len(trips),
        "total_waiting_time_seconds": total_waiting_time,
        "avg_waiting_time_seconds": total_waiting_time / len(trips),
        "avg_waiting_count_per_vehicle": total_waiting_count / len(trips),
        "intersection_los": classify_los(avg_delay_seconds),
        "approach_avg_delay_seconds": approach_avg_delay_seconds,
        "approach_los": {
            approach: classify_los(delay)
            for approach, delay in approach_avg_delay_seconds.items()
        },
    }
    for metric_name, total_value in emission_totals.items():
        summary[f"total_{metric_name}"] = total_value
        summary[f"avg_{metric_name}_per_vehicle"] = total_value / len(trips)
    return summary


def summarize_edge_metrics(path: Path, outbound_edges: set[str]) -> dict:
    """Parse edgeData output into discharge-style throughput metrics."""
    tree = ET.parse(path)
    root = tree.getroot()

    outbound_discharge_total = 0.0
    outbound_by_edge: Counter[str] = Counter()
    for interval in root.findall("interval"):
        for edge in interval.findall("edge"):
            edge_id = edge.attrib.get("id", "")
            if edge_id not in outbound_edges:
                continue
            # On the modeled intersection, entering an outbound edge means the
            # vehicle has discharged through the intersection stop line.
            discharge_count = float(edge.attrib.get("entered", 0.0))
            if discharge_count <= 0.0:
                discharge_count = float(edge.attrib.get("left", 0.0))
            outbound_discharge_total += discharge_count
            outbound_by_edge[edge_id] += discharge_count

    if outbound_discharge_total <= 0:
        return {}

    return {
        "throughput_vehicles": int(round(outbound_discharge_total)),
        "throughput_by_outbound_edge": {
            edge_id: int(round(count))
            for edge_id, count in sorted(outbound_by_edge.items())
        },
    }


def summarize_queue_metrics(path: Path) -> dict:
    """Parse queue.xml into mean/max/95th queue length metrics."""
    tree = ET.parse(path)
    root = tree.getroot()
    queue_values = [
        float(elem.attrib["queueing_length"])
        for elem in root.iter()
        if "queueing_length" in elem.attrib
    ]
    if not queue_values:
        return {}

    return {
        "avg_queue_length_m": sum(queue_values) / len(queue_values),
        "max_queue_length_m": max(queue_values),
        "p95_queue_length_m": percentile(queue_values, 0.95),
    }


def print_summary(summary: dict) -> None:
    """Print a readable evaluation summary."""
    print("\n=== Evaluation Summary ===")
    print(f"policy={summary['policy']}")
    print(f"steps={summary['steps']}")
    if summary.get("total_reward") is not None:
        print(f"total_reward={summary['total_reward']:.3f}")
    if summary.get("avg_reward") is not None:
        print(f"avg_reward={summary['avg_reward']:.3f}")
    print(f"avg_total_queue={summary['avg_total_queue']:.3f}")
    print(f"max_total_queue={summary['max_total_queue']:.3f}")
    print(f"avg_delay={summary['avg_delay']:.3f}")
    if "avg_delay_seconds" in summary:
        throughput_vehicles = summary.get(
            "throughput_vehicles",
            summary.get("completed_vehicles", 0),
        )
        print(f"avg_delay_seconds={summary['avg_delay_seconds']:.3f}")
        print(f"avg_time_loss_seconds={summary['avg_time_loss_seconds']:.3f}")
        print(f"avg_queue_length_m={summary['avg_queue_length_m']:.3f}")
        print(f"max_queue_length_m={summary['max_queue_length_m']:.3f}")
        print(f"p95_queue_length_m={summary['p95_queue_length_m']:.3f}")
        print(f"avg_waiting_time_seconds={summary['avg_waiting_time_seconds']:.3f}")
        print(f"avg_waiting_count_per_vehicle={summary['avg_waiting_count_per_vehicle']:.3f}")
        print(f"throughput_vehicles={throughput_vehicles}")
        print(f"completed_vehicles={summary['completed_vehicles']}")
        print(f"avg_travel_time_seconds={summary['avg_travel_time_seconds']:.3f}")
        print(f"intersection_los={summary['intersection_los']}")
    if "extend_count" in summary:
        print(f"extend_count={summary['extend_count']}")
    if "switch_count" in summary:
        print(f"switch_count={summary['switch_count']}")
    print(f"phase_green_seconds={summary['phase_green_seconds']}")


def build_artifact_paths(
    args: argparse.Namespace,
    run_index: int | None = None,
) -> tuple[Path, Path, Path]:
    """Choose stable artifact paths that SUMO can write to."""
    if args.summary_path:
        summary_path = Path(args.summary_path).resolve()
        base_dir = summary_path.parent / "artifacts"
        stem = summary_path.stem
    else:
        base_dir = ROOT / "outputs" / "metrics" / "artifacts"
        stem = f"{Path(args.sumocfg).stem}_{args.policy}"

    if run_index is not None:
        stem = f"{stem}_run{run_index + 1}"

    base_dir.mkdir(parents=True, exist_ok=True)
    return (
        (base_dir / f"{stem}_tripinfo.xml").resolve(),
        (base_dir / f"{stem}_queue.xml").resolve(),
        (base_dir / f"{stem}_edgedata.xml").resolve(),
    )


def aggregate_queue_ratio(lane_ids: list[str], lane_storage_lengths: dict[str, float]) -> float:
    """Compute the normalized queue ratio for a set of lanes."""
    if not lane_ids:
        return 0.0

    ratios: list[float] = []
    for lane_id in lane_ids:
        if lane_id not in lane_storage_lengths:
            continue
        halting_number = traci.lane.getLastStepHaltingNumber(lane_id)
        storage_length = float(lane_storage_lengths[lane_id])
        if storage_length <= 0:
            continue
        ratios.append(min(1.0, (float(halting_number) * 7.5) / storage_length))

    if not ratios:
        return 0.0
    return sum(ratios) / len(ratios)


def build_approach_lanes(lane_ids: list[str]) -> dict[str, list[str]]:
    """Group lane ids by intersection approach prefix."""
    approach_lanes: dict[str, list[str]] = {
        "west": [],
        "east": [],
        "north": [],
        "south": [],
    }
    for lane_id in lane_ids:
        for approach in approach_lanes:
            if lane_id.startswith(f"{approach}_in_"):
                approach_lanes[approach].append(lane_id)
                break
    return approach_lanes


def estimate_delay_norm(lane_ids: list[str]) -> float:
    """Estimate normalized delay from speed loss."""
    if not lane_ids:
        return 0.0

    speeds: list[float] = []
    allowed_speeds: list[float] = []
    for lane_id in lane_ids:
        mean_speed = traci.lane.getLastStepMeanSpeed(lane_id)
        max_speed = traci.lane.getMaxSpeed(lane_id)
        if max_speed <= 0:
            continue
        speeds.append(mean_speed)
        allowed_speeds.append(max_speed)

    if not speeds or not allowed_speeds:
        return 0.0

    speed_ratio = (sum(speeds) / len(speeds)) / (sum(allowed_speeds) / len(allowed_speeds))
    return max(0.0, min(1.0, 1.0 - speed_ratio))


def build_sumo_output_cmd(
    sumo_binary: str,
    sumocfg_path: Path,
    tripinfo_path: Path,
    queue_path: Path,
    edge_data_path: Path,
    sumo_seed: int | None = None,
) -> list[str]:
    """Build a SUMO command with the common output artifacts enabled."""
    additional_path = SumoEnv._write_edge_data_additional_file(edge_data_path)
    additional_files = [
        *resolve_sumocfg_additional_files(sumocfg_path),
        str(additional_path),
    ]
    cmd = [
        sumo_binary,
        "-c",
        str(sumocfg_path),
        "--tripinfo-output",
        str(tripinfo_path),
        "--tripinfo-output.write-unfinished",
        "true",
        "--device.emissions.probability",
        "1",
        "--queue-output",
        str(queue_path),
        "--queue-output.period",
        "1",
        "--additional-files",
        ",".join(additional_files),
    ]
    if sumo_seed is not None:
        cmd.extend(["--seed", str(int(sumo_seed))])
    binary_name = Path(sumo_binary).name.lower()
    if "sumo-gui" in binary_name:
        cmd.extend(["--start", "--quit-on-end"])
    return cmd


def resolve_sumocfg_additional_files(sumocfg_path: Path) -> list[str]:
    """Resolve additional files already declared in a SUMO config."""
    tree = ET.parse(sumocfg_path)
    root = tree.getroot()
    input_node = root.find("input")
    if input_node is None:
        return []

    additional_node = input_node.find("additional-files")
    if additional_node is None or "value" not in additional_node.attrib:
        return []

    resolved: list[str] = []
    for file_name in additional_node.attrib["value"].split(","):
        file_name = file_name.strip()
        if file_name:
            resolved.append(str((sumocfg_path.parent / file_name).resolve()))
    return resolved


def summarize_output_artifacts(
    summary: dict,
    queue_path: Path,
    tripinfo_path: Path,
    edge_data_path: Path,
    route_free_flow_times: dict[str, float],
    flow_routes: dict[str, str],
    outbound_edges: set[str],
) -> dict:
    """Merge SUMO artifact metrics into an evaluation summary."""
    if queue_path.exists():
        summary.update(summarize_queue_metrics(queue_path))
    if tripinfo_path.exists():
        summary.update(summarize_tripinfo_metrics(tripinfo_path, route_free_flow_times, flow_routes))
    if edge_data_path.exists():
        summary.update(summarize_edge_metrics(edge_data_path, outbound_edges))
    return summary


def evaluate_full_actuated(args: argparse.Namespace) -> None:
    """Evaluate a SUMO-controlled full-actuated signal plan."""
    SumoEnv._ensure_traci()
    training_config = load_config(Path(args.training_config))
    signal_config = resolve_signal_config(
        load_config(Path(args.signal_config)),
        resolve_signal_profile_arg(args),
        control_mode="actuated",
    )
    tripinfo_path, queue_path, edge_data_path = build_artifact_paths(args)
    net_path, route_paths = resolve_sumocfg_inputs(Path(args.sumocfg))
    edge_times = build_edge_free_flow_times(net_path)
    route_edges, route_free_flow_times, flow_routes = build_route_context(route_paths, edge_times)
    outbound_edges = {edges[-1] for edges in route_edges.values() if edges}

    warmup_sec = int(training_config.get("warmup_sec", 0))
    max_steps = int(training_config.get("max_steps", 3600))
    lane_storage_lengths = {
        str(lane_id): float(length)
        for lane_id, length in signal_config.get("lane_storage_lengths", {}).items()
    }
    lane_ids = list(lane_storage_lengths)
    approach_lanes = build_approach_lanes(lane_ids)
    ew_lane_ids = [
        lane_id
        for lane_id in lane_ids
        if lane_id.startswith(("east_in_", "west_in_"))
    ]
    ns_lane_ids = [
        lane_id
        for lane_id in lane_ids
        if lane_id.startswith(("north_in_", "south_in_"))
    ]
    green_state_to_phase = {
        str(phase["green_state"]): int(phase["phase_id"])
        for phase in signal_config["phases"]
    }

    traci.start(
        build_sumo_output_cmd(
            args.sumo_binary,
            Path(args.sumocfg),
            tripinfo_path,
            queue_path,
            edge_data_path,
            args.seed,
        )
    )

    try:
        time_series_rows: list[dict] = []
        for _ in range(warmup_sec):
            traci.simulationStep()

        total_queue_sum = 0.0
        delay_sum = 0.0
        max_total_queue = 0.0
        phase_green_seconds: Counter[int] = Counter()
        switch_count = 0
        previous_green_phase: int | None = None
        previous_total_queue = 0.0
        previous_balance = 0.0

        for _ in range(max_steps):
            traci.simulationStep()
            total_queue = aggregate_queue_ratio(lane_ids, lane_storage_lengths)
            avg_delay = estimate_delay_norm(lane_ids)
            approach_queue_ratios = {
                approach: aggregate_queue_ratio(approach_lane_ids, lane_storage_lengths)
                for approach, approach_lane_ids in approach_lanes.items()
            }
            ew_queue_ratio = aggregate_queue_ratio(ew_lane_ids, lane_storage_lengths)
            ns_queue_ratio = aggregate_queue_ratio(ns_lane_ids, lane_storage_lengths)
            current_balance = ns_queue_ratio - ew_queue_ratio
            queue_delta = total_queue - previous_total_queue
            balance_shift = min(1.0, abs(current_balance - previous_balance))
            previous_total_queue = total_queue
            previous_balance = current_balance
            total_queue_sum += total_queue
            delay_sum += avg_delay
            max_total_queue = max(max_total_queue, total_queue)

            current_state = traci.trafficlight.getRedYellowGreenState(signal_config["tls_id"])
            current_green_phase = green_state_to_phase.get(current_state)
            if current_green_phase is not None:
                phase_green_seconds[current_green_phase] += 1
                if (
                    previous_green_phase is not None
                    and current_green_phase != previous_green_phase
                ):
                    switch_count += 1
                previous_green_phase = current_green_phase
            if args.time_series_path and (_ + 1) % int(training_config["decision_interval_sec"]) == 0:
                observation = {
                    "phase_id": current_green_phase,
                    "analysis_elapsed_sec": _ + 1,
                    "total_queue_norm": total_queue,
                    "avg_delay_norm": avg_delay,
                    "approach_queue_ratios": approach_queue_ratios,
                    "ew_queue_ratio": ew_queue_ratio,
                    "ns_queue_ratio": ns_queue_ratio,
                    "balance_shift_norm": balance_shift,
                    "queue_delta_norm": queue_delta,
                }
                time_series_rows.append(
                    build_time_series_row(
                        1,
                        len(time_series_rows) + 1,
                        _ + 1,
                        observation,
                        "sumo_actuated",
                        0.0,
                        training_config["decision_interval_sec"],
                    )
                )
    finally:
        traci.close()

    summary = {
        "policy": args.policy,
        "steps": max_steps,
        "total_reward": None,
        "avg_reward": None,
        "reward_available": False,
        "avg_total_queue": total_queue_sum / max_steps,
        "max_total_queue": max_total_queue,
        "avg_delay": delay_sum / max_steps,
        "switch_count": switch_count,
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
        write_time_series_rows(Path(args.time_series_path).resolve(), time_series_rows)

    print_summary(summary)

    if args.summary_path:
        summary_path = Path(args.summary_path).resolve()
        summary_path.parent.mkdir(parents=True, exist_ok=True)
        summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
        print(f"saved_summary={summary_path}")


def resolve_run_seed(args: argparse.Namespace, run_index: int) -> int | None:
    """Return a deterministic per-run seed when the user supplied a base seed."""
    if args.seed is None:
        return None
    return int(args.seed) + run_index


def aggregate_run_summaries(summaries: list[dict]) -> dict:
    """Average repeated evaluation runs while retaining each run's raw summary."""
    if len(summaries) == 1:
        return summaries[0]

    numeric_keys = sorted(
        {
            key
            for summary in summaries
            for key, value in summary.items()
            if isinstance(value, (int, float)) and value is not None
            and key not in {"run_index", "seed"}
        }
    )
    aggregate = {
        "policy": summaries[0]["policy"],
        "runs": len(summaries),
        "run_summaries": summaries,
    }
    for key in numeric_keys:
        aggregate[key] = sum(float(summary.get(key, 0.0)) for summary in summaries) / len(summaries)

    if "avg_delay_seconds" in aggregate:
        aggregate["intersection_los"] = classify_los(float(aggregate["avg_delay_seconds"]))

    approaches = sorted(
        {
            approach
            for summary in summaries
            for approach in summary.get("approach_avg_delay_seconds", {})
        }
    )
    if approaches:
        aggregate["approach_avg_delay_seconds"] = {
            approach: sum(
                float(summary.get("approach_avg_delay_seconds", {}).get(approach, 0.0))
                for summary in summaries
            )
            / len(summaries)
            for approach in approaches
        }
        aggregate["approach_los"] = {
            approach: classify_los(delay)
            for approach, delay in aggregate["approach_avg_delay_seconds"].items()
        }

    phase_ids = sorted(
        {
            phase_id
            for summary in summaries
            for phase_id in summary.get("phase_green_seconds", {})
        },
        key=lambda value: int(value),
    )
    if phase_ids:
        aggregate["phase_green_seconds"] = {
            phase_id: sum(
                float(summary.get("phase_green_seconds", {}).get(phase_id, 0.0))
                for summary in summaries
            )
            / len(summaries)
            for phase_id in phase_ids
        }

    los_values = [summary.get("intersection_los") for summary in summaries if summary.get("intersection_los")]
    if los_values:
        aggregate["intersection_los_values"] = los_values
    return aggregate


def evaluate_controlled_once(
    args: argparse.Namespace,
    training_config: dict,
    signal_config: dict,
    route_free_flow_times: dict[str, float],
    flow_routes: dict[str, str],
    outbound_edges: set[str],
    run_index: int,
    run_seed: int | None,
) -> dict:
    """Run one controlled-policy evaluation episode."""
    agent = build_policy_agent(args, training_config, seed=run_seed)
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
        state = env.reset()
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
            if agent is None:
                raise RuntimeError("Policy agent was not created for a controlled policy.")
            action = choose_action(args, env, agent, state)
            state, reward, done, info = env.step(action)
            total_reward += reward
            step_index += 1
            observation = info["observation"]
            total_queue = float(observation["total_queue_norm"])
            avg_delay = float(observation["avg_delay_norm"])

            total_queue_sum += total_queue
            delay_sum += avg_delay
            max_total_queue = max(max_total_queue, total_queue)
            action_counts["switch" if action == 1 else "extend"] += 1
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
                print(
                    f"run={run_index + 1} "
                    f"step={step_index} "
                    f"phase={observation['phase_id']} "
                    f"action={'switch' if action == 1 else 'extend'} "
                    f"reward={reward:.3f} "
                    f"total_reward={total_reward:.3f}"
                )
    finally:
        env.close()

    if step_index == 0:
        raise RuntimeError("No evaluation steps were executed.")

    summary = {
        "policy": args.policy,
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


def build_time_series_row(
    run_index: int,
    step_index: int,
    sim_time_sec: int,
    observation: dict,
    action: int | str,
    reward: float,
    elapsed_seconds: int | float | None,
) -> dict:
    """Build one compact time-series row for adaptation analysis."""
    approach = observation.get("approach_queue_ratios", {}) or {}
    return {
        "run_index": run_index,
        "step_index": step_index,
        "sim_time_sec": sim_time_sec,
        "analysis_time_sec": observation.get("analysis_elapsed_sec", sim_time_sec),
        "phase_id": observation.get("phase_id"),
        "action": action,
        "reward": reward,
        "elapsed_seconds": elapsed_seconds,
        "total_queue_norm": observation.get("total_queue_norm"),
        "avg_delay_norm": observation.get("avg_delay_norm"),
        "ew_queue_ratio": observation.get("ew_queue_ratio"),
        "ns_queue_ratio": observation.get("ns_queue_ratio"),
        "balance_shift_norm": observation.get("balance_shift_norm"),
        "queue_delta_norm": observation.get("queue_delta_norm"),
        "west_queue_ratio": approach.get("west"),
        "east_queue_ratio": approach.get("east"),
        "north_queue_ratio": approach.get("north"),
        "south_queue_ratio": approach.get("south"),
    }


def write_time_series_rows(path: Path, rows: list[dict], append: bool = False) -> None:
    """Write or append time-series rows as CSV."""
    if not rows:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = list(rows[0])
    file_exists = path.exists()
    mode = "a" if append else "w"
    with path.open(mode, newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        if not append or not file_exists:
            writer.writeheader()
        writer.writerows(rows)


def evaluate(args: argparse.Namespace) -> None:
    """Run one or more evaluation episodes with the selected policy."""
    if args.policy == "full_actuated":
        if args.runs != 1:
            raise ValueError("--runs is currently supported for trained, untrained, and fixed_time policies.")
        evaluate_full_actuated(args)
        return

    training_config = load_config(Path(args.training_config))
    signal_config = resolve_signal_config(
        load_config(Path(args.signal_config)),
        resolve_signal_profile_arg(args),
        control_mode="rl",
    )
    net_path, route_paths = resolve_sumocfg_inputs(Path(args.sumocfg))
    edge_times = build_edge_free_flow_times(net_path)
    route_edges, route_free_flow_times, flow_routes = build_route_context(route_paths, edge_times)
    outbound_edges = {edges[-1] for edges in route_edges.values() if edges}

    summaries = [
        evaluate_controlled_once(
            args=args,
            training_config=training_config,
            signal_config=signal_config,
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
    parser = argparse.ArgumentParser(description="Evaluate a SUMO control policy.")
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
    parser.add_argument(
        "--sumocfg",
        required=True,
        help="Path to the SUMO .sumocfg scenario file.",
    )
    parser.add_argument(
        "--sumo-binary",
        default="sumo",
        help="SUMO executable name or absolute path.",
    )
    parser.add_argument(
        "--model-path",
        default=str(ROOT / "outputs" / "models" / "q_table.json"),
    )
    parser.add_argument(
        "--policy",
        choices=["trained", "untrained", "fixed_time", "full_actuated"],
        default="trained",
        help=(
            "Evaluate a trained model, a fresh Q-learning agent, a fixed-time "
            "baseline, or a SUMO-controlled full-actuated baseline."
        ),
    )
    parser.add_argument(
        "--step-log",
        action="store_true",
        help="Print per-step evaluation logs.",
    )
    parser.add_argument(
        "--summary-path",
        default=None,
        help="Optional path to save the summary as JSON.",
    )
    parser.add_argument(
        "--time-series-path",
        default=None,
        help="Optional CSV path for per-decision time-series metrics.",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=None,
        help="Optional base seed. Repeated runs use seed, seed+1, ...",
    )
    parser.add_argument(
        "--runs",
        type=int,
        default=1,
        help="Number of repeated evaluation runs to average.",
    )
    args = parser.parse_args()
    if args.runs < 1:
        parser.error("--runs must be at least 1")
    return args


def main() -> None:
    """CLI entry point."""
    evaluate(parse_args())


if __name__ == "__main__":
    main()
