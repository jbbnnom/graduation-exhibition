import argparse
from pathlib import Path

import pytest

from scripts.run_evaluate import (
    build_time_series_row,
    build_artifact_paths,
    summarize_edge_metrics,
    validate_agent_state_schema,
)
from scripts.run_train_dqn import build_balanced_checkpoint_score
from scripts.generate_panel_analysis import (
    build_adaptability,
    build_fairness,
    build_improvements,
    build_signal_ops,
    build_stability,
    build_winners,
)
from scripts.generate_scenarios import resolve_movements
from src.agent.dqn_agent import DQNAgent
from src.agent.q_learning_agent import QLearningAgent
from src.controller.signal_controller import Action, SignalController
from src.env.sumo_env import SumoEnv
from src.utils.config_loader import load_config, resolve_signal_config
from src.utils.config_loader import resolve_signal_profile_for_sumocfg
from src.utils.continuous_state_encoder import ContinuousStateEncoder
from src.utils.state_encoder import StateEncoder


def test_signal_controller_masks_actions() -> None:
    controller = SignalController(
        tls_id="junction_1",
        phases=[
            {
                "phase_id": 0,
                "name": "p0",
                "base_green": 15,
                "min_green": 10,
                "max_green": 20,
                "served_lanes": ["a"],
                "green_state": "Gr",
                "yellow_state": "yr",
            },
            {
                "phase_id": 1,
                "name": "p1",
                "base_green": 15,
                "min_green": 10,
                "max_green": 20,
                "served_lanes": ["b"],
                "green_state": "rG",
                "yellow_state": "ry",
            },
        ],
        decision_interval_sec=5,
    )
    controller.reset()
    assert controller.get_valid_actions() == [int(Action.EXTEND_5S)]

    controller.apply_action(int(Action.EXTEND_5S))
    controller.apply_action(int(Action.EXTEND_5S))
    assert controller.get_valid_actions() == [int(Action.EXTEND_5S), int(Action.SWITCH)]


def test_signal_controller_phase_select_actions_target_specific_phase() -> None:
    controller = SignalController(
        tls_id="junction_1",
        phases=[
            {
                "phase_id": 0,
                "name": "p0",
                "base_green": 15,
                "min_green": 10,
                "max_green": 20,
                "served_lanes": ["a"],
                "green_state": "Grr",
                "yellow_state": "yrr",
            },
            {
                "phase_id": 1,
                "name": "p1",
                "base_green": 15,
                "min_green": 10,
                "max_green": 20,
                "served_lanes": ["b"],
                "green_state": "rGr",
                "yellow_state": "ryr",
            },
            {
                "phase_id": 2,
                "name": "p2",
                "base_green": 15,
                "min_green": 10,
                "max_green": 20,
                "served_lanes": ["c"],
                "green_state": "rrG",
                "yellow_state": "rry",
            },
        ],
        decision_interval_sec=5,
        action_mode="phase_select",
    )
    controller.reset()
    controller.apply_action(int(Action.EXTEND_5S))
    controller.apply_action(int(Action.EXTEND_5S))

    assert controller.get_valid_actions() == [0, 2, 3]

    control_info = controller.apply_action(3)
    assert control_info["phase_changed"] is True
    assert control_info["current_phase_id"] == 2


