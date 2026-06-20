# Design Notes

## Source Priority

This project should use the following source priority during implementation decisions:

1. `교차로 기준 정리.docx`
2. `실험조건 시나리오 의견 및 평가 지표 제안.txt`
3. `최종 주제 2.docx` only for research flow, comparison framing, and high-level study narrative

Important clarification:

- `최종 주제 2.docx` is not the authoritative implementation spec for Q-Learning state, reward, or low-level modeling choices.
- If its detailed RL setup conflicts with the current experimental direction already established in code, the current code-side direction may continue as long as it supports the latest two documents and the shared research framing.

## Active Research Frame

The intended final comparison is:

- Fixed-time
- Full-actuated
- Q-Learning

under:

- same geometry
- same phase order
- same signal safety constraints
- same common intersection baseline
- different control logic only

Real-world field calibration is currently outside scope.

## Current Branch Responsibility

This branch currently owns:

- common scenario definitions
- scenario generation
- Q-Learning implementation
- common evaluation metrics and summary output

This branch does not currently own:

- the teammate's fixed-time logic
- the teammate's full-actuated logic

That means our job is not to implement those baselines right now, but to make sure the repository can evaluate them consistently later.

## Thread Summary

This thread produced the following project-level decisions:

- the project should continue in the current code-driven direction rather than inherit old low-level RL wording from `최종 주제 2.docx`
- the final comparison frame is still `fixed-time vs full-actuated vs Q-Learning`
- Q-Learning implementation details may be improved experimentally as long as comparability is preserved
- DQN is considered a possible future extension, not the current baseline
- the same metrics schema should be reused later when teammate baselines are added
- scenario names should be simple and presentation-friendly
- all three scenarios must use the exact same common intersection and signal constraints
- only the demand pattern is allowed to differ by scenario

## Q-Learning Direction

The current codebase keeps the operational form that has already been developed in this thread:

- tabular Q-Learning remains the active method for now
- actions remain limited to green extension or phase termination
- timing and safety constraints remain external to the agent
- state and reward may keep evolving experimentally to better handle the three selected scenarios, as long as yellow/all-red timing and shared signal constraints remain explicit in the environment

This is considered valid even if older proposal text suggested a simpler RL setup.

The current working philosophy is:

- improve state and reward only if it helps the selected scenarios
- keep the action space interpretable for graduation-study reporting
- prefer experimental clarity over architectural complexity
- keep the RL module ready for fair comparison against fixed-time and full-actuated control

## Scenario Interpretation

The active three scenarios are:

- `1`: random arrivals around the target hourly mean
- `2`: mainline platoons every 120 seconds with random side-street arrivals
- `3`: baseline demand first, then east-west and north-south demand swapped in the second half of the analysis period
  In implementation this swap happens at absolute SUMO time `2400s`, which corresponds to `1800s` after the `600s` warm-up.

All non-demand conditions must remain fixed across these three scenarios.

The numbering was intentionally remapped in this thread:

- old `2-2` -> current scenario `1`
- old `3` -> current scenario `2`
- old `4` -> current scenario `3`

Implementation meaning:

- scenario `1` uses `probability=q/3600`
- scenario `2` uses 120-second platoons on the main road and random side-street arrivals
- scenario `3` uses baseline demand first, then swaps `EB-WB` and `NB-SB` demand at absolute SUMO time `2400s`, which is the midpoint of the post-warm-up analysis period

## Common Intersection Interpretation

The common intersection baseline now follows `교차로 기준 정리.docx`.

Shared baseline values:

- analysis time `3600s` with `600s` warm-up
- base turning volumes:
  - `EB 285/1020/145`
  - `WB 270/980/138`
  - `NB 185/740/95`
  - `SB 178/715/88`
- static signal reference:
  - `19s` EB-WB left
  - `39s` EB-WB through
  - `12s` NB-SB left
  - `28s` NB-SB through
  - `3s` yellow after each green
  - `1s` all-red after each yellow
  - `114s` cycle

This common baseline must stay identical across scenarios and control strategies unless the study direction is explicitly changed.

## Evaluation Direction

The current shared evaluation pipeline should stay usable for all three control strategies later.

Target comparison indicators include:

- average delay
- approach delay
- LOS
- queue length
- stop frequency / waiting count
- throughput

Additional metrics are acceptable as long as these core comparison outputs remain available in a common format.

The user also requested that detailed SUMO implementation wording from the scenario note should not dominate the project. The important requirement is output availability and fair comparability, not reproducing every wording detail from the note.

## Implementation Guardrails

- Do not redesign the phase plan just to improve RL performance.
- Do not treat old proposal wording about Q-Learning internals as binding.
- Keep the repository ready for later validation of teammate baseline outputs.
- Prefer changes that improve comparability and experimental clarity over changes that only improve RL complexity.
- Keep scenario generation logic readable and traceable to the latest requirement notes.
- Keep names and outputs presentation-friendly when that does not reduce technical clarity.

## Open Practical Tasks

- keep scenario and metric definitions stable
- keep Q-Learning tuning aligned to the latest two documents
- prepare a clean comparison workflow for future fixed-time and full-actuated results
- only revisit DQN or larger RL changes if the project direction explicitly shifts beyond the current Q-Learning-centered framing
