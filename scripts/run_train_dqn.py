"""Training entry point for the SUMO DQN signal-control agent."""

from __future__ import annotations

import argparse
from copy import deepcopy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.run_train import build_env, resolve_signal_profile_arg
from src.agent.dqn_agent import DQNAgent
from src.utils.config_loader import load_config, resolve_signal_config
from src.utils.continuous_state_encoder import ContinuousStateEncoder


def build_dqn_training_config(training_config: dict) -> dict:
    """Return a training config with DQN-only reward overrides applied."""
    dqn_training_config = deepcopy(training_config)
    dqn_cfg = dqn_training_config.get("dqn", {})
    reward_overrides = dqn_cfg.get("reward_weights", {})
    if reward_overrides:
        merged_rewards = {
            **dqn_training_config.get("reward_weights", {}),
            **reward_overrides,
        }
        dqn_training_config["reward_weights"] = merged_rewards
    dqn_training_config["action_mode"] = dqn_cfg.get("action_mode", "phase_select")
    if "action_mask" in dqn_cfg:
        dqn_training_config["action_mask"] = dqn_cfg["action_mask"]
    return dqn_training_config


def build_dqn_agent(
    training_config: dict,
    state_encoder: ContinuousStateEncoder,
    seed: int | None = None,
    device: str = "cpu",
) -> DQNAgent:
    """Construct a DQN agent from config."""
    dqn_cfg = training_config.get("dqn", {})
    q_cfg = training_config["q_learning"]
    action_mode = str(dqn_cfg.get("action_mode", training_config.get("action_mode", "phase_select")))
    action_size = state_encoder.phase_count + 1 if action_mode == "phase_select" else 2
    return DQNAgent(
        state_size=state_encoder.state_size,
        action_size=action_size,
        hidden_sizes=list(dqn_cfg.get("hidden_sizes", [128, 128])),
        gamma=float(dqn_cfg.get("gamma", q_cfg["gamma"])),
        learning_rate=float(dqn_cfg.get("learning_rate", 0.001)),
        epsilon_start=float(dqn_cfg.get("epsilon_start", q_cfg["epsilon_start"])),
        epsilon_end=float(dqn_cfg.get("epsilon_end", q_cfg["epsilon_end"])),
        epsilon_decay=float(dqn_cfg.get("epsilon_decay", q_cfg["epsilon_decay"])),
        buffer_size=int(dqn_cfg.get("buffer_size", 50000)),
        batch_size=int(dqn_cfg.get("batch_size", 64)),
        target_update_steps=int(dqn_cfg.get("target_update_steps", 500)),
        train_every_steps=int(dqn_cfg.get("train_every_steps", 4)),
        warmup_transitions=int(dqn_cfg.get("warmup_transitions", 1000)),
        gradient_clip=float(dqn_cfg.get("gradient_clip", 5.0)),
        dueling=bool(dqn_cfg.get("dueling", False)),
        prioritized_replay=bool(dqn_cfg.get("prioritized_replay", False)),
        priority_alpha=float(dqn_cfg.get("priority_alpha", 0.6)),
        priority_beta_start=float(dqn_cfg.get("priority_beta_start", 0.4)),
        priority_beta_increment=float(dqn_cfg.get("priority_beta_increment", 0.00002)),
        n_step=int(dqn_cfg.get("n_step", 1)),
        seed=seed if seed is not None else dqn_cfg.get("seed"),
        device=device,
        state_schema_version=state_encoder.state_schema_version,
    )


def checkpoint_mode_is_better(
    candidate: float,
    current_best: float,
    mode: str,
) -> bool:
    """Return whether a checkpoint score improves on the current best."""
    if mode == "min":
        return candidate < current_best
    if mode == "max":
        return candidate > current_best
    raise ValueError("checkpoint mode must be 'min' or 'max'")


