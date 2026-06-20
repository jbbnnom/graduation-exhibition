# 판넬 구성안: Q-Learning 기반 교차로 신호제어 에이전트 구현

## 메인 제목

**SUMO 기반 단일 교차로 신호제어 전략 비교: Q-Learning 및 DQN 에이전트 구현**

## 한 문장 요약

동일한 교차로 구조와 안전 신호 제약을 유지한 상태에서, 수요 패턴이 다른 세 가지 SUMO 시나리오를 만들고 Fixed-time, Full-actuated, Tabular Q-Learning, DQN 신호제어 전략을 같은 평가 지표로 비교하였다.

## 판넬 핵심 메시지

- 본 프로젝트는 실제 교차로 성능을 직접 증명하는 현장 보정 연구가 아니라, 통제된 SUMO 환경에서 신호제어 로직을 비교하는 시뮬레이션 연구이다.
- 모든 전략은 같은 교차로 형상, 같은 4현시 순서, 같은 황색 시간, 전적색 시간, 최소/최대 녹색시간 제약 안에서 비교하였다.
- Q-Learning 에이전트는 교통 상태를 이산 상태로 변환하고, `5초 연장` 또는 `다음 현시 전환` 중 하나를 선택하도록 구현하였다.
- DQN은 Q-Learning의 확장 실험으로, 연속 상태 표현과 더 풍부한 행동 선택 구조를 사용해 동적 수요 변화에 대한 적응성을 확인하였다.
- 현재 실험에서는 Full-actuated 제어가 가장 안정적으로 우수했으며, DQN v3는 Tabular Q-Learning보다 지연과 처리량을 개선했지만 잦은 전환으로 인한 손실 시간이 한계로 나타났다.

---

## 1. 전체 프로젝트 흐름

```mermaid
flowchart LR
    A["공통 교차로 기준 설정<br/>차로 구성, 4현시, 황색 3초, 전적색 1초"] --> B["시나리오 생성<br/>Random / Platoon / Demand Swap"]
    B --> C["SUMO 시뮬레이션 환경 구축<br/>route, net, sumocfg"]
    C --> D["신호제어 전략 실행"]
    D --> D1["Fixed-time"]
    D --> D2["Full-actuated"]
    D --> D3["Tabular Q-Learning"]
    D --> D4["DQN v1-v3"]
    D1 --> E["공통 평가 파이프라인"]
    D2 --> E
    D3 --> E
    D4 --> E
    E --> F["지연, 대기행렬, 정지횟수, 처리량,<br/>통행시간, 배출량, LOS, 전환횟수 비교"]
    F --> G["시나리오별 조건부 결론 도출"]
```

### 판넬 문구

**같은 도로 조건에서 제어 로직만 바꿔 비교한다.**  
교차로 형상과 신호 안전 제약을 고정하고, 차량 수요 패턴만 변화시켜 각 신호제어 방식의 장단점을 비교하였다.

---

## 2. 실험 조건

| 구분 | 내용 |
|---|---|
| 시뮬레이터 | SUMO + TraCI |
| 대상 | 단일 독립 교차로 |
| 분석 구조 | 600초 warm-up + 3600초 분석 |
| 신호 현시 | EW 좌회전, EW 직진, NS 좌회전, NS 직진 |
| 안전 제약 | 황색 3초, 전적색 1초, 보행/최소녹색/최대녹색 제약 |
| Q-Learning 행동 | `extend_5s`, `switch` |
| DQN 행동 | 현재 현시 연장 또는 목표 현시 선택 |
| 비교 전략 | Fixed-time, Full-actuated, Tabular Q-Learning, DQN |

### 공통 기준 교통량

| 접근로 | 좌회전 (veh/h) | 직진 (veh/h) | 우회전 (veh/h) |
|---|---:|---:|---:|
| EB | 285 | 1020 | 145 |
| WB | 270 | 980 | 138 |
| NB | 185 | 740 | 95 |
| SB | 178 | 715 | 88 |

### 4현시 신호 구조

