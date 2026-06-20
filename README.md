# Scenario-Based Comparative Evaluation of Signal-Control Strategies Using SUMO

A graduation design project comparing fixed-time, full-actuated, tabular Q-Learning, and DQN-based adaptive signal control at a single isolated intersection.

## Current Research Frame

This project is a controlled SUMO-based simulation study. It does not claim direct field calibration or universal superiority of reinforcement learning. The goal is to compare signal-control strategies under repeatable scenarios while keeping the intersection geometry, phase order, yellow time, all-red time, pedestrian minimum, and metric extraction pipeline consistent.

The active comparison uses three control families:

- Fixed-time control
- Full-actuated control
- Q-Learning based adaptive control, reported as tabular Q-Learning and DQN

The active scenario set has two axes:

- Demand-pattern scenarios under the document-based congested traffic level
- Traffic-level scenarios based on the traffic-volume signal timing document

The conclusion should remain scenario-dependent: the project should identify which control strategy is useful under which condition, not select one universally superior method.

## Research Questions

1. Under random arrival demand, do responsive strategies such as full-actuated control, tabular Q-Learning, and DQN reduce delay and queues compared with fixed-time control?
2. Under mainline platooned arrivals, can fixed-time control remain competitive because of stable green allocation?
3. Under a demand regime shift, do learned policies show better adaptability than fixed-time or full-actuated control?
4. Under traffic-level scenarios, how do strategy rankings change as demand moves from congested to moderate and light?
5. How do strategies differ in delay, queue length, stop frequency, throughput, travel time, emissions, LOS, green allocation, and switch count?

## Scope Rules

- Single isolated intersection
- Same geometry across all scenarios
- Same phase order across all scenarios
- Same document-based yellow/all-red convention across all scenarios
- Demand-pattern scenarios change arrival structure under congested demand
- Traffic-level scenarios change volume and the matching signal timing profile
- Tabular Q-Learning uses sequential next-phase control
- DQN remains an experimental extension with a richer action representation, constrained by the same safety timing framework
- Real-world field calibration is not the current implementation target

## Scenario Structure

Scenario generation is driven by [configs/scenario_definitions.json](configs/scenario_definitions.json).

### Demand-Pattern Scenarios

These scenarios preserve the congested traffic level and change only the arrival pattern.

- `scenario_1_random_arrivals`: random arrivals around the congested hourly average
- `scenario_2_platooned_mainline`: 120-second mainline platoons with side-street random arrivals
- `scenario_3_demand_swap`: demand dominance shifts from east-west to north-south at absolute SUMO time `2400s`, or `1800s` into the analysis window after warm-up

### Traffic-Level Scenarios

These scenarios use random arrivals and isolate the volume/timing-profile effect.

- `scenario_4_traffic_congested`: congested state, `v/c >= 0.9`
- `scenario_5_traffic_moderate`: moderate state, `v/c = 0.77`, 10% reduced demand
- `scenario_6_traffic_light`: light state, `v/c = 0.68`, 20% reduced demand

Each scenario declares both `volume_profile` and `signal_profile`, so fixed-time, full-actuated, tabular Q-Learning, and DQN can be evaluated on the same demand/timing basis.

Generate scenario files:

```powershell
py -3 scripts\generate_scenarios.py
```

## Common Intersection and Timing Basis

The shared intersection uses one exclusive left-turn lane and two through lanes per approach. Right turns are treated as permitted movements without a separate protected right-turn phase.

Simulation timing:

- Simulation window: `0-4200s`
- Warm-up: `600s`
- Analysis window: `3600s`
- Step length: `1s`

Base congested volumes:

| Approach | LT  | TH   | RT  |
| -------- | ---:| ----:| ---:|
| EB       | 285 | 1020 | 145 |
| WB       | 270 | 980  | 138 |
| NB       | 185 | 740  | 95  |
| SB       | 178 | 715  | 88  |

Document-based fixed-time profiles:

| Traffic level | Fixed green sequence | Cycle  |
| ------------- | --------------------:| ------:|
| Congested     | `18 / 38 / 11 / 27`  | `114s` |
| Moderate      | `17 / 36 / 10 / 25`  | `108s` |
| Light         | `18 / 38 / 11 / 27`  | `114s` |