def build_balanced_checkpoint_score(
    summary: dict[str, float],
    checkpoint_cfg: dict,
) -> float:
    """Return a lower-is-better validation score balancing delay and operations."""
    score_cfg = checkpoint_cfg.get("balanced_score", {})
    weights = score_cfg.get(
        "weights",
        {
            "avg_delay": 1.0,
            "avg_total_queue": 0.2,
            "switch_count_ratio": 0.25,
            "throughput_deficit": 0.2,
        },
    )
    switch_target = max(float(score_cfg.get("switch_count_target", 120.0)), 1.0)
    switch_count_ratio = float(summary.get("switch_count", 0.0)) / switch_target
    throughput_deficit = max(0.0, 1.0 - float(summary.get("throughput_ratio", 0.0)))
    return (
        float(weights.get("avg_delay", 0.0)) * float(summary.get("avg_delay", 0.0))
        + float(weights.get("avg_total_queue", 0.0))
        * float(summary.get("avg_total_queue", 0.0))
        + float(weights.get("switch_count_ratio", 0.0)) * switch_count_ratio
        + float(weights.get("throughput_deficit", 0.0)) * throughput_deficit
    )


def evaluate_checkpoint_agent(
    args: argparse.Namespace,
    training_config: dict,
    signal_config: dict,
    state_encoder: ContinuousStateEncoder,
    agent: DQNAgent,
) -> dict[str, float]:
    """Evaluate the current DQN greedily for checkpoint selection."""
    validation_runs = int(training_config.get("dqn", {}).get("checkpoint", {}).get("runs", 1))
    validation_runs = max(1, validation_runs)
    totals = {
        "total_reward": 0.0,
        "avg_reward": 0.0,
        "avg_total_queue": 0.0,
        "avg_delay": 0.0,
        "max_total_queue": 0.0,
        "switch_count": 0.0,
        "throughput_ratio": 0.0,
    }

    for run_index in range(validation_runs):
        run_seed = None
        if args.sumo_seed is not None:
            run_seed = int(args.sumo_seed) + 100000 + run_index
        env = build_env(
            training_config=training_config,
            signal_config=signal_config,
            sumo_binary=args.sumo_binary,
            sumocfg_path=Path(args.sumocfg),
            sumo_seed=run_seed,
        )
        try:
            env.reset()
            observation = env.get_observation()
            state = state_encoder.encode(env, observation)
            done = False
            step_count = 0
            total_reward = 0.0
            total_queue_sum = 0.0
            delay_sum = 0.0
            max_total_queue = 0.0
            switch_count = 0
            arrived_total = 0

            while not done:
                action = agent.greedy_action(state, env.get_valid_actions())
                _, reward, done, info = env.step(action)
                observation = info["observation"]
                state = state_encoder.encode(env, observation)
                total_reward += reward
                total_queue = float(observation["total_queue_norm"])
                delay = float(observation["avg_delay_norm"])
                total_queue_sum += total_queue
                delay_sum += delay
                max_total_queue = max(max_total_queue, total_queue)
                if action != 0:
                    switch_count += 1
                runtime_metrics = env.get_runtime_metrics()
                arrived_total += int(runtime_metrics.get("arrived_vehicles", 0))
                step_count += 1

            if step_count == 0:
                raise RuntimeError("No validation steps were executed.")
            totals["total_reward"] += total_reward
            totals["avg_reward"] += total_reward / step_count
            totals["avg_total_queue"] += total_queue_sum / step_count
            totals["avg_delay"] += delay_sum / step_count
            totals["max_total_queue"] += max_total_queue
            totals["switch_count"] += switch_count
            expected_arrivals = env.throughput_target_per_second * max(
                float(env.max_steps),
                1.0,
            )
            totals["throughput_ratio"] += min(
                1.0,
                arrived_total / max(expected_arrivals, 1.0),
            )
        finally:
            env.close()

    summary = {key: value / validation_runs for key, value in totals.items()}
    checkpoint_cfg = training_config.get("dqn", {}).get("checkpoint", {})
    summary["balanced_score"] = build_balanced_checkpoint_score(
        summary,
        checkpoint_cfg,
    )
    return summary


