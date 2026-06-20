"""Signal control logic with timing constraints and action masking."""

from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum
from typing import Any, Iterable


class Action(IntEnum):
    """Discrete actions used by the Q-learning agent."""

    EXTEND_5S = 0
    SWITCH = 1


@dataclass(frozen=True)
class PhaseConfig:
    """Configuration for one green phase in the control sequence."""

    phase_id: int
    name: str
    base_green: int
    min_green: int
    max_green: int
    served_lanes: list[str]
    green_state: str
    yellow_state: str
    all_red_state: str


class SignalController:
    """Applies signal timing constraints and valid-action logic."""

    def __init__(
        self,
        tls_id: str,
        phases: Iterable[dict[str, Any]],
        yellow_time: int = 3,
        all_red_time: int = 2,
        decision_interval_sec: int = 5,
        action_mode: str = "next_phase",
    ) -> None:
        phase_list = [self._build_phase(phase) for phase in phases]
        if not phase_list:
            raise ValueError("At least one phase must be defined in signal_config.")
        if action_mode not in {"next_phase", "phase_select"}:
            raise ValueError("action_mode must be 'next_phase' or 'phase_select'.")

        self.tls_id = tls_id
        self.phases = phase_list
        self.phase_index_map = {
            phase.phase_id: index for index, phase in enumerate(self.phases)
        }
        self.yellow_time = yellow_time
        self.all_red_time = all_red_time
        self.decision_interval_sec = decision_interval_sec
        self.action_mode = action_mode
        self.current_phase_index = 0
        self.elapsed_green = 0

    @staticmethod
    def _build_phase(phase: dict[str, Any]) -> PhaseConfig:
        return PhaseConfig(
            phase_id=int(phase["phase_id"]),
            name=str(phase["name"]),
            base_green=int(phase.get("base_green", phase["min_green"])),
            min_green=int(phase["min_green"]),
            max_green=int(phase["max_green"]),
            served_lanes=list(phase.get("served_lanes", [])),
            green_state=str(phase["green_state"]),
            yellow_state=str(phase["yellow_state"]),
            all_red_state="r" * len(str(phase["green_state"])),
        )

    def reset(self, initial_phase_id: int | None = None) -> None:
        """Reset controller state at the beginning of an episode."""
        if initial_phase_id is None:
            self.current_phase_index = 0
        else:
            if initial_phase_id not in self.phase_index_map:
                raise ValueError(f"Unknown initial_phase_id: {initial_phase_id}")
            self.current_phase_index = self.phase_index_map[initial_phase_id]
        self.elapsed_green = 0

    @property
    def current_phase(self) -> PhaseConfig:
        """Return the currently active phase definition."""
        return self.phases[self.current_phase_index]

    @property
    def current_phase_id(self) -> int:
        """Return the current phase identifier."""
        return self.current_phase.phase_id

    def get_next_phase(self) -> PhaseConfig:
        """Return the next phase in sequence."""
        next_index = (self.current_phase_index + 1) % len(self.phases)
        return self.phases[next_index]

    def move_to_next_phase(self) -> PhaseConfig:
        """Advance to the next phase and reset elapsed time."""
        self.current_phase_index = (self.current_phase_index + 1) % len(self.phases)
        self.elapsed_green = 0
        return self.current_phase

    def move_to_phase_index(self, phase_index: int) -> PhaseConfig:
        """Move to a specific phase index and reset elapsed time."""
        if phase_index < 0 or phase_index >= len(self.phases):
            raise ValueError(f"Unknown phase_index: {phase_index}")
        self.current_phase_index = phase_index
        self.elapsed_green = 0
        return self.current_phase

    def get_valid_actions(self) -> list[int]:
        """Return the actions permitted under current timing constraints."""
        phase = self.current_phase
        if self.elapsed_green < phase.min_green:
            return [int(Action.EXTEND_5S)]
        if self.action_mode == "phase_select":
            switch_actions = [
                index + 1
                for index in range(len(self.phases))
                if index != self.current_phase_index
            ]
            if self.elapsed_green >= phase.max_green:
                return switch_actions
            return [int(Action.EXTEND_5S), *switch_actions]
        if self.elapsed_green >= phase.max_green:
            return [int(Action.SWITCH)]
        return [int(Action.EXTEND_5S), int(Action.SWITCH)]

    def apply_action(self, action: int) -> dict[str, Any]:
        """Update internal state after applying one discrete action."""
        valid_actions = self.get_valid_actions()
        if action not in valid_actions:
            raise ValueError(
                f"Invalid action {action} for phase {self.current_phase_id}. "
                f"Valid actions: {valid_actions}"
            )

        if action == int(Action.EXTEND_5S):
            self.elapsed_green += self.decision_interval_sec
            return {
                "action": int(Action.EXTEND_5S),
                "phase_changed": False,
                "current_phase_id": self.current_phase_id,
                "next_phase_id": self.current_phase_id,
                "green_state": self.current_phase.green_state,
                "green_seconds": self.decision_interval_sec,
                "yellow_seconds": 0,
                "all_red_seconds": 0,
            }

        previous_phase_id = self.current_phase_id
        if self.action_mode == "phase_select":
            self.move_to_phase_index(action - 1)
        else:
            self.move_to_next_phase()
        return {
            "action": int(action),
            "phase_changed": True,
            "previous_phase_id": previous_phase_id,
            "current_phase_id": self.current_phase_id,
            "next_phase_id": self.current_phase_id,
            "previous_yellow_state": self.phases[
                self.phase_index_map[previous_phase_id]
            ].yellow_state,
            "all_red_state": self.current_phase.all_red_state,
            "green_state": self.current_phase.green_state,
            "green_seconds": self.decision_interval_sec,
            "yellow_seconds": self.yellow_time,
            "all_red_seconds": self.all_red_time,
        }

    def advance_elapsed(self, seconds: int) -> None:
        """Advance elapsed green time manually when external timing is used."""
        if seconds < 0:
            raise ValueError("seconds must be non-negative")
        self.elapsed_green += seconds

    def get_served_lanes(self) -> list[str]:
        """Return the lane IDs served by the active phase."""
        return list(self.current_phase.served_lanes)

    def get_inactive_lanes(self) -> list[str]:
        """Return the lane IDs not served by the active phase."""
        served = set(self.get_served_lanes())
        inactive: list[str] = []
        for phase in self.phases:
            for lane_id in phase.served_lanes:
                if lane_id not in served and lane_id not in inactive:
                    inactive.append(lane_id)
        return inactive