Full-actuated timing uses the same phase sequence and safety timing, with minimum green `8.1s`, passing time `0.9s`, and profile-specific maximum green from [configs/signal_config.json](configs/signal_config.json).

Tabular Q-Learning uses the document yellow/all-red convention and the 5-second decision interval. Tuned DQN additionally uses phase-specific `min_green`/`max_green` timing constraints from the document-based signal profiles to reduce excessive switching.

## Control Policies

### Fixed-Time

Fixed-time baselines use the profile-specific static timing plan from the traffic-volume signal timing document.

### Full-Actuated

Full-actuated baselines use the same phase order and safety timing, with detector-style actuated green extension bounded by profile-specific `minDur` and `maxDur`.

### Tabular Q-Learning

Tabular Q-Learning is intentionally scoped as an operational policy learner, not a phase-plan redesign tool.

- State: current phase, elapsed green bin, current/next/total queue levels, corridor imbalance, recent change features, spillback signal
- Action: `extend_5s` or `switch`
- Constraint: phase order remains fixed, so `switch` moves to the next phase only
- Timing: min green, max green, yellow, all-red, and pedestrian constraints remain active

### DQN

DQN is an experimental extension used to test whether a richer learner can improve on tabular Q-Learning under selected scenarios. It should be presented as an extension, not as a strict same-action-space replacement for tabular Q-Learning.

Current DQN implementation:

- Continuous state encoder with phase one-hot, elapsed green, total/current/next queue pressure, approach queue pressure, phase load ratios, queue trend, demand-balance shift, and analysis progress
- Dueling Double DQN network
- Double-DQN target calculation
- Replay buffer with prioritized replay
- 3-step return
- Time-aware discounting based on actual elapsed action duration
- Demand-level-aware throughput normalization from expected route arrivals
- Validation checkpointing
- Phase-selection action mode constrained by safety timing and tuned action masks

Current tuned checkpoint shape:

| Item                   | Current value                                                                     |
| ---------------------- | --------------------------------------------------------------------------------- |
| State schema           | `ContinuousStateEncoder.STATE_SCHEMA_VERSION = 3`                                 |
| State vector           | `32` values for the four-phase intersection                                       |
| Action space           | `5` actions: action `0` extends; actions `1..4` request target phase index `0..3` |
| Network                | Dueling MLP with hidden layers `[192, 128]`                                       |
| Discount / exploration | `gamma = 0.95`, epsilon `1.0 -> 0.05`, decay `0.99`                               |
| Replay and update      | buffer `100000`, batch `64`, warmup `2000`, train every `4` steps                 |
| Target update          | every `1000` DQN training steps                                                   |
| Optimization           | Adam `lr = 0.001`, Smooth L1 loss, gradient clip `5.0`                            |
| Return / sampling      | 3-step return, prioritized replay `alpha = 0.6`, beta `0.4 -> 1.0`                |

## DQN Improvement History

The DQN work has progressed through several steps.

### DQN v1

- Added continuous state encoding
- Added MLP DQN, replay buffer, target network, and valid-action masking
- Enabled direct comparison with tabular Q-Learning

### DQN v2

- Added Double-DQN target updates
- Added DQN-specific switch penalty
- Added phase-pressure and episode-progress features
- Improved demand-swap behavior relative to the first DQN attempt

### DQN v3

- Added phase-selection action space: action `0` extends; actions `1..N` request a target phase
- Added Dueling Double DQN
- Added prioritized replay
- Added 3-step return
- Added richer reward shaping for max phase pressure, pressure gap, approach imbalance, bad holds, throughput deficit, and switching cost
- Trained 500-episode DQN v3 models for the original three demand-pattern scenarios

### Document-Timing Realignment

After the scenario system was expanded to six scenarios, training and evaluation scripts were updated so RL policies infer the correct signal profile from each `.sumocfg`.

Changes:

- Scenario-specific signal profile resolution for training and evaluation
- Demand-level-aware throughput reward normalization
- Time-aware DQN transition discounting for actions that include yellow/all-red time
- Best-checkpoint selection during DQN training
- Shared evaluation output for panel analysis

### Tuned DQN, First Pass

The first tuned DQN revision focused on reducing poor phase-selection behavior.

Implemented changes:

- Stronger switch penalty
- Bad-switch penalty when the target phase pressure is not meaningfully better than the current phase
- Target-pressure bonus for switching to a higher-pressure target phase
- Target-pressure miss penalty for switching to a lower-pressure target phase
- Hold-serving bonus when extending a phase that still has meaningful load
- Reduced throughput reward pressure so the model does not chase throughput by over-switching
- Pressure-aware action mask

Scenario 1 comparison against the immediately preceding current DQN:

| Metric             | Previous current DQN | Tuned DQN first pass | Change        |
| ------------------ | --------------------:| --------------------:| -------------:|
| Avg delay          | 259.203s             | 193.134s             | 25.49% lower  |
| Avg queue          | 185.179m             | 166.410m             | 10.14% lower  |
| Avg waiting time   | 188.051s             | 149.043s             | 20.74% lower  |
| Avg travel time    | 314.532s             | 248.511s             | 20.99% lower  |
| Throughput         | 4240.667             | 5054.333             | 19.19% higher |
| Completed vehicles | 4210.333             | 5014.333             | 19.10% higher |
| Switch count       | 227.333              | 153.667              | 32.40% lower  |

Interpretation: tuned DQN first pass substantially improved over the immediately preceding current DQN, but still did not reach fixed-time or full-actuated performance in scenario 1.

### Tuned DQN, Conservative Timing Pass

To make tuned DQN behavior closer to fixed-time and full-actuated control, the current implementation now adds more conservative action and timing constraints.

Implemented changes:

- `next_or_max_pressure` action mask: DQN keeps the phase-selection model format, but valid actions are narrowed to `extend`, sequential `next phase`, and an exceptional `max pressure phase`
- Max-pressure exception requires a stronger pressure gap
- Switch cooldown forces extension for a short period after a new phase starts, when timing allows it
- Phase-specific `min_green`/`max_green` constraints come from the resolved document-based signal profile; the short-green penalty uses each phase's `base_green` as the document green reference
- Lost-time-aware switch penalty accounts for yellow/all-red time
- Short-green switch penalty discourages ending a phase too early relative to its document green length
- Balanced checkpoint score replaces avg-delay-only checkpointing

Current conservative action mask:

| Setting                     | Value                  | Meaning                                                               |
| --------------------------- | ----------------------:| --------------------------------------------------------------------- |
| `selection_policy`          | `next_or_max_pressure` | Allow sequential next phase and exceptional max-pressure phase        |
| `min_pressure_gap`          | `0.05`                 | General pressure qualification threshold                              |
| `min_target_load`           | `0.12`                 | Minimum target load for switching candidates                          |
| `switch_cooldown_sec`       | `15`                   | Force extension soon after a new phase starts when extension is valid |
| `max_pressure_requires_gap` | `true`                 | Require stronger evidence for max-pressure jumps                      |
| `max_pressure_min_gap`      | `0.12`                 | Stronger pressure gap for max-pressure exception                      |

Current DQN reward shaping is merged on top of the shared queue/delay/halt/spillback reward. The tuned DQN-specific weights are:

| Reward component               | Weight |
| ------------------------------ | ------:|
| `switch_penalty`               | `0.4`  |
| `max_phase_queue`              | `0.4`  |
| `phase_pressure_gap`           | `0.8`  |
| `approach_fairness`            | `0.3`  |
| `bad_hold_penalty`             | `0.8`  |
| `throughput_bonus`             | `0.8`  |
| `throughput_deficit`           | `0.05` |
| `bad_switch_penalty`           | `0.9`  |
| `bad_switch_pressure_gap`      | `0.05` |
| `target_pressure_bonus`        | `0.8`  |
| `target_pressure_miss_penalty` | `1.0`  |
| `hold_serving_bonus`           | `0.3`  |
| `hold_serving_min_load`        | `0.2`  |
| `lost_time_penalty`            | `0.35` |
| `short_green_switch_penalty`   | `0.5`  |
| `short_green_ratio`            | `0.8`  |

Balanced checkpoint score:

```text
balanced_score =
  avg_delay
  + 0.2 * avg_total_queue
  + 0.25 * switch_count_ratio
  + 0.2 * throughput_deficit
```

This score is lower-is-better. It prevents a checkpoint with slightly lower delay but excessive switching from being selected as the best model.

Current conservative tuned DQN configuration lives in:

- [configs/training.json](configs/training.json)
- [src/env/sumo_env.py](src/env/sumo_env.py)
- [scripts/run_train_dqn.py](scripts/run_train_dqn.py)

The conservative timing pass has now been trained and evaluated for all six scenarios at 500 episodes per scenario. Current tuned DQN results are stored with the `_dqn_500_tuned_eval_current.json` suffix under `outputs/metrics/`.

## Shared Evaluation Output

[scripts/run_evaluate.py](scripts/run_evaluate.py) and [scripts/run_evaluate_dqn.py](scripts/run_evaluate_dqn.py) produce JSON summaries intended to be reusable across control strategies.

Current summary fields include:

- Reward-based metrics
- Queue metrics
- Delay metrics based on `tripinfo.duration - route free-flow travel time`
- SUMO `timeLoss`
- Waiting time and waiting count
- Throughput based on outbound-edge discharge
- Completed vehicle count
- Travel time
- Emissions when SUMO provides them
- LOS
- Phase green allocation
- Switch/extend counts when applicable

The same output schema should be used for fixed-time, full-actuated, tabular Q-Learning, and DQN.

## Panel Analysis Plan

The panel should reorganize raw outputs into interpretation-oriented results.

Recommended analysis blocks:

- Scenario-by-scenario winner table
- Improvement-rate analysis against fixed-time and full-actuated baselines
- Stability analysis across repeated runs
- Demand-swap adaptability analysis
- Approach-level fairness analysis
- Signal-operation analysis using green allocation, switch count, extend count, and average green hold length

Recommended panel layout:

- Research structure diagram: `3 demand-pattern scenarios + 3 traffic-level scenarios` by `fixed-time / full-actuated / tabular Q-Learning / DQN`
- Core result table: best strategy, delay, queue, throughput, and improvement rate for each scenario
- Representative charts: delay/queue bar chart and demand-swap time-series chart
- Operation explanation: phase green allocation and switch count
- Conclusion box: condition-dependent strategy recommendation

Generate panel-analysis tables after summaries are available:

```powershell
py -3 scripts\generate_panel_analysis.py
```

For demand-swap adaptability, save per-decision time-series metrics during evaluation:

```powershell
py -3 scripts\run_evaluate.py --sumocfg scenarios\scenario_3_demand_swap.sumocfg --policy trained --model-path outputs\models\scenario_3_demand_swap_q_table.json --summary-path outputs\metrics\scenario_3_demand_swap_tabular_q_eval.json --time-series-path outputs\time_series\scenario_3_demand_swap_tabular_q.csv

py -3 scripts\run_evaluate_dqn.py --sumocfg scenarios\scenario_3_demand_swap.sumocfg --model-path outputs\models\scenario_3_demand_swap_dqn_model.pt --summary-path outputs\metrics\scenario_3_demand_swap_dqn_eval.json --time-series-path outputs\time_series\scenario_3_demand_swap_dqn.csv
```

## Baseline Generation

Generate fixed-time and full-actuated baseline SUMO configs with:

```powershell
py -3 scripts\generate_baselines.py
```

This creates:

- `scenarios/net/scenario1_high_congested_static.net.xml`
- `scenarios/net/scenario1_high_congested_actuated.net.xml`
- `scenarios/net/scenario1_high_moderate_static.net.xml`
- `scenarios/net/scenario1_high_moderate_actuated.net.xml`
- `scenarios/net/scenario1_high_light_static.net.xml`
- `scenarios/net/scenario1_high_light_actuated.net.xml`
- `scenarios/baselines/*_fixed_time.sumocfg`
- `scenarios/baselines/*_full_actuated.sumocfg`

The fixed-time baseline uses the traffic-level-specific static timing plan. The full-actuated baseline uses the same phase sequence and safety timing, with green `minDur`/`maxDur` taken from [configs/signal_config.json](configs/signal_config.json).

## Current Result Status

The old DQN v3 result table is retained only as historical context in output files. It should not be treated as the final project result because the project has since been realigned to the six-scenario structure and the document-based traffic-level timing system.

Current results have been generated for all six scenarios. All four policies are reported as 5-run evaluation averages using the shared SUMO seed set `12001-12005`; these evaluation seeds are separate from the Tabular Q and DQN training runs.

Team-share workbook:

- [outputs/reports/scenario_1_to_6_control_results.xlsx](outputs/reports/scenario_1_to_6_control_results.xlsx)

### Scenario 1: Random Arrivals, Congested

| Policy        | Avg delay | Avg queue | Throughput | Switch count |
| ------------- | ---------:| ---------:| ----------:| ------------:|
| Fixed-time    | 121.791s  | 107.478m  | 5360.800   | 115.000      |
| Full-actuated | 116.896s  | 105.680m  | 5374.200   | 104.600      |
| Tabular Q     | 154.858s  | 133.589m  | 5059.000   | 110.000      |
| Tuned DQN     | 149.131s  | 129.685m  | 5252.400   | 139.000      |

Best delay: full-actuated. Tuned DQN reduces average delay by 3.70% relative to tabular Q, but remains 22.45% higher than fixed-time and 27.58% higher than full-actuated.

### Scenario 2: Platooned Mainline, Congested

| Policy        | Avg delay | Avg queue | Throughput | Switch count |
| ------------- | ---------:| ---------:| ----------:| ------------:|
| Fixed-time    | 127.969s  | 113.262m  | 5438.600   | 115.000      |
| Full-actuated | 117.244s  | 107.784m  | 5482.800   | 104.800      |
| Tabular Q     | 175.730s  | 155.047m  | 5094.400   | 126.800      |
| Tuned DQN     | 147.773s  | 130.110m  | 5377.600   | 132.400      |

Best delay: full-actuated. Tuned DQN reduces average delay by 15.91% relative to tabular Q, but remains 15.48% higher than fixed-time and 26.04% higher than full-actuated.

### Scenario 3: Demand Swap, Congested

| Policy        | Avg delay | Avg queue | Throughput | Switch count |
| ------------- | ---------:| ---------:| ----------:| ------------:|
| Fixed-time    | 105.164s  | 91.092m   | 5174.600   | 115.000      |
| Full-actuated | 98.800s   | 88.284m   | 5422.600   | 111.600      |
| Tabular Q     | 145.735s  | 125.464m  | 5086.400   | 120.200      |
| Tuned DQN     | 109.549s  | 94.954m   | 5396.400   | 122.400      |

Best delay: full-actuated. Tuned DQN reduces average delay by 24.83% relative to tabular Q, but remains 4.17% higher than fixed-time and 10.88% higher than full-actuated.

### Scenario 4: Traffic Level, Congested

| Policy        | Avg delay | Avg queue | Throughput | Switch count |
| ------------- | ---------:| ---------:| ----------:| ------------:|
| Fixed-time    | 121.791s  | 107.478m  | 5360.800   | 115.000      |
| Full-actuated | 116.896s  | 105.680m  | 5374.200   | 104.600      |
| Tabular Q     | 148.289s  | 129.489m  | 5226.800   | 115.400      |
| Tuned DQN     | 135.694s  | 118.881m  | 5305.400   | 128.600      |

Best delay: full-actuated. Tuned DQN reduces average delay by 8.49% relative to tabular Q, but remains 11.42% higher than fixed-time and 16.08% higher than full-actuated.

### Scenario 5: Traffic Level, Moderate

| Policy        | Avg delay | Avg queue | Throughput | Switch count |
| ------------- | ---------:| ---------:| ----------:| ------------:|
| Fixed-time    | 90.054s   | 71.591m   | 4892.800   | 126.000      |
| Full-actuated | 91.579s   | 71.410m   | 4901.200   | 151.400      |
| Tabular Q     | 184.722s  | 142.518m  | 4542.200   | 136.800      |
| Tuned DQN     | 76.882s   | 59.671m   | 4949.200   | 112.000      |

Best delay: tuned DQN. Tuned DQN reduces average delay by 58.38% relative to tabular Q, 14.63% relative to fixed-time, and 16.05% relative to full-actuated, while also producing the highest throughput.

### Scenario 6: Traffic Level, Light

| Policy        | Avg delay | Avg queue | Throughput | Switch count |
| ------------- | ---------:| ---------:| ----------:| ------------:|
| Fixed-time    | 56.058s   | 38.712m   | 4423.800   | 115.000      |
| Full-actuated | 63.550s   | 42.376m   | 4405.400   | 180.600      |
| Tabular Q     | 57.408s   | 38.299m   | 4416.600   | 149.400      |
| Tuned DQN     | 66.943s   | 47.333m   | 4414.800   | 102.800      |

