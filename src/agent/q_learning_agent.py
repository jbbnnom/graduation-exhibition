"""Tabular Q-learning agent implementation."""

from __future__ import annotations

import json
import random
from collections import defaultdict
from pathlib import Path


class QLearningAgent:
    """Tabular Q-learning agent for traffic signal control."""

    def __init__(
        self,
        alpha: float,
        gamma: float,
        epsilon_start: float,
        epsilon_end: float,
        epsilon_decay: float,
        action_size: int = 2,
        seed: int | None = None,
        state_schema_version: int | None = None,
        state_size: int | None = None,
    ) -> None:
        self.alpha = alpha
        self.gamma = gamma
        self.epsilon = epsilon_start
        self.epsilon_start = epsilon_start
        self.epsilon_end = epsilon_end
        self.epsilon_decay = epsilon_decay
        self.action_size = action_size
        self.state_schema_version = state_schema_version
        self.state_size = state_size
        self.random = random.Random(seed)
        self.q_table: defaultdict[tuple, list[float]] = defaultdict(
            lambda: [0.0 for _ in range(self.action_size)]
        )

    def select_action(self, state: tuple, valid_actions: list[int]) -> int:
        """Select an action using epsilon-greedy over valid actions only."""
        if not valid_actions:
            raise ValueError("valid_actions must not be empty")

        if self.random.random() < self.epsilon:
            return self.random.choice(valid_actions)
        return self.greedy_action(state, valid_actions)

    def greedy_action(self, state: tuple, valid_actions: list[int]) -> int:
        """Return the highest-value action among valid actions."""
        q_values = self.q_table[state]
        best_value = max(q_values[action] for action in valid_actions)
        best_actions = [
            action for action in valid_actions if q_values[action] == best_value
        ]
        return self.random.choice(best_actions)

    def update(
        self,
        state: tuple,
        action: int,
        reward: float,
        next_state: tuple,
        next_valid_actions: list[int],
    ) -> None:
        """Apply one Bellman update."""
        current_q = self.q_table[state][action]
        if next_valid_actions:
            next_max_q = max(self.q_table[next_state][a] for a in next_valid_actions)
        else:
            next_max_q = 0.0
        td_target = reward + self.gamma * next_max_q
        self.q_table[state][action] = current_q + self.alpha * (td_target - current_q)

    def decay_epsilon(self) -> None:
        """Decay epsilon after each episode."""
        self.epsilon = max(self.epsilon_end, self.epsilon * self.epsilon_decay)

    def reset_epsilon(self) -> None:
        """Reset exploration rate to its initial value."""
        self.epsilon = self.epsilon_start

    def save(self, path: str | Path) -> None:
        """Persist the Q-table as JSON."""
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "model_format_version": 2,
            "alpha": self.alpha,
            "gamma": self.gamma,
            "epsilon": self.epsilon,
            "action_size": self.action_size,
            "state_schema_version": self.state_schema_version,
            "state_size": self.state_size,
            "q_table": {"|".join(map(str, key)): values for key, values in self.q_table.items()},
        }
        target.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path, seed: int | None = None) -> "QLearningAgent":
        """Restore an agent from a JSON file."""
        source = Path(path)
        payload = json.loads(source.read_text(encoding="utf-8"))
        agent = cls(
            alpha=float(payload["alpha"]),
            gamma=float(payload["gamma"]),
            epsilon_start=float(payload.get("epsilon", 0.1)),
            epsilon_end=float(payload.get("epsilon", 0.1)),
            epsilon_decay=1.0,
            action_size=int(payload["action_size"]),
            seed=seed,
            state_schema_version=payload.get("state_schema_version"),
            state_size=payload.get("state_size"),
        )
        agent.epsilon = float(payload.get("epsilon", agent.epsilon))
        for key, values in payload.get("q_table", {}).items():
            state = tuple(int(part) for part in key.split("|"))
            agent.q_table[state] = list(values)
        return agent
