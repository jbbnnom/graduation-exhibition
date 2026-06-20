"""DQN agent implementation for adaptive signal control."""

from __future__ import annotations

import random
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import numpy as np
import torch
from torch import nn


@dataclass(frozen=True)
class DQNTransition:
    """One replay-buffer transition."""

    state: np.ndarray
    action: int
    reward: float
    next_state: np.ndarray
    done: bool
    next_valid_actions: tuple[int, ...]
    discount: float


class ReplayBuffer:
    """Replay buffer with optional prioritized sampling."""

    def __init__(
        self,
        capacity: int,
        seed: int | None = None,
        prioritized: bool = False,
        priority_alpha: float = 0.6,
        priority_beta_start: float = 0.4,
        priority_beta_increment: float = 0.00002,
        priority_epsilon: float = 1e-5,
    ) -> None:
        self.capacity = int(capacity)
        self.buffer: list[DQNTransition] = []
        self.priorities: list[float] = []
        self.position = 0
        self.random = random.Random(seed)
        self.np_random = np.random.default_rng(seed)
        self.prioritized = bool(prioritized)
        self.priority_alpha = float(priority_alpha)
        self.priority_beta = float(priority_beta_start)
        self.priority_beta_increment = float(priority_beta_increment)
        self.priority_epsilon = float(priority_epsilon)

    def append(self, transition: DQNTransition, priority: float | None = None) -> None:
        max_priority = max(self.priorities, default=1.0)
        transition_priority = float(priority if priority is not None else max_priority)
        if len(self.buffer) < self.capacity:
            self.buffer.append(transition)
            self.priorities.append(transition_priority)
        else:
            self.buffer[self.position] = transition
            self.priorities[self.position] = transition_priority
            self.position = (self.position + 1) % self.capacity

    def sample(self, batch_size: int) -> tuple[list[int], list[DQNTransition], np.ndarray]:
        batch_size = int(batch_size)
        if not self.prioritized:
            indices = self.random.sample(range(len(self.buffer)), batch_size)
            weights = np.ones(batch_size, dtype=np.float32)
            return indices, [self.buffer[index] for index in indices], weights

        scaled_priorities = np.asarray(self.priorities, dtype=np.float64) ** self.priority_alpha
        probabilities = scaled_priorities / scaled_priorities.sum()
        indices_array = self.np_random.choice(
            len(self.buffer),
            size=batch_size,
            replace=False,
            p=probabilities,
        )
        sample_probabilities = probabilities[indices_array]
        weights = (len(self.buffer) * sample_probabilities) ** (-self.priority_beta)
        weights = weights / weights.max()
        self.priority_beta = min(1.0, self.priority_beta + self.priority_beta_increment)
        indices = [int(index) for index in indices_array.tolist()]
        return indices, [self.buffer[index] for index in indices], weights.astype(np.float32)

    def update_priorities(self, indices: list[int], td_errors: np.ndarray) -> None:
        if not self.prioritized:
            return
        for index, td_error in zip(indices, td_errors):
            self.priorities[index] = float(abs(float(td_error)) + self.priority_epsilon)

    def __len__(self) -> int:
        return len(self.buffer)


class DQNNetwork(nn.Module):
    """Small MLP used by the DQN agent."""

    def __init__(
        self,
        state_size: int,
        action_size: int,
        hidden_sizes: Iterable[int],
        dueling: bool = False,
    ) -> None:
        super().__init__()
        self.dueling = bool(dueling)
        layers: list[nn.Module] = []
        input_size = int(state_size)
        for hidden_size in hidden_sizes:
            layers.append(nn.Linear(input_size, int(hidden_size)))
            layers.append(nn.ReLU())
            input_size = int(hidden_size)

        if self.dueling:
            self.feature_model = nn.Sequential(*layers)
            self.value_head = nn.Linear(input_size, 1)
            self.advantage_head = nn.Linear(input_size, int(action_size))
            self.model = nn.Sequential(*layers, nn.Linear(input_size, int(action_size)))
        else:
            layers.append(nn.Linear(input_size, int(action_size)))
            self.model = nn.Sequential(*layers)

    def forward(self, states: torch.Tensor) -> torch.Tensor:
        if not self.dueling:
            return self.model(states)
        features = self.feature_model(states)
        value = self.value_head(features)
        advantage = self.advantage_head(features)
        return value + advantage - advantage.mean(dim=1, keepdim=True)