def test_sumo_env_pressure_action_mask_filters_low_value_phase_switches() -> None:
    controller = SignalController(
        tls_id="junction_1",
        phases=[
            {
                "phase_id": 0,
                "name": "p0",
                "base_green": 15,
                "min_green": 10,
                "max_green": 20,
                "served_lanes": ["a"],
                "green_state": "Grr",
                "yellow_state": "yrr",
            },
            {
                "phase_id": 1,
                "name": "p1",
                "base_green": 15,
                "min_green": 10,
                "max_green": 20,
                "served_lanes": ["b"],
                "green_state": "rGr",
                "yellow_state": "ryr",
            },
            {
                "phase_id": 2,
                "name": "p2",
                "base_green": 15,
                "min_green": 10,
                "max_green": 20,
                "served_lanes": ["c"],
                "green_state": "rrG",
                "yellow_state": "rry",
            },
        ],
        decision_interval_sec=5,
        action_mode="phase_select",
    )
    env = SumoEnv(
        signal_controller=controller,
        state_encoder=StateEncoder([5], 0.3, 0.7, 0.1, 0.05),
        sumo_binary="sumo",
        sumocfg_path="dummy.sumocfg",
        reward_weights={},
        action_mask_config={
            "pressure_aware": True,
            "min_pressure_gap": 0.05,
            "min_target_load": 0.1,
            "always_allow_next_phase": False,
            "always_allow_max_pressure": True,
        },
    )
    lane_loads = {"a": 0.40, "b": 0.42, "c": 0.65}
    env._aggregate_queue_ratio = lambda lane_ids: lane_loads[lane_ids[0]]

    controller.elapsed_green = 10
    assert env.get_valid_actions() == [0, 3]

    controller.elapsed_green = 20
    assert env.get_valid_actions() == [3]


def test_sumo_env_reward_prefers_switching_to_higher_pressure_phase() -> None:
    controller = SignalController(
        tls_id="junction_1",
        phases=[
            {
                "phase_id": 0,
                "name": "p0",
                "base_green": 15,
                "min_green": 10,
                "max_green": 20,
                "served_lanes": ["a"],
                "green_state": "Grr",
                "yellow_state": "yrr",
            },
            {
                "phase_id": 1,
                "name": "p1",
                "base_green": 15,
                "min_green": 10,
                "max_green": 20,
                "served_lanes": ["b"],
                "green_state": "rGr",
                "yellow_state": "ryr",
            },
            {
                "phase_id": 2,
                "name": "p2",
                "base_green": 15,
                "min_green": 10,
                "max_green": 20,
                "served_lanes": ["c"],
                "green_state": "rrG",
                "yellow_state": "rry",
            },
        ],
        decision_interval_sec=5,
        action_mode="phase_select",
    )
    env = SumoEnv(
        signal_controller=controller,
        state_encoder=StateEncoder([5], 0.3, 0.7, 0.1, 0.05),
        sumo_binary="sumo",
        sumocfg_path="dummy.sumocfg",
        reward_weights={
            "total_queue": 0.0,
            "switch_penalty": 0.0,
            "target_pressure_bonus": 1.0,
            "target_pressure_miss_penalty": 1.0,
            "bad_switch_penalty": 1.0,
            "bad_switch_pressure_gap": 0.05,
        },
    )
    env._last_step_stats = {"arrived_vehicles": 0, "departed_vehicles": 0}
    observation = {
        "current_phase_load_ratio": 0.50,
        "phase_load_ratios": {0: 0.50, 1: 0.40, 2: 0.80},
    }

    low_pressure_reward = env.compute_reward(observation, 2)
    high_pressure_reward = env.compute_reward(observation, 3)

    assert high_pressure_reward > low_pressure_reward


def test_sumo_env_next_or_max_pressure_mask_keeps_action_space_conservative() -> None:
    controller = SignalController(
        tls_id="junction_1",
        phases=[
            {
                "phase_id": 0,
                "name": "p0",
                "base_green": 15,
                "min_green": 10,
                "max_green": 30,
                "served_lanes": ["a"],
                "green_state": "Grrr",
                "yellow_state": "yrrr",
            },
            {
                "phase_id": 1,
                "name": "p1",
                "base_green": 15,
                "min_green": 10,
                "max_green": 30,
                "served_lanes": ["b"],
                "green_state": "rGrr",
                "yellow_state": "ryrr",
            },
            {
                "phase_id": 2,
                "name": "p2",
                "base_green": 15,
                "min_green": 10,
                "max_green": 30,
                "served_lanes": ["c"],
                "green_state": "rrGr",
                "yellow_state": "rryr",
            },
            {
                "phase_id": 3,
                "name": "p3",
                "base_green": 15,
                "min_green": 10,
                "max_green": 30,
                "served_lanes": ["d"],
                "green_state": "rrrG",
                "yellow_state": "rrry",
            },
        ],
        decision_interval_sec=5,
        action_mode="phase_select",
    )
    env = SumoEnv(
        signal_controller=controller,
        state_encoder=StateEncoder([5], 0.3, 0.7, 0.1, 0.05),
        sumo_binary="sumo",
        sumocfg_path="dummy.sumocfg",
        reward_weights={},
        action_mask_config={
            "pressure_aware": True,
            "selection_policy": "next_or_max_pressure",
            "min_target_load": 0.1,
            "always_allow_next_phase": True,
            "always_allow_max_pressure": True,
            "max_pressure_requires_gap": True,
            "max_pressure_min_gap": 0.12,
        },
    )
    lane_loads = {"a": 0.30, "b": 0.35, "c": 0.70, "d": 0.55}
    env._aggregate_queue_ratio = lambda lane_ids: lane_loads[lane_ids[0]]

    controller.elapsed_green = 10

    assert env.get_valid_actions() == [0, 2, 3]