```mermaid
flowchart LR
    P1["Phase 0<br/>EW Left<br/>base 19s / min 10s / max 45s"] --> Y1["Yellow 3s<br/>All-red 1s"]
    Y1 --> P2["Phase 1<br/>EW Through<br/>base 39s / min 20s / max 70s"]
    P2 --> Y2["Yellow 3s<br/>All-red 1s"]
    Y2 --> P3["Phase 2<br/>NS Left<br/>base 12s / min 8s / max 30s"]
    P3 --> Y3["Yellow 3s<br/>All-red 1s"]
    Y3 --> P4["Phase 3<br/>NS Through<br/>base 28s / min 15s / max 55s"]
    P4 --> Y4["Yellow 3s<br/>All-red 1s"]
    Y4 --> P1
```

---

## 3. 시나리오 설계

| 시나리오 | 목적 | 수요 패턴 |
|---|---|---|
| Scenario 1: Random arrivals | 평균 교통량 주변의 일반적 변동 비교 | `probability = q / 3600` 방식의 무작위 도착 |
| Scenario 2: Platooned mainline | 주도로 군집 도착에서 안정적 신호주기와 반응형 제어 비교 | 동서축 주도로 차량이 120초 간격 platoon으로 도착 |
| Scenario 3: Demand swap | 갑작스러운 수요 전환에 대한 적응성 비교 | 2400초 시점에 EW 우세에서 NS 우세로 축 전환 |

### 판넬 문구

**시나리오는 교차로를 바꾸는 것이 아니라, 같은 교차로에 들어오는 수요의 시간적 패턴을 바꾸는 방식으로 설계하였다.**  
이를 통해 “어떤 제어 방식이 항상 우수한가”보다 “어떤 조건에서 어떤 방식이 유리한가”를 확인한다.

---

## 4. Q-Learning 에이전트 구조도

```mermaid
flowchart TB
    subgraph ENV["SUMO Environment"]
        S1["차량 위치 / 속도 / 정지 차량 수"]
        S2["차로별 대기행렬 및 접근로 압력"]
        S3["현재 현시, 경과 녹색시간"]
    end

    subgraph OBS["State Encoder"]
        E1["phase_id"]
        E2["elapsed_green_bin"]
        E3["current_phase_queue"]
        E4["next_phase_queue"]
        E5["total_queue"]
        E6["EW-NS imbalance"]
        E7["recent_balance_shift"]
        E8["spillback flag"]
    end

    subgraph AGENT["Tabular Q-Learning Agent"]
        Q1["Q-table<br/>Q(s, extend), Q(s, switch)"]
        Q2["epsilon-greedy<br/>탐색과 활용 균형"]
        Q3["Bellman update<br/>Q <- Q + alpha(r + gamma maxQ' - Q)"]
    end

    subgraph CTRL["Signal Controller"]
        C1["Valid action masking"]
        C2["min green / max green"]
        C3["yellow / all-red"]
        C4["phase order 유지"]
    end

    S1 --> OBS
    S2 --> OBS
    S3 --> OBS
    OBS --> Q1
    Q1 --> Q2
    Q2 --> C1
    C1 --> C2
    C2 --> C3
    C3 --> C4
    C4 --> ENV
    ENV --> R["Reward<br/>queue, delay, halt, spillback, throughput"]
    R --> Q3
    Q3 --> Q1
```

### 판넬 문구

**에이전트는 직접 신호 현시를 새로 설계하지 않는다.**  
Q-Learning은 고정된 현시 순서와 안전 제약 안에서 현재 녹색을 조금 더 유지할지, 다음 현시로 넘길지만 판단한다. 따라서 비교 대상인 Fixed-time, Full-actuated와 같은 교차로 조건을 유지하면서 운영 로직만 학습한다.

---

## 5. 강화학습 루프 도식

```mermaid
flowchart TD
    A["Episode 시작<br/>SUMO reset"] --> B["Warm-up 600초<br/>초기 혼잡 안정화"]
    B --> C["관측 수집<br/>queue, delay, phase, imbalance"]
    C --> D["상태 이산화<br/>8개 feature tuple"]
    D --> E["가능 행동 계산<br/>min/max green 기반 action mask"]
    E --> F{"epsilon-greedy<br/>행동 선택"}
    F --> G1["extend_5s<br/>현재 녹색 5초 연장"]
    F --> G2["switch<br/>황색+전적색 후 다음 현시"]
    G1 --> H["SUMO 5초 진행"]
    G2 --> H
    H --> I["새 관측 및 보상 계산"]
    I --> J["Q-table 업데이트<br/>Bellman equation"]
    J --> K{"3600초 분석 종료?"}
    K -- "No" --> C
    K -- "Yes" --> L["epsilon 감소<br/>모델 저장 및 평가"]
```

