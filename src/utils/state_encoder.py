"""State encoding utilities for tabular Q-learning."""

from __future__ import annotations

from typing import Any


class StateEncoder:
    """Encodes raw SUMO observations into discrete Q-learning states."""

    STATE_SCHEMA_VERSION = 2
    STATE_SIZE = 8

    def __init__(
        self,
        elapsed_bins: list[int] | tuple[int, ...],
        low_queue_threshold: float,
        high_queue_threshold: float,
        balance_threshold: float,
        shift_threshold: float,
    ) -> None:
        if not elapsed_bins:
            raise ValueError("elapsed_bins must not be empty")
        if low_queue_threshold >= high_queue_threshold:
            raise ValueError("low_queue_threshold must be lower than high_queue_threshold")
        if balance_threshold <= 0:
            raise ValueError("balance_threshold must be positive")
        if shift_threshold <= 0:
            raise ValueError("shift_threshold must be positive")

        self.elapsed_bins = list(elapsed_bins)
        self.low_queue_threshold = low_queue_threshold
        self.high_queue_threshold = high_queue_threshold
        self.balance_threshold = balance_threshold
        self.shift_threshold = shift_threshold
        self.state_schema_version = self.STATE_SCHEMA_VERSION
        self.state_size = self.STATE_SIZE

    def encode(
        self,
        observation: dict[str, Any],
    ) -> tuple[int, int, int, int, int, int, int, int]:
        """Convert raw observation to a discrete state tuple."""
        phase_id = int(observation["phase_id"])
        elapsed_sec = float(observation["elapsed_sec"])
        current_phase_ratio = self._safe_ratio(
            observation.get("current_phase_load_ratio", 0.0)
        )
        next_phase_ratio = self._safe_ratio(observation.get("next_phase_load_ratio", 0.0))
        total_queue_ratio = self._safe_ratio(observation.get("total_queue_norm", 0.0))
        ew_ratio = self._safe_ratio(observation.get("ew_queue_ratio", 0.0))
        ns_ratio = self._safe_ratio(observation.get("ns_queue_ratio", 0.0))
        spillback = 1 if self._safe_ratio(observation.get("spillback_penalty", 0.0)) > 0 else 0
        balance_shift = self._safe_ratio(observation.get("balance_shift_norm", 0.0))

        return (
            phase_id,
            self._encode_elapsed_bin(elapsed_sec),
            self._encode_queue_level(current_phase_ratio),
            self._encode_queue_level(next_phase_ratio),
            self._encode_queue_level(total_queue_ratio),
            self._encode_balance_level(ns_ratio - ew_ratio),
            self._encode_shift_level(balance_shift),
            spillback,
        )

    def _encode_elapsed_bin(self, elapsed_sec: float) -> int:
        for index, upper_bound in enumerate(self.elapsed_bins):
            if elapsed_sec < upper_bound:
                return index
        return len(self.elapsed_bins)

    def _encode_queue_level(self, queue_ratio: float) -> int:
        if queue_ratio < self.low_queue_threshold:
            return 0
        if queue_ratio < self.high_queue_threshold:
            return 1
        return 2

    def _encode_balance_level(self, ratio_delta: float) -> int:
        if ratio_delta <= -self.balance_threshold:
            return 0
        if ratio_delta >= self.balance_threshold:
            return 2
        return 1

    def _encode_shift_level(self, shift_value: float) -> int:
        if shift_value < self.shift_threshold:
            return 0
        if shift_value < min(1.0, self.shift_threshold * 2.0):
            return 1
        return 2

    @staticmethod
    def _safe_ratio(value: Any) -> float:
        try:
            numeric = float(value)
        except (TypeError, ValueError):
            numeric = 0.0
        return max(0.0, min(1.0, numeric))