def test_sumo_env_switch_cooldown_forces_extension_when_switch_is_allowed() -> None:
    controller = SignalController(
        tls_id="junction_1",
        phases=[
            {
                "phase_id": 0,
                "name": "p0",
                "base_green": 15,
                "min_green": 10,
                "max_green": 30,
                "served_lanes": ["a"],
                "green_state": "Gr",
                "yellow_state": "yr",
            },
            {
                "phase_id": 1,
                "name": "p1",
                "base_green": 15,
                "min_green": 10,
                "max_green": 30,
                "served_lanes": ["b"],
                "green_state": "rG",
                "yellow_state": "ry",
            },
        ],
        decision_interval_sec=5,
        action_mode="phase_select",
    )
    env = SumoEnv(
        signal_controller=controller,
        state_encoder=StateEncoder([5], 0.3, 0.7, 0.1, 0.05),
        sumo_binary="sumo",
        sumocfg_path="dummy.sumocfg",
        reward_weights={},
        action_mask_config={
            "pressure_aware": True,
            "switch_cooldown_sec": 15,
        },
    )
    env._aggregate_queue_ratio = lambda lane_ids: 0.5

    controller.elapsed_green = 10
    assert controller.get_valid_actions() == [0, 2]
    assert env.get_valid_actions() == [0]


def test_sumo_env_reward_charges_lost_time_and_short_green_switching() -> None:
    controller = SignalController(
        tls_id="junction_1",
        phases=[
            {
                "phase_id": 0,
                "name": "p0",
                "base_green": 30,
                "min_green": 10,
                "max_green": 40,
                "served_lanes": ["a"],
                "green_state": "Gr",
                "yellow_state": "yr",
            },
            {
                "phase_id": 1,
                "name": "p1",
                "base_green": 15,
                "min_green": 10,
                "max_green": 30,
                "served_lanes": ["b"],
                "green_state": "rG",
                "yellow_state": "ry",
            },
        ],
        yellow_time=4,
        all_red_time=1,
        decision_interval_sec=5,
        action_mode="phase_select",
    )
    env = SumoEnv(
        signal_controller=controller,
        state_encoder=StateEncoder([5], 0.3, 0.7, 0.1, 0.05),
        sumo_binary="sumo",
        sumocfg_path="dummy.sumocfg",
        reward_weights={
            "total_queue": 0.0,
            "lost_time_penalty": 1.0,
            "short_green_switch_penalty": 1.0,
            "short_green_ratio": 0.8,
        },
    )
    env._last_action_context = {
        "previous_phase_base_green": 30,
        "previous_elapsed_green": 10,
    }
    env._last_step_stats = {"arrived_vehicles": 0, "departed_vehicles": 0}

    reward = env.compute_reward(
        {"current_phase_load_ratio": 0.2, "phase_load_ratios": {0: 0.2, 1: 0.4}},
        2,
    )

    assert reward < -1.0


