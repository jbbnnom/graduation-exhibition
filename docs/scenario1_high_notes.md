# Scenario 1 Demo Notes

이 시나리오는 `교차로 설계.docx`의 `Scenario 1. 교통량 많음` 내용을 바탕으로 만든 데모용 SUMO 입력 세트다.

## Reflected Design Points

- 보호좌회전 포함 4현시
- 1현시: EB-WB 좌회전
- 2현시: EB-WB 직진
- 3현시: NB-SB 좌회전
- 4현시: NB-SB 직진
- 각 접근로 차로 구성: `1차로 보호좌회전 / 2차로 직진 / 3차로 직진+우회전`
- 고정시간 신호 기준 녹색: `20 / 40 / 13 / 29초`
- 황색은 각 phase 뒤 `3초`

## Demand Assumptions Used

문서에 직접 적힌 좌회전 수요는 그대로 사용했다.

- EB-LT: 285 veh/h
- WB-LT: 270 veh/h
- NB-LT: 185 veh/h
- SB-LT: 178 veh/h

직진 수요는 문서의 critical lane 계산값을 데모용으로 방향별로 단순 분배했다.

- EB-TH: 590 veh/h
- WB-TH: 590 veh/h
- NB-TH: 422 veh/h
- SB-TH: 422 veh/h

이는 발표용 데모를 빠르게 구성하기 위한 근사치이며, 추후 팀 설계 자료에 맞춰 조정 가능하다.

현재 route 파일에는 우회전 수요를 별도로 넣지 않았다. 따라서 차로 구조는 `직/우 가능`이지만, 기본 데모에서는 우회전 차량이 거의 보이지 않을 수 있다.

## Files

- `scenarios/net/scenario1_high.nod.xml`
- `scenarios/net/scenario1_high.edg.xml`
- `scenarios/net/scenario1_high.con.xml`
- `scenarios/net/scenario1_high.tll.xml`
- `scenarios/routes/scenario1_high.rou.xml`
- `scenarios/scenario1_high.sumocfg`

## Build

먼저 network를 생성한다.

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\build_scenario1_high.ps1
```

그 다음 SUMO 실행 또는 학습 스크립트에 `scenarios/scenario1_high.sumocfg`를 넘기면 된다.