class DQNAgent:
    """Deep Q-Network agent with action masking for signal constraints."""

    def __init__(
        self,
        state_size: int,
        action_size: int,
        hidden_sizes: list[int],
        gamma: float,
        learning_rate: float,
        epsilon_start: float,
        epsilon_end: float,
        epsilon_decay: float,
        buffer_size: int,
        batch_size: int,
        target_update_steps: int,
        train_every_steps: int,
        warmup_transitions: int,
        gradient_clip: float,
        dueling: bool = False,
        prioritized_replay: bool = False,
        priority_alpha: float = 0.6,
        priority_beta_start: float = 0.4,
        priority_beta_increment: float = 0.00002,
        n_step: int = 1,
        seed: int | None = None,
        device: str = "cpu",
        state_schema_version: int | None = None,
    ) -> None:
        self.state_size = int(state_size)
        self.action_size = int(action_size)
        self.hidden_sizes = list(hidden_sizes)
        self.gamma = float(gamma)
        self.epsilon = float(epsilon_start)
        self.epsilon_start = float(epsilon_start)
        self.epsilon_end = float(epsilon_end)
        self.epsilon_decay = float(epsilon_decay)
        self.batch_size = int(batch_size)
        self.target_update_steps = int(target_update_steps)
        self.train_every_steps = int(train_every_steps)
        self.warmup_transitions = int(warmup_transitions)
        self.gradient_clip = float(gradient_clip)
        self.dueling = bool(dueling)
        self.prioritized_replay = bool(prioritized_replay)
        self.priority_alpha = float(priority_alpha)
        self.priority_beta_start = float(priority_beta_start)
        self.priority_beta_increment = float(priority_beta_increment)
        self.n_step = max(1, int(n_step))
        self.state_schema_version = state_schema_version
        self.random = random.Random(seed)
        self.device = torch.device(device)
        self.n_step_buffer: deque[DQNTransition] = deque()

        if seed is not None:
            np.random.seed(seed)
            torch.manual_seed(seed)

        self.policy_net = DQNNetwork(
            self.state_size,
            self.action_size,
            self.hidden_sizes,
            dueling=self.dueling,
        ).to(self.device)
        self.target_net = DQNNetwork(
            self.state_size,
            self.action_size,
            self.hidden_sizes,
            dueling=self.dueling,
        ).to(self.device)
        self.target_net.load_state_dict(self.policy_net.state_dict())
        self.target_net.eval()
        self.optimizer = torch.optim.Adam(self.policy_net.parameters(), lr=float(learning_rate))
        self.loss_fn = nn.SmoothL1Loss(reduction="none")
        self.replay_buffer = ReplayBuffer(
            buffer_size,
            seed=seed,
            prioritized=self.prioritized_replay,
            priority_alpha=self.priority_alpha,
            priority_beta_start=self.priority_beta_start,
            priority_beta_increment=self.priority_beta_increment,
        )
        self.training_steps = 0

    def select_action(self, state: list[float] | np.ndarray, valid_actions: list[int]) -> int:
        """Select an epsilon-greedy action among valid actions."""
        if not valid_actions:
            raise ValueError("valid_actions must not be empty")
        if self.random.random() < self.epsilon:
            return self.random.choice(valid_actions)
        return self.greedy_action(state, valid_actions)

    def greedy_action(self, state: list[float] | np.ndarray, valid_actions: list[int]) -> int:
        """Return the highest-value valid action."""
        q_values = self.predict_q_values(state)
        best_value = max(float(q_values[action]) for action in valid_actions)
        best_actions = [
            action for action in valid_actions if float(q_values[action]) == best_value
        ]
        return self.random.choice(best_actions)

    def predict_q_values(self, state: list[float] | np.ndarray) -> np.ndarray:
        """Predict Q-values for a single state."""
        state_tensor = torch.as_tensor(
            np.asarray(state, dtype=np.float32),
            dtype=torch.float32,
            device=self.device,
        ).unsqueeze(0)
        with torch.no_grad():
            return self.policy_net(state_tensor).squeeze(0).cpu().numpy()

    def remember(
        self,
        state: list[float] | np.ndarray,
        action: int,
        reward: float,
        next_state: list[float] | np.ndarray,
        done: bool,
        next_valid_actions: list[int],
        discount: float | None = None,
    ) -> None:
        """Store one transition, optionally folded into an n-step return."""
        transition = DQNTransition(
            state=np.asarray(state, dtype=np.float32),
            action=int(action),
            reward=float(reward),
            next_state=np.asarray(next_state, dtype=np.float32),
            done=bool(done),
            next_valid_actions=tuple(int(action) for action in next_valid_actions),
            discount=float(self.gamma if discount is None else discount),
        )
        if self.n_step == 1:
            self.replay_buffer.append(transition)
            return

        self.n_step_buffer.append(transition)
        if len(self.n_step_buffer) >= self.n_step:
            self.replay_buffer.append(self._build_n_step_transition())
            self.n_step_buffer.popleft()

        if done:
            while self.n_step_buffer:
                self.replay_buffer.append(self._build_n_step_transition())
                self.n_step_buffer.popleft()

    def _build_n_step_transition(self) -> DQNTransition:
        """Compress buffered one-step transitions into one n-step transition."""
        transitions = list(self.n_step_buffer)
        first = transitions[0]
        reward = 0.0
        discount = 1.0
        final = transitions[-1]
        for transition in transitions:
            reward += discount * transition.reward
            final = transition
            if transition.done:
                discount = 0.0
                break
            discount *= transition.discount

        return DQNTransition(
            state=first.state,
            action=first.action,
            reward=reward,
            next_state=final.next_state,
            done=final.done,
            next_valid_actions=final.next_valid_actions,
            discount=discount,
        )

    def discount_for_elapsed(
        self,
        elapsed_seconds: float,
        reference_seconds: float,
    ) -> float:
        """Return a time-aware discount for variable-duration actions."""
        if reference_seconds <= 0:
            return self.gamma
        return self.gamma ** (max(float(elapsed_seconds), 0.0) / float(reference_seconds))

    def train_step(self) -> float | None:
        """Apply one DQN gradient update when enough samples exist."""
        if len(self.replay_buffer) < max(self.batch_size, self.warmup_transitions):
            return None
        if self.training_steps % max(self.train_every_steps, 1) != 0:
            self.training_steps += 1
            return None

        indices, batch, sample_weights = self.replay_buffer.sample(self.batch_size)
        states = torch.as_tensor(
            np.stack([transition.state for transition in batch]),
            dtype=torch.float32,
            device=self.device,
        )
        actions = torch.as_tensor(
            [transition.action for transition in batch],
            dtype=torch.int64,
            device=self.device,
        ).unsqueeze(1)
        rewards = torch.as_tensor(
            [transition.reward for transition in batch],
            dtype=torch.float32,
            device=self.device,
        )
        discounts = torch.as_tensor(
            [transition.discount for transition in batch],
            dtype=torch.float32,
            device=self.device,
        )
        weights = torch.as_tensor(
            sample_weights,
            dtype=torch.float32,
            device=self.device,
        )
        next_states = torch.as_tensor(
            np.stack([transition.next_state for transition in batch]),
            dtype=torch.float32,
            device=self.device,
        )
        done_mask = torch.as_tensor(
            [transition.done for transition in batch],
            dtype=torch.bool,
            device=self.device,
        )

        current_q = self.policy_net(states).gather(1, actions).squeeze(1)
        with torch.no_grad():
            next_q_policy = self.policy_net(next_states)
            next_q_target = self.target_net(next_states)
            next_q_values = torch.zeros(len(batch), dtype=torch.float32, device=self.device)
            for index, transition in enumerate(batch):
                if transition.done or not transition.next_valid_actions:
                    continue
                valid_indices = torch.as_tensor(
                    transition.next_valid_actions,
                    dtype=torch.int64,
                    device=self.device,
                )
                best_valid_index = torch.argmax(next_q_policy[index, valid_indices])
                best_action = valid_indices[best_valid_index]
                next_q_values[index] = next_q_target[index, best_action]
            next_q_values = torch.where(done_mask, torch.zeros_like(next_q_values), next_q_values)
            target_q = rewards + discounts * next_q_values

        td_errors = target_q - current_q
        loss = (self.loss_fn(current_q, target_q) * weights).mean()
        self.optimizer.zero_grad()
        loss.backward()
        if self.gradient_clip > 0:
            nn.utils.clip_grad_norm_(self.policy_net.parameters(), self.gradient_clip)
        self.optimizer.step()
        self.replay_buffer.update_priorities(
            indices,
            td_errors.detach().cpu().numpy(),
        )

        self.training_steps += 1
        if self.training_steps % max(self.target_update_steps, 1) == 0:
            self.update_target()
        return float(loss.item())

    def update_target(self) -> None:
        """Synchronize target network weights."""
        self.target_net.load_state_dict(self.policy_net.state_dict())

    def decay_epsilon(self) -> None:
        """Decay exploration rate after each episode."""
        self.epsilon = max(self.epsilon_end, self.epsilon * self.epsilon_decay)

    def save(self, path: str | Path) -> None:
        """Persist model weights and DQN metadata."""
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        torch.save(
            {
                "model_format_version": 3,
                "state_size": self.state_size,
                "action_size": self.action_size,
                "hidden_sizes": self.hidden_sizes,
                "gamma": self.gamma,
                "epsilon": self.epsilon,
                "epsilon_start": self.epsilon_start,
                "epsilon_end": self.epsilon_end,
                "epsilon_decay": self.epsilon_decay,
                "batch_size": self.batch_size,
                "target_update_steps": self.target_update_steps,
                "train_every_steps": self.train_every_steps,
                "warmup_transitions": self.warmup_transitions,
                "gradient_clip": self.gradient_clip,
                "dueling": self.dueling,
                "prioritized_replay": self.prioritized_replay,
                "priority_alpha": self.priority_alpha,
                "priority_beta_start": self.priority_beta_start,
                "priority_beta_increment": self.priority_beta_increment,
                "n_step": self.n_step,
                "state_schema_version": self.state_schema_version,
                "policy_state_dict": self.policy_net.state_dict(),
                "target_state_dict": self.target_net.state_dict(),
            },
            target,
        )

    @classmethod
    def load(cls, path: str | Path, device: str = "cpu", seed: int | None = None) -> "DQNAgent":
        """Restore a DQN agent from disk."""
        payload = torch.load(Path(path), map_location=torch.device(device))
        agent = cls(
            state_size=int(payload["state_size"]),
            action_size=int(payload["action_size"]),
            hidden_sizes=list(payload["hidden_sizes"]),
            gamma=float(payload["gamma"]),
            learning_rate=1e-3,
            epsilon_start=float(payload.get("epsilon", 0.0)),
            epsilon_end=float(payload.get("epsilon", 0.0)),
            epsilon_decay=float(payload.get("epsilon_decay", 1.0)),
            buffer_size=1,
            batch_size=int(payload.get("batch_size", 64)),
            target_update_steps=int(payload.get("target_update_steps", 500)),
            train_every_steps=int(payload.get("train_every_steps", 4)),
            warmup_transitions=int(payload.get("warmup_transitions", 0)),
            gradient_clip=float(payload.get("gradient_clip", 5.0)),
            dueling=bool(payload.get("dueling", False)),
            prioritized_replay=bool(payload.get("prioritized_replay", False)),
            priority_alpha=float(payload.get("priority_alpha", 0.6)),
            priority_beta_start=float(payload.get("priority_beta_start", 0.4)),
            priority_beta_increment=float(payload.get("priority_beta_increment", 0.00002)),
            n_step=int(payload.get("n_step", 1)),
            seed=seed,
            device=device,
            state_schema_version=payload.get("state_schema_version"),
        )
        agent.policy_net.load_state_dict(payload["policy_state_dict"])
        agent.target_net.load_state_dict(payload.get("target_state_dict", payload["policy_state_dict"]))
        agent.policy_net.eval()
        agent.target_net.eval()
        agent.epsilon = 0.0
        return agent
