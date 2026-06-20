"""Continuous state encoding for DQN-based signal control."""

from __future__ import annotations

from typing import Any


class ContinuousStateEncoder:
    """Encodes SUMO observations into normalized DQN feature vectors."""

    STATE_SCHEMA_VERSION = 3

    def __init__(self, phase_count: int) -> None:
        if phase_count <= 0:
            raise ValueError("phase_count must be positive")
        self.phase_count = phase_count
        self.state_schema_version = self.STATE_SCHEMA_VERSION
        self.state_size = (phase_count * 2) + 24

    def encode(self, env: Any, observation: dict[str, Any]) -> list[float]:
        """Build a continuous state vector from the current environment state."""
        phase_id = int(observation.get("phase_id", 0))
        phase_one_hot = [0.0 for _ in range(self.phase_count)]
        if 0 <= phase_id < self.phase_count:
            phase_one_hot[phase_id] = 1.0

        current_phase = env.signal_controller.current_phase
        elapsed_norm = self._safe_ratio(
            float(observation.get("elapsed_sec", 0.0)) / max(float(current_phase.max_green), 1.0)
        )
        ew_queue_ratio = self._safe_ratio(observation.get("ew_queue_ratio", 0.0))
        ns_queue_ratio = self._safe_ratio(observation.get("ns_queue_ratio", 0.0))
        balance = max(-1.0, min(1.0, ns_queue_ratio - ew_queue_ratio))
        queue_delta = max(-1.0, min(1.0, float(observation.get("queue_delta_norm", 0.0))))
        approach_ratios = observation.get("approach_queue_ratios")
        if approach_ratios is None:
            runtime_metrics = env.get_runtime_metrics()
            approach_ratios = runtime_metrics.get("approach_queue_ratios", {})
        approach_values = [
            self._safe_ratio(approach_ratios.get("west", 0.0)),
            self._safe_ratio(approach_ratios.get("east", 0.0)),
            self._safe_ratio(approach_ratios.get("north", 0.0)),
            self._safe_ratio(approach_ratios.get("south", 0.0)),
        ]
        raw_phase_loads = observation.get("phase_load_ratios", {})
        phase_load_values = [
            self._safe_ratio(raw_phase_loads.get(phase_id, 0.0))
            for phase_id in range(self.phase_count)
        ]

        features = [
            elapsed_norm,
            self._safe_ratio(observation.get("current_phase_load_ratio", 0.0)),
            self._safe_ratio(observation.get("next_phase_load_ratio", 0.0)),
            self._safe_ratio(observation.get("total_queue_norm", 0.0)),
            self._safe_ratio(observation.get("avg_delay_norm", 0.0)),
            ew_queue_ratio,
            ns_queue_ratio,
            balance,
            queue_delta,
            self._safe_ratio(observation.get("total_halt_norm", 0.0)),
            self._safe_ratio(observation.get("spillback_penalty", 0.0)),
            self._safe_ratio(observation.get("balance_shift_norm", 0.0)),
            self._safe_ratio(observation.get("approach_imbalance_norm", 0.0)),
            self._safe_ratio(observation.get("episode_progress_norm", 0.0)),
            self._safe_ratio(observation.get("max_phase_load_ratio", 0.0)),
            self._safe_ratio(observation.get("inactive_phase_load_ratio", 0.0)),
            self._safe_signed(observation.get("next_phase_pressure_gap", 0.0)),
            self._safe_signed(observation.get("max_phase_pressure_gap", 0.0)),
            *phase_load_values,
            *approach_values,
            max(approach_values) if approach_values else 0.0,
            min(approach_values) if approach_values else 0.0,
        ]
        return phase_one_hot + features

    @staticmethod
    def _safe_ratio(value: Any) -> float:
        try:
            numeric = float(value)
        except (TypeError, ValueError):
            numeric = 0.0
        return max(0.0, min(1.0, numeric))

    @staticmethod
    def _safe_signed(value: Any) -> float:
        try:
            numeric = float(value)
        except (TypeError, ValueError):
            numeric = 0.0
        return max(-1.0, min(1.0, numeric))