def test_state_encoder_bins_values() -> None:
    encoder = StateEncoder(
        elapsed_bins=[5, 10, 15],
        low_queue_threshold=0.3,
        high_queue_threshold=0.7,
        balance_threshold=0.15,
        shift_threshold=0.05,
    )
    state = encoder.encode(
        {
            "phase_id": 1,
            "elapsed_sec": 11,
            "current_phase_load_ratio": 0.2,
            "next_phase_load_ratio": 0.9,
            "total_queue_norm": 0.9,
            "ew_queue_ratio": 0.1,
            "ns_queue_ratio": 0.5,
            "balance_shift_norm": 0.09,
            "spillback_penalty": 1.0,
        }
    )
    assert state == (1, 2, 0, 2, 2, 2, 1, 1)


def test_reward_throughput_bonus_uses_arrivals_not_departures() -> None:
    controller = SignalController(
        tls_id="junction_1",
        phases=[
            {
                "phase_id": 0,
                "name": "p0",
                "base_green": 15,
                "min_green": 10,
                "max_green": 20,
                "served_lanes": ["a"],
                "green_state": "G",
                "yellow_state": "y",
            }
        ],
        decision_interval_sec=5,
    )
    encoder = StateEncoder(
        elapsed_bins=[5],
        low_queue_threshold=0.3,
        high_queue_threshold=0.7,
        balance_threshold=0.1,
        shift_threshold=0.05,
    )
    env = SumoEnv(
        signal_controller=controller,
        state_encoder=encoder,
        sumo_binary="sumo",
        sumocfg_path="dummy.sumocfg",
        reward_weights={"throughput_bonus": 1.0},
    )

    env._last_step_stats = {"arrived_vehicles": 0, "departed_vehicles": 10}
    assert env.compute_reward({}, int(Action.EXTEND_5S)) == 0.0

    env._last_step_stats = {"arrived_vehicles": 5, "departed_vehicles": 0}
    assert env.compute_reward({}, int(Action.EXTEND_5S)) == 0.5


def test_evaluate_rejects_incompatible_q_table_state_size() -> None:
    agent = QLearningAgent(
        alpha=0.1,
        gamma=0.95,
        epsilon_start=0.0,
        epsilon_end=0.0,
        epsilon_decay=1.0,
        state_schema_version=StateEncoder.STATE_SCHEMA_VERSION,
        state_size=4,
    )
    agent.q_table[(0, 1, 2, 3)] = [0.0, 1.0]

    with pytest.raises(ValueError, match="state_size=4"):
        validate_agent_state_schema(agent, "old_q_table.json")


def test_build_artifact_paths_resolves_relative_summary_path() -> None:
    args = argparse.Namespace(
        summary_path="outputs/metrics/test_summary.json",
        sumocfg="scenarios/scenario_1_random_arrivals.sumocfg",
        policy="trained",
    )

    tripinfo_path, queue_path, edge_data_path = build_artifact_paths(args)

    assert tripinfo_path.is_absolute()
    assert queue_path.is_absolute()
    assert edge_data_path.is_absolute()


def test_edge_throughput_uses_entered_on_outbound_edges() -> None:
    summary = summarize_edge_metrics(
        Path("tests/fixtures/edge_data_entered.xml"),
        {"east_out_edge", "west_out_edge"},
    )

    assert summary["throughput_vehicles"] == 12
    assert summary["throughput_by_outbound_edge"] == {
        "east_out_edge": 7,
        "west_out_edge": 5,
    }


def test_resolve_signal_profile_uses_document_timing() -> None:
    signal_config = load_config(Path("configs/signal_config.json"))

    moderate_rl = resolve_signal_config(signal_config, "moderate", control_mode="rl")
    light_rl = resolve_signal_config(signal_config, "light", control_mode="rl")
    moderate_actuated = resolve_signal_config(
        signal_config,
        "moderate",
        control_mode="actuated",
    )
    light_actuated = resolve_signal_config(
        signal_config,
        "light",
        control_mode="actuated",
    )

    assert moderate_rl["yellow_time"] == 4
    assert moderate_rl["all_red_time"] == 1
    assert moderate_rl["fixed_cycle_sec"] == 108
    assert [phase["base_green"] for phase in moderate_rl["phases"]] == [17, 36, 10, 25]
    assert [phase["min_green"] for phase in moderate_rl["phases"]] == [15, 25, 10, 20]
    assert [phase["max_green"] for phase in moderate_rl["phases"]] == [30, 60, 20, 40]
    assert light_rl["fixed_cycle_sec"] == 114
    assert [phase["base_green"] for phase in light_rl["phases"]] == [18, 38, 11, 27]
    assert [phase["max_green"] for phase in moderate_actuated["phases"]] == [16, 34, 10, 24]
    assert [phase["base_green"] for phase in moderate_actuated["phases"]] == [8, 17, 5, 12]
    assert [phase["max_green"] for phase in light_actuated["phases"]] == [12, 27, 9, 18]
    assert [phase["base_green"] for phase in light_actuated["phases"]] == [4, 9, 3, 6]
    assert [phase["min_green"] for phase in moderate_actuated["phases"]] == [
        8.1,
        8.1,
        8.1,
        8.1,
    ]


