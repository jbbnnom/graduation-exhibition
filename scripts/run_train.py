"""Training entry point for the SUMO Q-learning project."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.agent.q_learning_agent import QLearningAgent
from src.controller.signal_controller import SignalController
from src.env.sumo_env import SumoEnv
from src.utils.config_loader import (
    load_config,
    resolve_signal_config,
    resolve_signal_profile_for_sumocfg,
)


def resolve_signal_profile_arg(args: argparse.Namespace) -> str | None:
    """Return an explicit or scenario-derived signal profile name."""
    if args.signal_profile:
        return args.signal_profile
    scenario_config_path = Path(getattr(args, "scenario_config", ROOT / "configs" / "scenario_definitions.json"))
    if not scenario_config_path.exists():
        return None
    return resolve_signal_profile_for_sumocfg(
        Path(args.sumocfg),
        load_config(scenario_config_path),
    )
from src.utils.state_encoder import StateEncoder


def build_env(
    training_config: dict,
    signal_config: dict,
    sumo_binary: str,
    sumocfg_path: Path,
    sumo_seed: int | None = None,
) -> SumoEnv:
    """Construct the training environment from config files."""
    controller = SignalController(
        tls_id=signal_config["tls_id"],
        phases=signal_config["phases"],
        yellow_time=signal_config.get("yellow_time", 3),
        all_red_time=signal_config.get("all_red_time", 2),
        decision_interval_sec=training_config["decision_interval_sec"],
        action_mode=training_config.get("action_mode", "next_phase"),
    )
    state_encoder = StateEncoder(
        elapsed_bins=training_config["state_bins"]["elapsed_sec"],
        low_queue_threshold=training_config["state_bins"]["queue_ratio"]["low"],
        high_queue_threshold=training_config["state_bins"]["queue_ratio"]["high"],
        balance_threshold=training_config["state_bins"]["balance_threshold"],
        shift_threshold=training_config["state_bins"]["shift_threshold"],
    )
    lane_storage_lengths = signal_config.get("lane_storage_lengths", {})
    return SumoEnv(
        signal_controller=controller,
        state_encoder=state_encoder,
        sumo_binary=sumo_binary,
        sumocfg_path=sumocfg_path,
        reward_weights=training_config["reward_weights"],
        decision_interval_sec=training_config["decision_interval_sec"],
        lane_storage_lengths=lane_storage_lengths,
        max_steps=training_config.get("max_steps", 3600),
        warmup_sec=training_config.get("warmup_sec", 0),
        trend_lookback_steps=training_config.get("trend_lookback_steps", 3),
        sumo_seed=sumo_seed,
        action_mask_config=training_config.get("action_mask", {}),
    )


def build_agent(training_config: dict, seed: int | None = None) -> QLearningAgent:
    """Construct the Q-learning agent from config."""
    q_cfg = training_config["q_learning"]
    return QLearningAgent(
        alpha=q_cfg["alpha"],
        gamma=q_cfg["gamma"],
        epsilon_start=q_cfg["epsilon_start"],
        epsilon_end=q_cfg["epsilon_end"],
        epsilon_decay=q_cfg["epsilon_decay"],
        seed=seed if seed is not None else q_cfg.get("seed"),
        state_schema_version=StateEncoder.STATE_SCHEMA_VERSION,
        state_size=StateEncoder.STATE_SIZE,
    )


def train(args: argparse.Namespace) -> None:
    """Run the episode loop and save the learned Q-table."""
    training_config = load_config(Path(args.training_config))
    signal_config = resolve_signal_config(
        load_config(Path(args.signal_config)),
        resolve_signal_profile_arg(args),
        control_mode="rl",
    )

    env = build_env(
        training_config=training_config,
        signal_config=signal_config,
        sumo_binary=args.sumo_binary,
        sumocfg_path=Path(args.sumocfg),
        sumo_seed=args.sumo_seed,
    )
    agent = build_agent(training_config, seed=args.seed)
    episodes = int(args.episodes or training_config["episodes"])

    try:
        for episode in range(episodes):
            state = env.reset()
            done = False
            episode_reward = 0.0

            while not done:
                valid_actions = env.get_valid_actions()
                action = agent.select_action(state, valid_actions)
                next_state, reward, done, _ = env.step(action)
                next_valid_actions = env.get_valid_actions() if not done else []
                agent.update(state, action, reward, next_state, next_valid_actions)
                state = next_state
                episode_reward += reward

            agent.decay_epsilon()
            print(
                f"episode={episode + 1}/{episodes} "
                f"reward={episode_reward:.3f} "
                f"epsilon={agent.epsilon:.4f}"
            )
    finally:
        env.close()

    agent.save(args.output_model)
    print(f"saved_model={args.output_model}")


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(description="Train a SUMO Q-learning agent.")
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
        "--output-model",
        default=str(ROOT / "outputs" / "models" / "q_table.json"),
    )
    parser.add_argument(
        "--episodes",
        type=int,
        default=None,
        help="Optional override for the number of training episodes.",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=None,
        help="Optional seed for the Q-learning agent's exploration policy.",
    )
    parser.add_argument(
        "--sumo-seed",
        type=int,
        default=None,
        help="Optional SUMO random seed. Use with care because each episode reuses it.",
    )
    return parser.parse_args()


def main() -> None:
    """CLI entry point."""
    train(parse_args())


if __name__ == "__main__":
    main()