### Q-Learning 업데이트 식

```text
Q(s, a) <- Q(s, a) + alpha * [r + gamma * max Q(s', a') - Q(s, a)]
```

### 보상 설계 요약

| 구성 | 의미 |
|---|---|
| 대기행렬 비용 | 전체 queue ratio가 높을수록 감점 |
| 지연 비용 | 평균 속도 저하와 지연이 클수록 감점 |
| 정지 비용 | 정지 차량 비율이 높을수록 감점 |
| queue growth | 직전 관측 대비 queue가 증가하면 감점 |
| spillback | 포화에 가까운 queue 발생 시 큰 감점 |
| switch penalty | 불필요한 신호 전환 억제 |
| throughput bonus | 차량 방출량이 많으면 보상 |
| queue recovery bonus | queue가 감소하면 보상 |

---

## 6. DQN 확장 구현

```mermaid
flowchart LR
    A["Tabular Q-Learning 한계<br/>상태 조합 증가, 일반화 부족"] --> B["DQN v1<br/>Continuous state + replay + target network"]
    B --> C["DQN v2<br/>Double DQN + pressure/progress features"]
    C --> D["DQN v3<br/>Dueling Double DQN + prioritized replay + 3-step return"]
    D --> E["Phase-selection action<br/>현재 현시 연장 또는 목표 현시 선택"]
    E --> F["500 episode training<br/>scenario별 best/final checkpoint 평가"]
```

### DQN 상태 표현

- 현시 one-hot
- 경과 녹색시간
- 전체 queue pressure
- 현재/다음/최대 현시 부하
- 접근로별 queue pressure
- queue trend
- EW-NS 수요 균형 변화
- 분석 시간 진행률

### 판넬 문구

**DQN은 Q-table 대신 신경망으로 Q값을 근사한다.**  
이를 통해 이산 상태 조합에 의존하던 Tabular Q-Learning보다 더 연속적이고 풍부한 교통 상태를 반영할 수 있도록 확장하였다.

---

## 7. 구현 산출물

| 범주 | 구현 내용 | 주요 파일 |
|---|---|---|
| 시나리오 생성 | 3개 수요 패턴 route/sumocfg 자동 생성 | `scripts/generate_scenarios.py` |
| 기준 제어 생성 | Fixed-time, Full-actuated baseline config 생성 | `scripts/generate_baselines.py` |
| SUMO 환경 | TraCI 기반 reset, step, observation, reward, output 처리 | `src/env/sumo_env.py` |
| 신호 제어 | 현시 순서, 최소/최대 녹색, 황색/전적색, 행동 마스킹 | `src/controller/signal_controller.py` |
| Q-Learning | epsilon-greedy, Q-table, Bellman update, model save/load | `src/agent/q_learning_agent.py` |
| 상태 인코딩 | 8개 feature 기반 이산 상태 변환 | `src/utils/state_encoder.py` |
| DQN | Dueling Double DQN, prioritized replay, n-step return | `src/agent/dqn_agent.py` |
| 평가 | delay, queue, throughput, emissions, LOS 등 공통 지표 산출 | `scripts/run_evaluate.py`, `scripts/run_evaluate_dqn.py` |
| 검증 | 상태 인코더 및 컨트롤러 테스트 | `tests/test_state_and_controller.py` |

### 작업 범위

이 저장소의 핵심 작업 범위는 공통 시나리오 생성, SUMO 실행 파이프라인, Q-Learning 학습/평가, DQN 학습/평가, 공통 평가 지표 추출이다. Fixed-time과 Full-actuated는 비교 기준으로 함께 평가하되, 최종 기준 구현은 같은 시나리오와 같은 지표 체계에서 검증되는 형태로 통합한다.

---

## 8. 최종 비교 결과