def test_resolve_movements_applies_traffic_level_volume_profile() -> None:
    scenario_config = load_config(Path("configs/scenario_definitions.json"))
    light_scenario = next(
        scenario
        for scenario in scenario_config["scenarios"]
        if scenario["name"] == "scenario_6_traffic_light"
    )

    movements = resolve_movements(scenario_config, light_scenario)

    volumes = {movement["id"]: movement["vehsPerHour"] for movement in movements}
    assert volumes["eb_th"] == 816
    assert volumes["wb_rt"] == 110
    assert volumes["sb_th"] == 572


def test_signal_profile_can_be_inferred_from_sumocfg_name() -> None:
    scenario_config = load_config(Path("configs/scenario_definitions.json"))

    assert (
        resolve_signal_profile_for_sumocfg(
            Path("scenarios/scenario_5_traffic_moderate.sumocfg"),
            scenario_config,
        )
        == "moderate"
    )
    assert (
        resolve_signal_profile_for_sumocfg(
            Path("scenarios/baselines/scenario_6_traffic_light_full_actuated.sumocfg"),
            scenario_config,
        )
        == "light"
    )


def test_sumo_env_estimates_arrival_rate_from_route_profile() -> None:
    rate = SumoEnv._estimate_route_arrival_rate(
        Path("scenarios/scenario_6_traffic_light.sumocfg"),
        analysis_begin=600,
        analysis_end=4200,
    )

    expected_hourly_volume = 3871
    assert rate == pytest.approx(expected_hourly_volume / 3600, rel=0.01)


def test_dqn_discount_uses_elapsed_action_duration() -> None:
    agent = DQNAgent(
        state_size=2,
        action_size=2,
        hidden_sizes=[4],
        gamma=0.95,
        learning_rate=0.001,
        epsilon_start=0.0,
        epsilon_end=0.0,
        epsilon_decay=1.0,
        buffer_size=10,
        batch_size=2,
        target_update_steps=10,
        train_every_steps=1,
        warmup_transitions=2,
        gradient_clip=1.0,
        seed=3,
    )

    assert agent.discount_for_elapsed(5, 5) == pytest.approx(0.95)
    assert agent.discount_for_elapsed(10, 5) == pytest.approx(0.95**2)


def test_balanced_checkpoint_score_penalizes_excessive_switching() -> None:
    checkpoint_cfg = {
        "balanced_score": {
            "switch_count_target": 100,
            "weights": {
                "avg_delay": 1.0,
                "avg_total_queue": 0.2,
                "switch_count_ratio": 0.25,
                "throughput_deficit": 0.2,
            },
        }
    }
    calmer = {
        "avg_delay": 0.8,
        "avg_total_queue": 0.4,
        "switch_count": 100,
        "throughput_ratio": 0.9,
    }
    twitchy = {
        "avg_delay": 0.8,
        "avg_total_queue": 0.4,
        "switch_count": 200,
        "throughput_ratio": 0.9,
    }

    assert build_balanced_checkpoint_score(twitchy, checkpoint_cfg) > build_balanced_checkpoint_score(
        calmer,
        checkpoint_cfg,
    )