Best delay: fixed-time. Under the revised light-traffic timing and shared seed set, tabular Q is close to fixed-time, while Tuned DQN has the fewest switches but average delay is 16.61% higher than tabular Q, 19.42% higher than fixed-time, and 5.34% higher than full-actuated.

### Overall Interpretation

- Full-actuated remains the strongest delay baseline for scenarios 1-4 under the shared seed set.
- Tuned DQN improves over tabular Q-Learning on average delay in scenarios 1-5, with the largest gain in scenario 5.
- Scenario 5 is the only case where Tuned DQN gives the best delay result among all four policies.
- Scenario 6 favors fixed-time on delay; Tuned DQN trades higher delay for the lowest switch count.
- The current result should be framed as: DQN improves learned-control performance in several scenarios, but its advantage is scenario-dependent and not universal.

### Conclusion and Limitations Notes for Panel

Final panel conclusions should use a condition-dependent strategy recommendation rather than a universal winner claim:

- S1-S4 favor full-actuated control on average delay, queue, and throughput under the shared seed set.
- S5 favors Tuned DQN: it achieves `76.882s` average delay, improves `14.63%` over fixed-time and `16.05%` over full-actuated, and produces the highest throughput.
- S6 favors fixed-time on delay: tabular Q is close to fixed-time, while Tuned DQN has the fewest switches but worse delay than fixed-time, full-actuated, and tabular Q.
- Tuned DQN should be described as improving learned-control performance in S1-S5, not as universally outperforming conventional control.
- Demand-swap adaptability should mention the time-series result: full-actuated recovers immediately (`0s`), Tuned DQN recovers quickly (`10s`), tabular Q recovers later (`140s`), and fixed-time is slowest (`540s`).
- Signal-operation interpretation should not attribute every DQN weakness only to excessive switching. The latest S6 result shows that low switch count alone is insufficient; green allocation and average hold length must also match the demand level.

Current limitations to carry into the conclusion block:

- The evaluation comparison is fairer because all policies use the same SUMO seed set `12001-12005`, but Tabular Q and DQN training-run seed sensitivity has not been separately repeated.
- The study remains a controlled single-intersection SUMO experiment, not a field-calibrated validation study.
- Network coordination effects such as offset, progression, spillback propagation between intersections, and multi-intersection control are outside the current scope.

## Test Status

Run:

```powershell
.\.venv\Scripts\python.exe -m pytest tests
```

Current result:

```text
25 passed
```

## Main Files

- [configs/scenario_definitions.json](configs/scenario_definitions.json): six-scenario definitions
- [configs/signal_config.json](configs/signal_config.json): signal timing profiles and phase metadata
- [configs/training.json](configs/training.json): tabular Q-Learning and DQN training/reward settings
- [scripts/generate_scenarios.py](scripts/generate_scenarios.py): scenario generation
- [scripts/generate_baselines.py](scripts/generate_baselines.py): fixed-time and full-actuated baseline generation
- [scripts/run_train.py](scripts/run_train.py): tabular Q-Learning training
- [scripts/run_evaluate.py](scripts/run_evaluate.py): shared evaluation pipeline
- [scripts/run_train_dqn.py](scripts/run_train_dqn.py): DQN training
- [scripts/run_evaluate_dqn.py](scripts/run_evaluate_dqn.py): DQN evaluation
- [src/env/sumo_env.py](src/env/sumo_env.py): SUMO environment, reward calculation, action masks
- [src/utils/state_encoder.py](src/utils/state_encoder.py): discrete tabular-Q state encoder
- [src/utils/continuous_state_encoder.py](src/utils/continuous_state_encoder.py): continuous DQN state encoder
- [src/agent/dqn_agent.py](src/agent/dqn_agent.py): Dueling Double DQN agent with prioritized replay and n-step return

## Quick Commands

Generate scenarios:

```powershell
py -3 scripts\generate_scenarios.py
```

Generate baselines:

```powershell
py -3 scripts\generate_baselines.py
```

Re-evaluate the current fair-comparison result set:

```powershell
py -3 scripts\reevaluate_seeded_results.py --seed-base 12001 --runs 5
```

Train tabular Q-Learning on one scenario:

```powershell
py -3 scripts\run_train.py --sumocfg scenarios\scenario_1_random_arrivals.sumocfg --episodes 500 --output-model outputs\models\scenario_1_random_arrivals_tabular_q_500_current.json
```

Evaluate fixed-time:

```powershell
py -3 scripts\run_evaluate.py --sumocfg scenarios\baselines\scenario_1_random_arrivals_fixed_time.sumocfg --policy fixed_time --summary-path outputs\metrics\scenario_1_random_arrivals_fixed_time_eval_current.json --runs 5 --seed 12001
```

Evaluate full-actuated:

```powershell
py -3 scripts\run_evaluate.py --sumocfg scenarios\baselines\scenario_1_random_arrivals_full_actuated.sumocfg --policy full_actuated --summary-path outputs\metrics\scenario_1_random_arrivals_full_actuated_seed_12001.json --seed 12001
```

Train tuned DQN:

```powershell
py -3 scripts\run_train_dqn.py --sumocfg scenarios\scenario_1_random_arrivals.sumocfg --episodes 500 --output-model outputs\models\scenario_1_random_arrivals_dqn_500_tuned.pt --best-model-path outputs\models\scenario_1_random_arrivals_dqn_500_tuned_best.pt --device cpu
```

Evaluate tuned DQN:

```powershell
py -3 scripts\run_evaluate_dqn.py --sumocfg scenarios\scenario_1_random_arrivals.sumocfg --model-path outputs\models\scenario_1_random_arrivals_dqn_500_tuned_best.pt --summary-path outputs\metrics\scenario_1_random_arrivals_dqn_500_tuned_eval_current.json --runs 5 --seed 12001 --device cpu
```

## Next Work

- Generate panel-analysis tables and charts from the complete six-scenario result set
- Add or export demand-swap time-series outputs for adaptability analysis
- Decide which result blocks should go into the final presentation panel: winner table, delay/queue chart, throughput comparison, switch-count/green-allocation operation analysis
- Keep DQN framed as an experimental extension, not as proof that deep RL is universally superior

## Introduction & Goals in Panel pamphlet

기존 고정식 신호 제어는 사전에 설정된 주기와 녹색시간에 의존하기 때문에 과포화 상태나 방향별 수요 불균형, 유입 패턴 변화가 발생하는 상황에서 운영 효율이 저하될 수 있다. 이에 본 연구는 SUMO 기반 단일 교차로 시뮬레이션 환경에서 동일한 교차로 조건을 유지한 채 교통 수요 패턴과 교통량 수준을 달리한 시나리오를 구축한다. 이를 바탕으로 규칙 기반 신호 제어 방식인 고정식 제어와 전감응식 제어, 그리고 강화학습 알고리즘 Tabular Q-Learning과 DQN(Deep Q-Network)으로 학습 및 평가한 신호 제어 에이전트를 구현해 각 시나리오에 적용한다.
최종적으로 시나리오별 성능 비교를 통해 각 제어 방식이 효과적으로 작동하는 교통 조건을 확인하고, 강화학습 기반 신호 제어의 적용 가능성과 한계를 함께 검토하고자 한다.

## 3 keywords in this project

* 강화학습

* SUMO 시뮬레이션

* 교차로 운영 성능 평가

## Reflections in Panel pamphlet

본 연구를 통해 강화학습 기반 신호 제어가 항상 기존 방식보다 우수한 것은 아니며, 교통 조건에 따라 적합한 제어 전략이 달라진다는 점을 확인했다. 이 과정에서 신호 제어 성능은 알고리즘의 복잡도만으로 결정되지 않으며, 수요 패턴, 교통량 수준, 녹색시간 배분, 신호 전환 횟수, 황색 및 전적색으로 인한 손실시간이 함께 작용한다는 점을 확인했다. 특히 강화학습 기반 제어는 적절한 상태 표현과 보상 설계, 안전 제약 기반의 행동 제한이 함께 설계되지 않으면 기존 제어보다 안정적인 성능을 보장하기 어렵다.
향후에는 실제 교통 데이터 기반 보정, 다양한 교차로 구조로의 확장, 학습 seed에 따른 성능 안정성 검증을 추가하여 강화학습 기반 신호 제어의 실무 적용 가능성을 더욱 정밀하게 검토할 필요가 있다.