| Scenario | Policy | Avg delay (s) | Avg queue (m) | Stops/veh | Throughput | Switch |
|---|---|---:|---:|---:|---:|---:|
| Random arrivals | Fixed-time | 100.527 | 89.516 | 1.569 | 5498.667 | 119.0 |
| Random arrivals | Full-actuated | 86.068 | 80.356 | 1.029 | 5592.000 | 80.0 |
| Random arrivals | Tabular Q | 198.702 | 168.759 | 3.599 | 4849.000 | 167.7 |
| Random arrivals | DQN v3 500 | 191.156 | 162.606 | 3.979 | 5087.000 | 192.7 |
| Platooned mainline | Fixed-time | 89.902 | 78.144 | 1.175 | 5578.667 | 119.0 |
| Platooned mainline | Full-actuated | 74.631 | 71.706 | 0.930 | 5603.000 | 89.0 |
| Platooned mainline | Tabular Q | 190.964 | 159.769 | 3.590 | 4778.000 | 168.0 |
| Platooned mainline | DQN v3 500 | 176.659 | 152.085 | 3.579 | 5161.000 | 190.7 |
| Demand swap | Fixed-time | 89.457 | 79.727 | 1.389 | 5230.333 | 119.0 |
| Demand swap | Full-actuated | 63.118 | 54.667 | 0.923 | 5545.000 | 103.0 |
| Demand swap | Tabular Q | 171.022 | 134.138 | 2.835 | 4606.667 | 151.3 |
| Demand swap | DQN v3 500 | 162.179 | 133.522 | 3.337 | 5078.333 | 192.3 |

### 결과 해석

- Full-actuated는 세 시나리오 모두에서 가장 낮은 평균 지연과 안정적인 처리량을 보였다.
- Tabular Q-Learning은 구현상 학습 루프와 안전 제약을 갖추었지만, 현재 상태/행동 표현에서는 기존 제어보다 성능이 낮았다.
- DQN v3는 Tabular Q-Learning 대비 모든 시나리오에서 평균 지연 또는 처리량을 개선하였다.
- 특히 Demand swap에서 DQN v3는 Tabular Q보다 평균 지연을 `171.022s -> 162.179s`, 처리량을 `4606.667 -> 5078.333`으로 개선하였다.
- 다만 DQN v3는 전환 횟수가 많아 황색/전적색 손실 시간이 커졌고, 이 점이 Fixed-time 및 Full-actuated 대비 성능 한계로 나타났다.

---

## 9. 판넬 권장 레이아웃

### 좌측: 연구 문제와 실험 환경

- 제목과 한 문장 요약
- “현장 보정이 아닌 통제 시뮬레이션 비교 연구”라는 범위 명시
- 교차로 4현시 구조도
- 세 가지 시나리오 표

### 중앙: 강화학습 구현

- Q-Learning 에이전트 구조도
- 강화학습 루프 도식
- 상태, 행동, 보상 설계 요약
- 안전 제약은 Signal Controller가 action masking으로 보장한다는 설명

### 우측: 확장 및 결과

- DQN v1-v3 발전 흐름
- 평가 지표 목록
- 최종 비교 결과 표
- 핵심 결론: “학습형 제어는 적응성 가능성을 보였지만, 현재 조건에서는 Full-actuated가 가장 안정적”

---

## 10. 발표용 결론 문구

본 프로젝트는 SUMO 기반 단일 교차로 환경에서 Fixed-time, Full-actuated, Tabular Q-Learning, DQN 신호제어 전략을 동일한 조건으로 비교할 수 있는 실험 프레임워크를 구축하였다. Q-Learning 에이전트는 대기행렬, 현시 상태, 축별 수요 불균형, 최근 변화량을 상태로 받아 현재 녹색을 연장하거나 다음 현시로 전환하는 방식으로 구현되었다. DQN 확장은 더 풍부한 상태 표현과 신경망 기반 Q값 근사를 통해 Tabular Q-Learning보다 동적 수요 변화에 더 잘 반응하는 가능성을 보였다. 그러나 현재 실험에서는 잦은 신호 전환으로 인한 손실 시간이 학습형 제어의 주요 한계였으며, 전통적인 Full-actuated 제어가 가장 안정적인 성능을 나타냈다.

## 11. 후속 개선 방향

- 황색/전적색 손실 시간을 명시적으로 반영하는 reward 개선
- 실제 평가 지표 기반 checkpoint 선택
- 목표 녹색시간 또는 hold-duration 행동 추가
- demand swap 시점 무작위화로 일반화 성능 향상
- 최근 도착률, 방출률, 녹색 유지 한계효과 등 detector-like feature 추가