def test_panel_analysis_tables_derive_winners_improvements_and_fairness() -> None:
    records = [
        {
            "scenario": "scenario_1_random_arrivals",
            "policy": "fixed_time",
            "policy_label": "Fixed-time",
            "summary": {
                "avg_delay_seconds": 100.0,
                "throughput_vehicles": 1000,
                "approach_avg_delay_seconds": {"eb": 120.0, "wb": 80.0, "nb": 60.0, "sb": 40.0},
                "phase_green_seconds": {"0": 100, "1": 200},
                "switch_count": 10,
                "run_summaries": [
                    {"avg_delay_seconds": 90.0, "throughput_vehicles": 1000},
                    {"avg_delay_seconds": 110.0, "throughput_vehicles": 1020},
                ],
            },
        },
        {
            "scenario": "scenario_1_random_arrivals",
            "policy": "dqn",
            "policy_label": "DQN",
            "summary": {
                "avg_delay_seconds": 80.0,
                "throughput_vehicles": 1100,
                "approach_avg_delay_seconds": {"eb": 90.0, "wb": 70.0, "nb": 75.0, "sb": 65.0},
                "phase_green_seconds": {"0": 150, "1": 150},
                "switch_count": 12,
            },
        },
    ]

    winners = build_winners(records, "avg_delay_seconds")
    improvements = build_improvements(records, ["avg_delay_seconds", "throughput_vehicles"])
    fairness = build_fairness(records)
    signal_ops = build_signal_ops(records)
    stability = build_stability(records, ["avg_delay_seconds", "throughput_vehicles"])

    assert winners[0]["winner_policy"] == "dqn"
    delay_improvement = next(row for row in improvements if row["metric"] == "avg_delay_seconds")
    throughput_improvement = next(row for row in improvements if row["metric"] == "throughput_vehicles")
    assert delay_improvement["improvement_percent"] == pytest.approx(20.0)
    assert throughput_improvement["improvement_percent"] == pytest.approx(10.0)
    assert fairness[0]["approach_spread"] == pytest.approx(80.0)
    assert fairness[0]["axis_imbalance"] == pytest.approx(50.0)
    assert signal_ops[0]["phase_1_green_ratio"] == pytest.approx(2 / 3)
    assert stability[0]["stddev"] == pytest.approx(14.14213562)


def test_time_series_row_contains_directional_adaptation_fields() -> None:
    row = build_time_series_row(
        run_index=1,
        step_index=3,
        sim_time_sec=615,
        observation={
            "analysis_elapsed_sec": 15,
            "phase_id": 2,
            "total_queue_norm": 0.4,
            "avg_delay_norm": 0.6,
            "ew_queue_ratio": 0.2,
            "ns_queue_ratio": 0.5,
            "balance_shift_norm": 0.3,
            "queue_delta_norm": -0.1,
            "approach_queue_ratios": {
                "west": 0.1,
                "east": 0.2,
                "north": 0.5,
                "south": 0.4,
            },
        },
        action=1,
        reward=-0.7,
        elapsed_seconds=10,
    )

    assert row["ns_queue_ratio"] == 0.5
    assert row["east_queue_ratio"] == 0.2
    assert row["elapsed_seconds"] == 10


def test_panel_adaptability_uses_pre_post_swap_time_series() -> None:
    work_dir = Path("pytest-cache-files-panel-analysis")
    work_dir.mkdir(exist_ok=True)
    path = work_dir / "scenario_3_demand_swap_dqn_timeseries.csv"
    try:
        path.write_text(
            "\n".join(
                [
                    "analysis_time_sec,total_queue_norm,ns_queue_ratio",
                    "1200,0.20,0.25",
                    "1700,0.30,0.30",
                    "1800,0.60,0.55",
                    "2100,0.25,0.40",
                    "2300,0.20,0.35",
                ]
            ),
            encoding="utf-8",
        )
        scenarios = [
            {
                "name": "scenario_3_demand_swap",
                "pattern": "axis_swap",
                "swap_time_sec": 2400,
            }
        ]

        rows = build_adaptability(work_dir, scenarios, window_sec=600)

        assert rows[0]["policy"] == "dqn"
        assert rows[0]["pre_total_queue_norm"] == pytest.approx(0.25)
        assert rows[0]["post_total_queue_norm"] == pytest.approx(0.35)
        assert rows[0]["recovery_time_sec"] == pytest.approx(300)
    finally:
        if path.exists():
            path.unlink()


