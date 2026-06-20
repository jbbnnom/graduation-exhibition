"""SUMO environment wrapper for Q-learning signal control."""

from __future__ import annotations

from collections import deque
from pathlib import Path
from typing import Any
from xml.etree.ElementTree import Element, ElementTree, SubElement

from src.controller.signal_controller import Action, SignalController
from src.utils.state_encoder import StateEncoder

try:
    import traci  # type: ignore
except ImportError:  # pragma: no cover - depends on local SUMO installation
    traci = None


class SumoEnv:
    """Environment wrapper for SUMO + TraCI interaction."""

    def __init__(
        self,
        signal_controller: SignalController,
        state_encoder: StateEncoder,
        sumo_binary: str,
        sumocfg_path: str | Path,
        reward_weights: dict[str, float],
        decision_interval_sec: int = 5,
        lane_storage_lengths: dict[str, float] | None = None,
        max_steps: int = 3600,
        warmup_sec: int = 0,
        tripinfo_output_path: str | Path | None = None,
        queue_output_path: str | Path | None = None,
        edge_data_output_path: str | Path | None = None,
        use_gui: bool = False,
        trend_lookback_steps: int = 3,
        sumo_seed: int | None = None,
        throughput_target_per_second: float | None = None,
        action_mask_config: dict[str, Any] | None = None,
    ) -> None:
        self.signal_controller = signal_controller
        self.state_encoder = state_encoder
        self.sumo_binary = sumo_binary
        self.sumocfg_path = str(sumocfg_path)
        self.reward_weights = reward_weights
        self.decision_interval_sec = decision_interval_sec
        self.lane_storage_lengths = lane_storage_lengths or {}
        self.max_steps = max_steps
        self.warmup_sec = warmup_sec
        self.tripinfo_output_path = str(tripinfo_output_path) if tripinfo_output_path else None
        self.queue_output_path = str(queue_output_path) if queue_output_path else None
        self.edge_data_output_path = str(edge_data_output_path) if edge_data_output_path else None
        self.use_gui = use_gui
        self.trend_lookback_steps = max(1, int(trend_lookback_steps))
        self.sumo_seed = sumo_seed
        self.action_mask_config = action_mask_config or {}
        self.throughput_target_per_second = (
            float(throughput_target_per_second)
            if throughput_target_per_second is not None
            else self._estimate_route_arrival_rate(
                Path(self.sumocfg_path),
                analysis_begin=float(self.warmup_sec),
                analysis_end=float(self.warmup_sec + self.max_steps),
            )
        )
        self.step_count = 0
        self.started = False
        self._last_step_stats = {"arrived_vehicles": 0, "departed_vehicles": 0}
        self._last_elapsed_seconds = self.decision_interval_sec
        self._last_action_context: dict[str, Any] = {}
        self._previous_observation: dict[str, Any] | None = None
        self._observation_history: deque[dict[str, Any]] = deque(
            maxlen=self.trend_lookback_steps
        )

    def reset(self) -> tuple[int, ...]:
        """Start a new SUMO episode and return the initial discrete state."""
        self._ensure_traci()
        if self.started:
            traci.close()

        traci.start(self._build_sumo_cmd())
        self.started = True
        self.step_count = 0
        self.signal_controller.reset()
        self._last_step_stats = {"arrived_vehicles": 0, "departed_vehicles": 0}
        self._last_elapsed_seconds = self.decision_interval_sec
        self._last_action_context = {}
        self._previous_observation = None
        self._observation_history.clear()
        traci.trafficlight.setRedYellowGreenState(
            self.signal_controller.tls_id,
            self.signal_controller.current_phase.green_state,
        )
        if self.warmup_sec > 0:
            self._run_warmup()
        observation = self.get_observation()
        self._previous_observation = observation
        self._observation_history.append(observation)
        return self.state_encoder.encode(observation)

    def step(
        self,
        action: int,
    ) -> tuple[tuple[int, ...], float, bool, dict[str, Any]]:
        """Apply one action, advance the simulation, and return transition data."""
        if not self.started:
            raise RuntimeError("Environment is not started. Call reset() first.")

        previous_phase = self.signal_controller.current_phase
        previous_elapsed_green = self.signal_controller.elapsed_green
        control_info = self.signal_controller.apply_action(action)
        self._last_action_context = {
            "previous_phase_id": previous_phase.phase_id,
            "previous_phase_base_green": previous_phase.base_green,
            "previous_elapsed_green": previous_elapsed_green,
            "phase_changed": bool(control_info.get("phase_changed", False)),
        }
        elapsed_seconds = self._advance_simulation(control_info)
        self.step_count += elapsed_seconds

        observation = self.get_observation()
        next_state = self.state_encoder.encode(observation)
        reward = self.compute_reward(observation, action)
        self._previous_observation = observation
        self._observation_history.append(observation)
        done = self.is_done()
        info = {
            "observation": observation,
            "control_info": control_info,
            "elapsed_seconds": elapsed_seconds,
        }
        return next_state, reward, done, info

    def close(self) -> None:
        """Close the active SUMO session if it exists."""
        if self.started and traci is not None:
            traci.close()
        self.started = False

    def get_valid_actions(self) -> list[int]:
        """Expose valid actions from the signal controller."""
        valid_actions = self.signal_controller.get_valid_actions()
        if not self._uses_phase_select_mask():
            return valid_actions
        valid_actions = self._apply_switch_cooldown(valid_actions)
        if not self._uses_pressure_action_mask(valid_actions):
            return valid_actions
        return self._filter_phase_select_actions(valid_actions)

    def get_observation(self) -> dict[str, Any]:
        """Collect current observation from SUMO."""
        all_lanes = list(self.lane_storage_lengths)
        current_phase_lanes = self.signal_controller.get_served_lanes()
        next_phase_lanes = self.signal_controller.get_next_phase().served_lanes
        approach_lanes = self._build_approach_lanes()
        approach_queue_ratios = {
            approach: self._aggregate_queue_ratio(lane_ids)
            for approach, lane_ids in approach_lanes.items()
        }
        approach_values = list(approach_queue_ratios.values())
        approach_imbalance_norm = (
            max(approach_values) - min(approach_values)
            if approach_values
            else 0.0
        )
        phase_load_ratios = {
            phase.phase_id: self._aggregate_queue_ratio(phase.served_lanes)
            for phase in self.signal_controller.phases
        }
        current_phase_load_ratio = phase_load_ratios.get(
            self.signal_controller.current_phase_id,
            0.0,
        )
        next_phase_load_ratio = phase_load_ratios.get(
            self.signal_controller.get_next_phase().phase_id,
            0.0,
        )
        inactive_phase_load_ratio = max(
            (
                ratio
                for phase_id, ratio in phase_load_ratios.items()
                if phase_id != self.signal_controller.current_phase_id
            ),
            default=0.0,
        )
        max_phase_load_ratio = max(phase_load_ratios.values(), default=0.0)
        next_phase_pressure_gap = next_phase_load_ratio - current_phase_load_ratio
        max_phase_pressure_gap = max_phase_load_ratio - current_phase_load_ratio
        total_queue_norm = self._aggregate_queue_ratio(all_lanes)
        avg_delay_norm = self._estimate_delay_norm(all_lanes)
        ew_queue_ratio = self._aggregate_queue_ratio(
            [lane_id for lane_id in all_lanes if lane_id.startswith(("east_in_", "west_in_"))]
        )
        ns_queue_ratio = self._aggregate_queue_ratio(
            [lane_id for lane_id in all_lanes if lane_id.startswith(("north_in_", "south_in_"))]
        )
        total_halt_norm = self._estimate_halt_norm(all_lanes)
        spillback_penalty = 1.0 if max(current_phase_load_ratio, next_phase_load_ratio) >= 0.9 else 0.0
        previous_balance = 0.0
        previous_total_queue = total_queue_norm
        trend_reference = self._observation_history[0] if self._observation_history else self._previous_observation
        if trend_reference is not None:
            previous_balance = float(trend_reference.get("ns_queue_ratio", 0.0)) - float(
                trend_reference.get("ew_queue_ratio", 0.0)
            )
            previous_total_queue = float(trend_reference.get("total_queue_norm", total_queue_norm))
        current_balance = ns_queue_ratio - ew_queue_ratio
        balance_shift_norm = min(1.0, abs(current_balance - previous_balance))
        queue_delta_norm = total_queue_norm - previous_total_queue

        return {
            "phase_id": self.signal_controller.current_phase_id,
            "elapsed_sec": self.signal_controller.elapsed_green,
            "analysis_elapsed_sec": self.step_count,
            "episode_progress_norm": min(1.0, self.step_count / max(float(self.max_steps), 1.0)),
            "current_phase_load_ratio": current_phase_load_ratio,
            "next_phase_load_ratio": next_phase_load_ratio,
            "inactive_phase_load_ratio": inactive_phase_load_ratio,
            "max_phase_load_ratio": max_phase_load_ratio,
            "next_phase_pressure_gap": next_phase_pressure_gap,
            "max_phase_pressure_gap": max_phase_pressure_gap,
            "phase_load_ratios": phase_load_ratios,
            "approach_queue_ratios": approach_queue_ratios,
            "approach_imbalance_norm": approach_imbalance_norm,
            "total_queue_norm": total_queue_norm,
            "avg_delay_norm": avg_delay_norm,
            "ew_queue_ratio": ew_queue_ratio,
            "ns_queue_ratio": ns_queue_ratio,
            "balance_shift_norm": balance_shift_norm,
            "queue_delta_norm": queue_delta_norm,
            "total_halt_norm": total_halt_norm,
            "spillback_penalty": spillback_penalty,
        }

    def get_runtime_metrics(self) -> dict[str, Any]:
        """Return extra runtime metrics useful for evaluation summaries."""
        approach_lanes = self._build_approach_lanes()
        approach_queue_ratios = {
            approach: self._aggregate_queue_ratio(lane_ids)
            for approach, lane_ids in approach_lanes.items()
        }

        return {
            "approach_queue_ratios": approach_queue_ratios,
            "arrived_vehicles": int(self._last_step_stats["arrived_vehicles"]),
            "discharged_vehicles": int(self._last_step_stats["arrived_vehicles"]),
            "departed_vehicles": int(self._last_step_stats["departed_vehicles"]),
        }

    def compute_reward(self, observation: dict[str, Any], action: int) -> float:
        """Compute weighted reward from the current observation."""
        is_switch = action == int(Action.SWITCH)
        if self.signal_controller.action_mode == "phase_select":
            is_switch = action != int(Action.EXTEND_5S)
        switch_penalty = 1.0 if is_switch else 0.0
        total_queue_weight = self.reward_weights.get("total_queue", 1.0)
        delay_weight = self.reward_weights.get("avg_delay", 0.0)
        halt_weight = self.reward_weights.get("total_halt", 0.0)
        queue_growth_weight = self.reward_weights.get("queue_growth", 0.0)
        switch_weight = self.reward_weights.get("switch_penalty", 0.0)
        spillback_weight = self.reward_weights.get("spillback_penalty", 0.0)
        throughput_bonus = self.reward_weights.get("throughput_bonus", 0.0)
        queue_recovery_bonus = self.reward_weights.get("queue_recovery_bonus", 0.0)
        max_phase_queue_weight = self.reward_weights.get("max_phase_queue", 0.0)
        phase_pressure_weight = self.reward_weights.get("phase_pressure_gap", 0.0)
        approach_fairness_weight = self.reward_weights.get("approach_fairness", 0.0)
        bad_hold_weight = self.reward_weights.get("bad_hold_penalty", 0.0)
        throughput_deficit_weight = self.reward_weights.get("throughput_deficit", 0.0)
        bad_switch_weight = self.reward_weights.get("bad_switch_penalty", 0.0)
        bad_switch_pressure_gap = self.reward_weights.get("bad_switch_pressure_gap", 0.0)
        target_pressure_bonus_weight = self.reward_weights.get("target_pressure_bonus", 0.0)
        target_pressure_miss_weight = self.reward_weights.get("target_pressure_miss_penalty", 0.0)
        hold_serving_bonus_weight = self.reward_weights.get("hold_serving_bonus", 0.0)
        hold_serving_min_load = self.reward_weights.get("hold_serving_min_load", 0.0)
        lost_time_weight = self.reward_weights.get("lost_time_penalty", 0.0)
        short_green_weight = self.reward_weights.get("short_green_switch_penalty", 0.0)
        short_green_ratio = self.reward_weights.get("short_green_ratio", 0.8)

        queue_delta = float(observation.get("queue_delta_norm", 0.0))
        queue_growth_cost = max(0.0, queue_delta)
        queue_recovery = max(0.0, -queue_delta)
        current_phase_load = float(observation.get("current_phase_load_ratio", 0.0))
        inactive_phase_load = float(observation.get("inactive_phase_load_ratio", 0.0))
        target_phase_load = self._target_phase_load_ratio(observation, action)
        target_pressure_gain = target_phase_load - current_phase_load
        bad_switch_cost = (
            1.0
            if is_switch and target_pressure_gain < float(bad_switch_pressure_gap)
            else 0.0
        )
        target_pressure_bonus = max(0.0, target_pressure_gain) if is_switch else 0.0
        target_pressure_miss_cost = max(0.0, -target_pressure_gain) if is_switch else 0.0
        hold_serving_bonus = (
            current_phase_load
            if not is_switch and current_phase_load >= float(hold_serving_min_load)
            else 0.0
        )
        bad_hold_cost = (
            max(0.0, inactive_phase_load - current_phase_load)
            if not is_switch
            else 0.0
        )
        lost_time_cost = (
            (self.signal_controller.yellow_time + self.signal_controller.all_red_time)
            / max(float(self.decision_interval_sec), 1.0)
            if is_switch
            else 0.0
        )
        previous_base_green = float(
            self._last_action_context.get("previous_phase_base_green", 0.0)
        )
        previous_elapsed_green = float(
            self._last_action_context.get("previous_elapsed_green", 0.0)
        )
        short_green_threshold = previous_base_green * float(short_green_ratio)
        short_green_cost = (
            max(0.0, short_green_threshold - previous_elapsed_green)
            / max(short_green_threshold, 1.0)
            if is_switch
            else 0.0
        )
        elapsed_seconds = max(float(self._last_elapsed_seconds), 1.0)
        expected_arrivals = self.throughput_target_per_second * elapsed_seconds
        if expected_arrivals <= 0:
            expected_arrivals = 10.0
        arrived_ratio = min(
            1.0,
            float(self._last_step_stats["arrived_vehicles"]) / max(expected_arrivals, 1.0),
        )

        cost = (
            total_queue_weight * float(observation.get("total_queue_norm", 0.0))
            + delay_weight * float(observation.get("avg_delay_norm", 0.0))
            + halt_weight * float(observation.get("total_halt_norm", 0.0))
            + queue_growth_weight * queue_growth_cost
            + switch_weight * switch_penalty
            + spillback_weight * float(observation.get("spillback_penalty", 0.0))
            + max_phase_queue_weight * float(observation.get("max_phase_load_ratio", 0.0))
            + phase_pressure_weight * max(0.0, float(observation.get("max_phase_pressure_gap", 0.0)))
            + approach_fairness_weight * float(observation.get("approach_imbalance_norm", 0.0))
            + bad_hold_weight * bad_hold_cost
            + throughput_deficit_weight * max(0.0, 1.0 - arrived_ratio)
            + bad_switch_weight * bad_switch_cost
            + target_pressure_miss_weight * target_pressure_miss_cost
            + lost_time_weight * lost_time_cost
            + short_green_weight * short_green_cost
        )
        bonus = (
            throughput_bonus * arrived_ratio
            + queue_recovery_bonus * queue_recovery
            + target_pressure_bonus_weight * target_pressure_bonus
            + hold_serving_bonus_weight * hold_serving_bonus
        )
        return bonus - cost

    def is_done(self) -> bool:
        """Stop when the configured maximum step count is reached."""
        return self.step_count >= self.max_steps

    def _advance_simulation(self, control_info: dict[str, Any]) -> int:
        arrived_total = 0
        departed_total = 0
        elapsed_seconds = 0
        if control_info.get("phase_changed", False):
            yellow_state = control_info.get("previous_yellow_state")
            if yellow_state:
                traci.trafficlight.setRedYellowGreenState(
                    self.signal_controller.tls_id,
                    yellow_state,
                )
                for _ in range(int(control_info.get("yellow_seconds", 0))):
                    traci.simulationStep()
                    arrived_total += traci.simulation.getArrivedNumber()
                    departed_total += traci.simulation.getDepartedNumber()
                    elapsed_seconds += 1

            all_red_state = control_info.get("all_red_state")
            if all_red_state:
                traci.trafficlight.setRedYellowGreenState(
                    self.signal_controller.tls_id,
                    all_red_state,
                )
                for _ in range(int(control_info.get("all_red_seconds", 0))):
                    traci.simulationStep()
                    arrived_total += traci.simulation.getArrivedNumber()
                    departed_total += traci.simulation.getDepartedNumber()
                    elapsed_seconds += 1

            traci.trafficlight.setRedYellowGreenState(
                self.signal_controller.tls_id,
                control_info["green_state"],
            )
            for _ in range(int(control_info.get("green_seconds", self.decision_interval_sec))):
                traci.simulationStep()
                arrived_total += traci.simulation.getArrivedNumber()
                departed_total += traci.simulation.getDepartedNumber()
                elapsed_seconds += 1
            self.signal_controller.advance_elapsed(
                int(control_info.get("green_seconds", self.decision_interval_sec))
            )
            self._last_step_stats = {
                "arrived_vehicles": arrived_total,
                "departed_vehicles": departed_total,
            }
            self._last_elapsed_seconds = max(elapsed_seconds, 1)
            return elapsed_seconds

        traci.trafficlight.setRedYellowGreenState(
            self.signal_controller.tls_id,
            control_info["green_state"],
        )
        for _ in range(int(control_info.get("green_seconds", self.decision_interval_sec))):
            traci.simulationStep()
            arrived_total += traci.simulation.getArrivedNumber()
            departed_total += traci.simulation.getDepartedNumber()
            elapsed_seconds += 1
        self._last_step_stats = {
            "arrived_vehicles": arrived_total,
            "departed_vehicles": departed_total,
        }
        self._last_elapsed_seconds = max(elapsed_seconds, 1)
        return elapsed_seconds

    def _aggregate_queue_ratio(self, lane_ids: list[str]) -> float:
        if not lane_ids:
            return 0.0

        ratios: list[float] = []
        for lane_id in lane_ids:
            if lane_id not in self.lane_storage_lengths:
                continue
            halting_number = traci.lane.getLastStepHaltingNumber(lane_id)
            storage_length = self.lane_storage_lengths[lane_id]
            if storage_length <= 0:
                continue
            queue_length_m = float(halting_number) * 7.5
            ratios.append(min(1.0, queue_length_m / storage_length))

        if not ratios:
            return 0.0
        return sum(ratios) / len(ratios)

    def _uses_phase_select_mask(self) -> bool:
        return (
            self.signal_controller.action_mode == "phase_select"
            and bool(self.action_mask_config.get("pressure_aware", False))
        )

    def _uses_pressure_action_mask(self, valid_actions: list[int]) -> bool:
        return (
            self._uses_phase_select_mask()
            and any(action != int(Action.EXTEND_5S) for action in valid_actions)
        )

    def _apply_switch_cooldown(self, valid_actions: list[int]) -> list[int]:
        cooldown_sec = float(self.action_mask_config.get("switch_cooldown_sec", 0.0))
        if cooldown_sec <= 0:
            return valid_actions
        has_extend = int(Action.EXTEND_5S) in valid_actions
        has_switch = any(action != int(Action.EXTEND_5S) for action in valid_actions)
        if (
            has_extend
            and has_switch
            and float(self.signal_controller.elapsed_green) < cooldown_sec
        ):
            return [int(Action.EXTEND_5S)]
        return valid_actions

    def _filter_phase_select_actions(self, valid_actions: list[int]) -> list[int]:
        phase_loads = self._phase_load_ratios()
        current_load = phase_loads.get(self.signal_controller.current_phase_id, 0.0)
        switch_actions = [
            action for action in valid_actions if action != int(Action.EXTEND_5S)
        ]
        if not switch_actions:
            return valid_actions

        min_gap = float(self.action_mask_config.get("min_pressure_gap", 0.05))
        min_target_load = float(self.action_mask_config.get("min_target_load", 0.0))
        selection_policy = str(
            self.action_mask_config.get("selection_policy", "pressure_qualified")
        )
        allow_next = bool(self.action_mask_config.get("always_allow_next_phase", True))
        allow_max = bool(self.action_mask_config.get("always_allow_max_pressure", True))
        max_requires_gap = bool(
            self.action_mask_config.get("max_pressure_requires_gap", False)
        )
        max_pressure_min_gap = float(
            self.action_mask_config.get("max_pressure_min_gap", min_gap)
        )
        next_phase_index = (self.signal_controller.current_phase_index + 1) % len(
            self.signal_controller.phases
        )
        max_pressure_action = self._max_pressure_switch_action(
            switch_actions,
            phase_loads,
        )
        max_switch_load = max(
            (
                phase_loads.get(self.signal_controller.phases[action - 1].phase_id, 0.0)
                for action in switch_actions
            ),
            default=0.0,
        )

        candidates: list[int] = []
        for action in switch_actions:
            target_index = action - 1
            target_phase = self.signal_controller.phases[target_index]
            target_load = phase_loads.get(target_phase.phase_id, 0.0)
            pressure_qualified = (
                target_load >= current_load + min_gap
                and target_load >= min_target_load
            )
            max_qualified = (
                allow_max
                and action == max_pressure_action
                and target_load == max_switch_load
                and target_load >= min_target_load
                and (
                    not max_requires_gap
                    or target_load >= current_load + max_pressure_min_gap
                )
            )
            next_qualified = (
                allow_next
                and target_index == next_phase_index
                and target_load >= min_target_load
            )
            if selection_policy == "next_or_max_pressure":
                qualified = max_qualified or next_qualified
            else:
                qualified = pressure_qualified or max_qualified or next_qualified
            if qualified:
                candidates.append(action)

        if int(Action.EXTEND_5S) in valid_actions:
            return [int(Action.EXTEND_5S), *candidates]
        if candidates:
            return candidates
        return [self._max_pressure_switch_action(switch_actions, phase_loads)]

    def _phase_load_ratios(self) -> dict[int, float]:
        return {
            phase.phase_id: self._aggregate_queue_ratio(phase.served_lanes)
            for phase in self.signal_controller.phases
        }

    def _max_pressure_switch_action(
        self,
        switch_actions: list[int],
        phase_loads: dict[int, float],
    ) -> int:
        return max(
            switch_actions,
            key=lambda action: phase_loads.get(
                self.signal_controller.phases[action - 1].phase_id,
                0.0,
            ),
        )

    def _target_phase_load_ratio(
        self,
        observation: dict[str, Any],
        action: int,
    ) -> float:
        if self.signal_controller.action_mode == "phase_select":
            if action == int(Action.EXTEND_5S):
                return float(observation.get("current_phase_load_ratio", 0.0))
            target_index = action - 1
            if target_index < 0 or target_index >= len(self.signal_controller.phases):
                return 0.0
            target_phase_id = self.signal_controller.phases[target_index].phase_id
            phase_loads = observation.get("phase_load_ratios", {})
            return float(
                phase_loads.get(
                    target_phase_id,
                    phase_loads.get(str(target_phase_id), 0.0),
                )
            )
        if action == int(Action.SWITCH):
            return float(observation.get("next_phase_load_ratio", 0.0))
        return float(observation.get("current_phase_load_ratio", 0.0))

    def _build_approach_lanes(self) -> dict[str, list[str]]:
        approach_lanes: dict[str, list[str]] = {
            "west": [],
            "east": [],
            "north": [],
            "south": [],
        }
        for lane_id in self.lane_storage_lengths:
            for approach in approach_lanes:
                if lane_id.startswith(f"{approach}_in_"):
                    approach_lanes[approach].append(lane_id)
                    break
        return approach_lanes

    @staticmethod
    def _estimate_delay_norm(lane_ids: list[str]) -> float:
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

    @staticmethod
    def _estimate_halt_norm(lane_ids: list[str]) -> float:
        if not lane_ids:
            return 0.0

        halting_total = sum(float(traci.lane.getLastStepHaltingNumber(lane_id)) for lane_id in lane_ids)
        return max(0.0, min(1.0, halting_total / max(len(lane_ids) * 4.0, 1.0)))

    def _build_sumo_cmd(self) -> list[str]:
        cmd = [self.sumo_binary, "-c", self.sumocfg_path]
        if self.sumo_seed is not None:
            cmd.extend(["--seed", str(int(self.sumo_seed))])
        if self.tripinfo_output_path:
            cmd.extend(
                [
                    "--tripinfo-output",
                    self.tripinfo_output_path,
                    "--tripinfo-output.write-unfinished",
                    "true",
                    "--device.emissions.probability",
                    "1",
                ]
            )
        if self.queue_output_path:
            cmd.extend(
                [
                    "--queue-output",
                    self.queue_output_path,
                    "--queue-output.period",
                    "1",
                ]
            )
        if self.edge_data_output_path:
            additional_path = self._write_edge_data_additional_file(
                Path(self.edge_data_output_path)
            )
            cmd.extend(
                [
                    "--additional-files",
                    str(additional_path),
                ]
            )
        binary_name = Path(self.sumo_binary).name.lower()
        if "sumo-gui" in binary_name:
            cmd.extend(["--start", "--quit-on-end"])
        return cmd

    @staticmethod
    def _write_edge_data_additional_file(edge_data_output: Path) -> Path:
        edge_data_output.parent.mkdir(parents=True, exist_ok=True)
        additional_path = edge_data_output.with_name(
            f"{edge_data_output.stem}_add.xml"
        )
        root = Element("additional")
        SubElement(
            root,
            "edgeData",
            id="eval_edges",
            file=str(edge_data_output),
            period="60",
            excludeEmpty="true",
        )
        ElementTree(root).write(additional_path, encoding="utf-8", xml_declaration=True)
        return additional_path

    @staticmethod
    def _estimate_route_arrival_rate(
        sumocfg_path: Path,
        analysis_begin: float,
        analysis_end: float,
    ) -> float:
        """Estimate expected route arrivals per second during the analysis window."""
        if analysis_end <= analysis_begin:
            return 0.0
        try:
            tree = ElementTree()
            tree.parse(sumocfg_path)
            root = tree.getroot()
            input_node = root.find("input")
            if input_node is None:
                return 0.0
            route_node = input_node.find("route-files")
            if route_node is None or "value" not in route_node.attrib:
                return 0.0
            route_paths = [
                (sumocfg_path.parent / route_name.strip()).resolve()
                for route_name in route_node.attrib["value"].split(",")
                if route_name.strip()
            ]
            expected = 0.0
            for route_path in route_paths:
                expected += SumoEnv._estimate_route_file_arrivals(
                    route_path,
                    analysis_begin,
                    analysis_end,
                )
            return expected / (analysis_end - analysis_begin)
        except (OSError, ValueError):
            return 0.0

    @staticmethod
    def _estimate_route_file_arrivals(
        route_path: Path,
        analysis_begin: float,
        analysis_end: float,
    ) -> float:
        """Estimate expected arrivals contributed by one route file."""
        tree = ElementTree()
        tree.parse(route_path)
        root = tree.getroot()
        expected = 0.0
        for flow in root.findall("flow"):
            begin = float(flow.attrib.get("begin", analysis_begin))
            end = float(flow.attrib.get("end", analysis_end))
            overlap = max(0.0, min(end, analysis_end) - max(begin, analysis_begin))
            if overlap <= 0:
                continue
            if "probability" in flow.attrib:
                expected += float(flow.attrib["probability"]) * overlap
            elif "vehsPerHour" in flow.attrib:
                expected += float(flow.attrib["vehsPerHour"]) * overlap / 3600.0
            elif "number" in flow.attrib:
                duration = max(end - begin, 1.0)
                expected += float(flow.attrib["number"]) * min(1.0, overlap / duration)

        for vehicle in root.findall("vehicle"):
            depart = float(vehicle.attrib.get("depart", -1.0))
            if analysis_begin <= depart < analysis_end:
                expected += 1.0
        return expected

    def _run_warmup(self) -> None:
        remaining = int(self.warmup_sec)
        while remaining > 0:
            phase = self.signal_controller.current_phase
            traci.trafficlight.setRedYellowGreenState(
                self.signal_controller.tls_id,
                phase.green_state,
            )
            green_seconds = min(remaining, phase.base_green)
            for _ in range(green_seconds):
                traci.simulationStep()
            self.signal_controller.advance_elapsed(green_seconds)
            remaining -= green_seconds
            if remaining <= 0:
                break

            if self.signal_controller.yellow_time > 0:
                traci.trafficlight.setRedYellowGreenState(
                    self.signal_controller.tls_id,
                    phase.yellow_state,
                )
                yellow_seconds = min(remaining, self.signal_controller.yellow_time)
                for _ in range(yellow_seconds):
                    traci.simulationStep()
                remaining -= yellow_seconds
                if yellow_seconds < self.signal_controller.yellow_time:
                    break

            if self.signal_controller.all_red_time > 0:
                traci.trafficlight.setRedYellowGreenState(
                    self.signal_controller.tls_id,
                    phase.all_red_state,
                )
                all_red_seconds = min(remaining, self.signal_controller.all_red_time)
                for _ in range(all_red_seconds):
                    traci.simulationStep()
                remaining -= all_red_seconds
                if all_red_seconds < self.signal_controller.all_red_time:
                    break

            self.signal_controller.move_to_next_phase()

    @staticmethod
    def _ensure_traci() -> None:
        if traci is None:
            raise ImportError(
                "traci is not installed or SUMO tools are not on PYTHONPATH. "
                "Install SUMO and ensure the TraCI Python module is available."
            )