def train(args: argparse.Namespace) -> None:
    """Run DQN training and save a model checkpoint."""
    training_config = build_dqn_training_config(load_config(Path(args.training_config)))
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
    state_encoder = ContinuousStateEncoder(phase_count=len(signal_config["phases"]))
    agent = build_dqn_agent(
        training_config=training_config,
        state_encoder=state_encoder,
        seed=args.seed,
        device=args.device,
    )
    episodes = int(args.episodes or training_config["episodes"])
    best_model_path = Path(args.best_model_path) if args.best_model_path else Path(args.output_model).with_stem(
        f"{Path(args.output_model).stem}_best"
    )
    checkpoint_cfg = training_config.get("dqn", {}).get("checkpoint", {})
    checkpoint_metric = str(checkpoint_cfg.get("metric", "avg_delay"))
    checkpoint_mode = str(checkpoint_cfg.get("mode", "min"))
    checkpoint_interval = int(
        args.checkpoint_interval
        if args.checkpoint_interval is not None
        else checkpoint_cfg.get("interval_episodes", 25)
    )
    best_score = (
        float("-inf")
        if checkpoint_interval <= 0
        else (float("inf") if checkpoint_mode == "min" else float("-inf"))
    )

    try:
        for episode in range(episodes):
            env.reset()
            observation = env.get_observation()
            state = state_encoder.encode(env, observation)
            done = False
            episode_reward = 0.0
            episode_losses: list[float] = []
            step_index = 0

            while not done:
                valid_actions = env.get_valid_actions()
                action = agent.select_action(state, valid_actions)
                _, reward, done, info = env.step(action)
                next_observation = info["observation"]
                next_state = state_encoder.encode(env, next_observation)
                next_valid_actions = env.get_valid_actions() if not done else []
                elapsed_seconds = float(info.get("elapsed_seconds", training_config["decision_interval_sec"]))
                agent.remember(
                    state,
                    action,
                    reward,
                    next_state,
                    done,
                    next_valid_actions,
                    discount=agent.discount_for_elapsed(
                        elapsed_seconds,
                        training_config["decision_interval_sec"],
                    ),
                )
                loss = agent.train_step()
                if loss is not None:
                    episode_losses.append(loss)
                state = next_state
                episode_reward += reward
                step_index += 1

            agent.decay_epsilon()
            checkpoint_summary = None
            if checkpoint_interval > 0 and (
                (episode + 1) % checkpoint_interval == 0 or episode + 1 == episodes
            ):
                env.close()
                checkpoint_summary = evaluate_checkpoint_agent(
                    args,
                    training_config,
                    signal_config,
                    state_encoder,
                    agent,
                )
                if checkpoint_metric not in checkpoint_summary:
                    raise ValueError(f"Unknown DQN checkpoint metric: {checkpoint_metric}")
                candidate_score = float(checkpoint_summary[checkpoint_metric])
                if checkpoint_mode_is_better(candidate_score, best_score, checkpoint_mode):
                    best_score = candidate_score
                    agent.save(best_model_path)
            elif checkpoint_interval <= 0 and episode_reward > best_score:
                best_score = episode_reward
                agent.save(best_model_path)
            avg_loss = sum(episode_losses) / len(episode_losses) if episode_losses else 0.0
            log_line = (
                f"episode={episode + 1}/{episodes} "
                f"reward={episode_reward:.3f} "
                f"epsilon={agent.epsilon:.4f} "
                f"steps={step_index} "
                f"loss={avg_loss:.5f} "
                f"replay={len(agent.replay_buffer)}"
            )
            if checkpoint_summary is not None:
                log_line += f" checkpoint_{checkpoint_metric}={checkpoint_summary[checkpoint_metric]:.5f}"
            print(log_line)
    finally:
        env.close()

    agent.update_target()
    agent.save(args.output_model)
    print(f"saved_model={args.output_model}")
    if best_score in {float("inf"), float("-inf")}:
        best_score = 0.0
        agent.save(best_model_path)
    print(f"saved_best_model={best_model_path} best_{checkpoint_metric}={best_score:.5f}")


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(description="Train a SUMO DQN agent.")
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
        "--output-model",
        default=str(ROOT / "outputs" / "models" / "dqn_model.pt"),
    )
    parser.add_argument("--best-model-path", default=None)
    parser.add_argument("--episodes", type=int, default=None)
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--sumo-seed", type=int, default=None)
    parser.add_argument("--device", default="cpu", choices=["cpu", "cuda"])
    parser.add_argument(
        "--checkpoint-interval",
        type=int,
        default=None,
        help="Override DQN validation-checkpoint interval in episodes. Use 0 for training-reward selection.",
    )
    return parser.parse_args()


def main() -> None:
    """CLI entry point."""
    train(parse_args())


if __name__ == "__main__":
    main()