def test_continuous_state_encoder_includes_phase_and_approach_pressure() -> None:
    controller = SignalController(
        tls_id="junction_1",
        phases=[
            {
                "phase_id": 0,
                "name": "p0",
                "base_green": 15,
                "min_green": 10,
                "max_green": 20,
                "served_lanes": ["a"],
                "green_state": "Gr",
                "yellow_state": "yr",
            },
            {
                "phase_id": 1,
                "name": "p1",
                "base_green": 15,
                "min_green": 10,
                "max_green": 20,
                "served_lanes": ["b"],
                "green_state": "rG",
                "yellow_state": "ry",
            },
        ],
        decision_interval_sec=5,
    )
    env = SumoEnv(
        signal_controller=controller,
        state_encoder=StateEncoder([5], 0.3, 0.7, 0.1, 0.05),
        sumo_binary="sumo",
        sumocfg_path="dummy.sumocfg",
        reward_weights={},
    )
    env.get_runtime_metrics = lambda: {
        "approach_queue_ratios": {"west": 0.1, "east": 0.2, "north": 0.8, "south": 0.7}
    }
    encoder = ContinuousStateEncoder(phase_count=2)

    state = encoder.encode(
        env,
        {
            "phase_id": 0,
            "elapsed_sec": 10,
            "current_phase_load_ratio": 0.3,
            "next_phase_load_ratio": 0.4,
            "inactive_phase_load_ratio": 0.4,
            "max_phase_load_ratio": 0.4,
            "next_phase_pressure_gap": 0.1,
            "max_phase_pressure_gap": 0.1,
            "phase_load_ratios": {0: 0.3, 1: 0.4},
            "total_queue_norm": 0.5,
            "avg_delay_norm": 0.6,
            "ew_queue_ratio": 0.2,
            "ns_queue_ratio": 0.8,
            "queue_delta_norm": -0.1,
            "total_halt_norm": 0.7,
            "spillback_penalty": 0,
            "balance_shift_norm": 0.2,
            "approach_imbalance_norm": 0.7,
            "episode_progress_norm": 0.5,
        },
    )

    assert len(state) == encoder.state_size
    assert state[:2] == [1.0, 0.0]
    assert encoder.state_size == 28
    assert state[-6:] == [0.1, 0.2, 0.8, 0.7, 0.8, 0.1]


def test_dqn_greedy_action_respects_valid_action_mask() -> None:
    agent = DQNAgent(
        state_size=3,
        action_size=2,
        hidden_sizes=[4],
        gamma=0.95,
        learning_rate=0.001,
        epsilon_start=0.0,
        epsilon_end=0.0,
        epsilon_decay=1.0,
        buffer_size=10,
        batch_size=2,
        target_update_steps=10,
        train_every_steps=1,
        warmup_transitions=2,
        gradient_clip=1.0,
        seed=1,
    )
    for parameter in agent.policy_net.parameters():
        parameter.data.zero_()
    final_layer = agent.policy_net.model[-1]
    final_layer.bias.data[0] = 0.0
    final_layer.bias.data[1] = 10.0

    assert agent.greedy_action([0.0, 0.0, 0.0], [0]) == 0


def test_dqn_n_step_prioritized_replay_trains_one_batch() -> None:
    agent = DQNAgent(
        state_size=3,
        action_size=2,
        hidden_sizes=[8],
        gamma=0.9,
        learning_rate=0.001,
        epsilon_start=0.0,
        epsilon_end=0.0,
        epsilon_decay=1.0,
        buffer_size=20,
        batch_size=2,
        target_update_steps=10,
        train_every_steps=1,
        warmup_transitions=2,
        gradient_clip=1.0,
        prioritized_replay=True,
        n_step=3,
        seed=7,
    )

    for index in range(5):
        done = index == 4
        agent.remember(
            [float(index), 0.0, 0.0],
            index % 2,
            1.0,
            [float(index + 1), 0.0, 0.0],
            done,
            [] if done else [0, 1],
        )

    loss = agent.train_step()
    assert loss is not None
    assert len(agent.replay_buffer) >= 2
