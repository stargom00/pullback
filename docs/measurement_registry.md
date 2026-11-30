# 측정 등록부

> 2026-10-09 신설(사용자 결정). "새 측정은 한 달에 하나" 제한을 폐지하고, 대신 **모든 측정을 여기에 한 줄씩** 남긴다.
> - **실행 전 "등록"**: 사전등록 문서가 커밋되면 행을 추가하고 판정 칸에 `등록(미실행)`.
> - **실행 후 "결과"**: 판정 칸을 채운다. **기각·미달·재현 불가도 기록한다**(지우지 않는다).
> - 사전등록 → 결과 본 뒤 조건 변경 금지(미달이어도 재실행 금지), 한 측정 안의 여러 가설은 Bonferroni — 그대로다(CLAUDE.md
>   "측정 운영 규칙").
> - 판정 표기: 채택 / 기각 / 철회(이전 채택을 뒤집음) / 측정만(채택 기준 없는 기술) / 회귀확인 / 진단 / 판단 불가 / 결과 기록 누락 / 탐색(판정 없음 — 패턴 서술, 확인군 사전등록 전 채택 불가).
> - 2026-09-01 ~ 2026-10-09 행은 신설 시점에 docs·결과 파일에서 옮겨 적었다(문서 표기를 그대로 따름 — 애매한 건은 표 아래 메모).

| 날짜 | 측정(스크립트 `scripts/measurements/<이름>.py`) | 가설·측정 | 판정 | 문서 |
|---|---|---|---|---|
| 09-01 | 2026-09-01_confirm_entry_90cp_revalidation | 안C(돌파임박)/안C'(눌림목) 확인진입 EV 90cp 재검증 | 채택 → **철회**(09-04, 피벗진입 가정 무효) | docs/kr_us_strategy_map.md "우선순위5", docs/confirm_entry_lookahead_2026-09-04.md |
| 09-01 | 2026-09-01_depth_atr_gate_90cp_revalidation | 눌림폭 depth_atr 게이트 증분 EV 재검증 | **철회**(v5.132): 증분 0.018R < 기존 0.061R | docs/kr_us_strategy_map.md "우선순위1" |
| 09-01 | 2026-09-01_jongga_universe_v2_revalidation | 종가베팅 조합 A를 거래대금 유니버스 v2로 재측정 | **채택 유지**: 비용 차감 +0.80%, z 3.54, n 292 | docs/kr_jongga_betting_backtest.md "재측정 결과(2026-09-01)" |
| 09-01 | 2026-09-01_kr_multi_hit_90cp_revalidation | KR 돌파 계열 다중히트(🔱) 보너스 EV | **철회**(v5.134): +0.055R, z 1.32 | docs/kr_us_strategy_map.md "우선순위3" |
| 09-01 | 2026-09-01_kr_rsi_under50_90cp_revalidation | KR 돌파 계열 RSI<50 회피 | **철회**(v5.135): 반분 +0.12/−0.02R | docs/kr_us_strategy_map.md "우선순위4" |
| 09-01 | 2026-09-01_macro_regime_sector_performance | 매크로 레짐별 섹터 성과 예측력 | **기각**: 겹침률 KR 6.7%·US 20.8%(기준 50%) | docs/macro_regime_sector.md |
| 09-01 | 2026-09-01_macro_shortterm_shock_sector_reaction | 지표 급변 뒤 주간 섹터 반응 예측력 | **기각**: 겹침률 KR 29.2%·US 20.8% | docs/macro_shortterm_shock_reaction.md |
| 09-01 | 2026-09-01_reignition_confirm_close_vs_high | 재점화 확인진입 종가 vs 고가 기준 | **판단 불가**: z 0.40, 기존(고가) 유지 | docs/kr_theme_leader_reignition.md "후속 — Close vs High" |
| 09-01 | 2026-09-01_rs_gate_e_90cp_revalidation | RS 게이트 E 증분 EV | **철회**(v5.133): 증분 0.034R < 0.084R | docs/kr_us_strategy_map.md "우선순위2" |
| 09-02 | 2026-09-02_canslim_eps_growth_pullback_us | US 눌림목 EPS 성장(C·A) 필터 | **기각**: 지표 6개 전부 미달 | docs/canslim_eps_growth_pullback_us_investigation.md |
| 09-02 | 2026-09-02_post_entry_stall_exit_ev | 진입 후 정체 조기청산 vs 보유 | **기각**: 통과 0/27(최대 z 1.93) · 09-12 재검증 재현 불가 | docs/post_entry_stall_exit_ev.md, docs/stall_exit_bench_revalidation.md |
| 09-03 | 2026-09-03_long_box_breakout_frequency | 120·250봉 장기 박스돌파 신규 히트 수 | **측정만**: 120봉은 기존 창과 91~94% 중복 | docs/kr_us_strategy_map.md "250봉 장기 박스돌파 창" |
| 09-03 | 2026-09-03_super_filter_ev_90cp_revalidation | 슈퍼대장 필터 소속 EV | **철회**: −0.020R, z −1.57 · 09-12 재검증 유지 | docs/kr_us_strategy_map.md "우선순위6", docs/super_filter_bench_revalidation.md |
| 09-04 | 2026-09-04_boxbreak_basevol_diagnostic | base_vol50 구/신 정의로 확인 판정이 갈리나 | **진단**: flip 0건 | docs/kr_us_strategy_map.md ⑤ |
| 09-04 | 2026-09-04_confirm_entry_grid_search_5tabs | 확인조건 격자(거래량×종가위치) 5탭 | 채택 → **철회**(09-04, 피벗진입 가정) | docs/kr_us_strategy_map.md "확인조건 격자탐색" |
| 09-04 | 2026-09-04_kr_confirm_entry_all_tabs_90cp_checks | 5탭 KR 안C 결론 보강 확인 | 채택 보강 → **철회**(09-04) | docs/kr_us_strategy_map.md "후속 확인 ①②③④" |
| 09-04 | 2026-09-04_kr_confirm_entry_all_tabs_90cp_entry_buystop | 안D(피벗 buy-stop)·안C' 5탭 | **기각**: 5탭 미달 · 09-12 재검증 유지 | docs/confirm_entry_lookahead_2026-09-04.md e), docs/buystop_bench_revalidation.md |
| 09-04 | 2026-09-04_kr_confirm_entry_all_tabs_90cp_entry_close | 확인진입 진입가 = 확인일 종가, 5탭 | 피벗진입 EV **철회** · 돌파임박 KR 채택(0.157R z 2.37) → **철회**(09-11) | docs/kr_us_strategy_map.md ⑥, docs/confirm_entry_close_bench_revalidation.md |
| 09-04 | 2026-09-04_kr_confirm_entry_all_tabs_90cp | KR 5탭 확인진입(안C) EV | 채택 → **철회**(09-04) | docs/confirm_entry_lookahead_2026-09-04.md a) |
| 09-04 | 2026-09-04_long_box_ev_stage2 | 250봉 비중복 장기 박스돌파 안C EV | **기각**: 0.256R z 1.58 | docs/kr_us_strategy_map.md "250봉 장기 박스돌파 창" |
| 09-04 | 2026-09-04_zerovol_prevalence_check | 5탭 KR base_vol≤0 빈도 | **진단**: 0건 | docs/kr_us_strategy_map.md ⑤ |
| 09-07 | 2026-09-07_kr_us_breakout_boxbreak_post_pivot_consolidation_ev | 돌파일 종가의 피벗 대비 ATR 거리별 EV | **채택(표시 전용 경고)**: 0~0.5ATR z ≤ −2.75 · 안착 대기 기각 · 09-12 유지 | docs/kr_us_strategy_map.md, docs/display_only_bench_revalidation.md |
| 09-07 | 2026-09-07_kr_us_confirm_entry_stop_width_atr_multiple_ev | 손절폭 ATR 배수별 손절 도달률·EV | **채택(표시 전용 정보)**: 10조합 단조 · 09-12 유지 | docs/kr_us_strategy_map.md, docs/display_only_bench_revalidation.md |
| 09-08 | 2026-09-08_kr_imminent_pre_pivot_entry_ev | KR 돌파임박 피벗 아래 선진입 | **기각**: −0.054R, z −1.15 | docs/kr_us_strategy_map.md |
| 09-08 | 2026-09-08_us_pullback_atr_pct_bucket_ev | US 눌림목 ATR% 구간별 EV | **기각**: z 2.30이나 반분 미재현 | docs/kr_us_strategy_map.md |
| 09-08 | 2026-09-08_us_pullback_immediate_2nd_sort_candidates | US 눌림목 2차 정렬 후보 3개 | **기각**: 3후보 미달 | docs/kr_us_strategy_map.md |
| 09-10 | 2026-09-10_jongga_exit_timing | 종가베팅 익일 시가 vs 익일 종가 매도 | **무효(오염)** → 정제 재측정(10-09 exit_timing_clean) 미달로 대체 — 원판정 미달(+0.18%p, z 0.34)이었으나 OHLC=0 오염 1건(201490.KQ) 포함, 빼면 재현 게이트 실패. 재실행 안 함(2026-10-09 사용자 지시). 정제 후 재측정은 jongga_exit_timing_clean으로 새로 등록 | docs/kr_jongga_betting_backtest.md "사전등록: 매도 타이밍" > "결과(2026-09-10 실행)" |
| 09-11 | 2026-09-11_confirm_entry_close_bench_revalidation | 종가진입 5탭 벤치마크 룩어헤드 수정 재검증 | **철회**(돌파임박 KR): z 1.84/1.93 | docs/confirm_entry_close_bench_revalidation.md |
| 09-11 | 2026-09-11_imminent_score_rank_vs_return | 돌파임박 score 순위 vs 5일 수익률 | **기각**("무의미"): ρ −0.047 | docs/imminent_score_rank_vs_return.md |
| 09-12 | 2026-09-12_buystop_bench_revalidation | 안D buy-stop 벤치마크 수정 재검증 | **원판정 유지**(기각) | docs/buystop_bench_revalidation.md |
| 09-12 | 2026-09-12_display_only_bench_revalidation | 표시 전용 근거 2건 벤치마크 수정 재검증 | **원판정 유지** | docs/display_only_bench_revalidation.md |
| 09-12 | 2026-09-12_stall_exit_bench_revalidation | 정체 조기청산 벤치마크 수정 재검증 | **판정 없음(재현 불가)**: R0 게이트 실패 | docs/stall_exit_bench_revalidation.md |
| 09-12 | 2026-09-12_super_filter_bench_revalidation | 슈퍼대장 필터 벤치마크 수정 재검증 | **철회 유지**: z −0.77 | docs/super_filter_bench_revalidation.md |
| 09-13 | 2026-09-13_jongga_surge_gap_count | 급등일 군·대조군 표본 수, 재현 게이트 | **진단**: 131 / 155, 게이트 통과 | docs/jongga_surge_day_gap.md §1.3 |
| 09-13 | 2026-09-13_jongga_surge_gap_test | 종가베팅 급등일(+15%) 익일 갭 vs 대조 | **통과 — 기록만**(사전등록 §1.5, 조건 변경 없음): z 2.26 | docs/jongga_surge_day_gap.md §2 |
| 09-13 | 2026-09-13_stage1to2_setup | Stage 1→2 셋업 20일 수익률 vs 눌림목 | **기각**: MWU z −3.08 | docs/stage1to2_base_setup.md §2 |
| 09-14 | 2026-09-14_pullback_quality_axes_b2 | 누락 3항목 판별력 | **기각**: 0/3 | docs/pullback_quality_axes_b2.md §2 |
| 09-14 | 2026-09-14_pullback_quality_axes | 눌림목 score 항목별 판별력 | **기각**: 0/14 | docs/pullback_quality_axes.md §2 |
| 09-18 | 2026-09-18_fetch_window_730_vs_1900_regression | KR fetch 730→1900일 5탭 회귀 | **회귀확인**: 차이 0건 | docs/kr_us_strategy_map.md "KR 창 730→1900일" |
| 10-06 | 2026-10-06_abc_display_only_check | v5.331 ABC 표시 전용 변경 전후 등급 | **회귀확인**: 2,455종목 차이 0건 | CLAUDE.md ABC 항목 |
| 10-09 | 2026-10-09_ma99_breakout_retest | 바닥형 MA99 돌파 뒤 되돌림 지지 진입 EV | **기각**: A EV −0.053R, z 2.58(판정식 1·3 미달) | docs/ma99_breakout_retest.md §2 |
| 10-09 | 2026-10-09_lowpoint_departure_rest_entry | 저점 주봉 히트 출발 다음 날 진입 EV(H1) · 출발 크기 상·하(H2) | **H1 기각**: A −0.132R vs C +0.137R, z −8.08 · **H2 기각**: z 0.38 (기각 확정 — 생존편향 원칙) | docs/lowpoint_departure_rest_entry.md §2 |
| 10-09 | 2026-10-09_jongga_adoption_clean_revalidation | 종가베팅 채택(조합 A) 재현 검증 — 원문 그대로 + 데이터 정제만(CleanView), 3.54→1.80 분해 | **채택 유지(통과)**: 정제 후 +0.796%, z 3.20, n 301, 반분 +1.005/+0.601%. 3.54→1.80 하락은 거의 전부 오염(201490.KQ T+1 시가 0 → −100%) | docs/jongga_adoption_clean_revalidation.md |
| 10-09 | 2026-10-09_jongga_exit_timing_clean | 종가베팅 매도 타이밍 (a)익일 시가 vs (d)익일 종가 — 09-10 측정을 데이터 정제만 바꿔 재측정, Bonferroni 2개(z 2.24, 해석 기본값) | **미달 — 현행(익일 시가) 유지**: 게이트 통과(+0.796%), (d)−(a) +0.528%p, 대응 z 1.41(< 2.24), 이전 절반 +0.289%p(< 0.30) | docs/jongga_exit_timing_clean.md |
| 10-09 | 2026-10-09_bull_candle_departure_entry | 저점 주봉 히트 → **기준양봉**(종가 ≥ 전일×1.15·양봉) 출발 다음 날 진입 EV — 직전 측정(+5% 고가 출발) 기각 후 정의 수정, Bonferroni 2개(z 2.24) | **기각**: A −0.162R vs C +0.088R, z −7.33, 반분 모두 A<C — 출발 진입 종결(해석 기본값 2) | docs/bull_candle_departure_entry.md |
| 10-09 | 2026-10-09_bull_candle_support_entry | 저점 주봉 히트 → 장대양봉(종가 ≥ 전일×1.15·양봉) → 눌림 1일+ → 지지선((시가+종가)/2) 유지 → 20거래일 안 확인봉(양봉·종가 > 전일 고가) → 다음 날 시가 진입 — 같은 데이터 세 번째 가설, Bonferroni 3(z 2.39) | **기각**: A −0.168R vs C +0.065R, z −6.08, 반분 모두 A<C — 출발 계열 진입 과거 데이터로 종결(해석 기본값 2) | docs/bull_candle_support_entry.md |
| 10-09 | 2026-10-09_ma600_bull_candle_breakout | 전체 종목(KIND − 관리) 장대양봉(종가 ≥ 전일×1.15·양봉) 중 전일 종가 < MA600 → A 당일 종가 > MA600(돌파) vs C ≤ MA600(하락 중), 다음 날 시가 진입·손절 장대양봉 시가 — 같은 아이디어 다섯 번째(99와 함께), Bonferroni 5 z 2.58 · 3,000일 데이터(실행 전 수정) | **기각**: A −0.128R vs C −0.158R, z 0.75, 전반 A<C — 600일선 돌파 장대양봉 진입 종결 | docs/ma600_bull_candle_breakout.md |
| 10-09 | 2026-10-09_ma99_bull_candle_breakout | 600일선과 같은 설계(스크립트 import, 선 길이만 99): 전일 종가 < MA99 장대양봉 → A 종가 > MA99 vs C ≤ MA99, 다음 날 시가 진입 — MA99 돌파 후 되돌림(기각)과 별개, Bonferroni 5 z 2.58 · 3,000일 | **기각**: A −0.137R vs C +0.229R, z −11.07, 반분 모두 A<C — 99일선 돌파 장대양봉 진입 종결 | docs/ma99_bull_candle_breakout.md |
| 10-09 | 2026-10-09_ma600_good_pullback | 600일선 기준봉(장대양봉, A 돌파 vs C 선 아래) → 눌림 + 매물대(ABC supply_profile) 닿음 + 10~50일선 구간 닿음 + 일봉 반전봉(④ LTF 대체) → 다음 날 시가, 손절 = 눌림 최저 저가 — a732920 진입 설계 오류 수정, 일곱 번째 검정 Bonferroni 7 z 2.69 · 3,000일 | **기각**: A −0.038R vs C −0.231R, z 1.59(< 2.69), 전반 A +0.134R(< 0.15)·후반 A −0.212R < C — 종결 | docs/ma600_good_pullback.md |
| 10-09 | 2026-10-09_ma99_good_pullback | 같은 설계(600 스크립트 import, 선 길이만 99) | **판정 불가**: C nv 21 < 100(C 3,671건 중 88%가 위 매물 잔존). A −0.074R(nv 379) — 앞으로 쌓이는 건으로 | docs/ma99_good_pullback.md |
| 10-09 | 2026-10-09_ipo_decline_recovery_exploration | 상장(2018-07~) 후 −40% 하락 종목의 회복 패턴 서술·진입 시점(미리 vs 전환 신호) 비교 — 종목 해시로 탐색/확인 절반, 탐색 절반만 사용(확인군 미개봉) | **탐색(판정 없음)** — 실행(10-09): 탐색군 367 중 하락 280(회복 164·미회복 2·보류 114). 전환 신호 250봉 뒤 중앙값 (c) +61.5%·(b) +51.9%·(e) +39.2%·(d) +36.7%, (a) 표본 1. 정의 문제(미회복군 성립 안 함·(a) 미집계) 기록 | docs/ipo_decline_recovery_exploration.md |
| 10-09 | 2026-10-09_ipo_decline_recovery_exploration_v2 | 탐색 2차(정의 변경): 시작점 = 당시 최고 대비 −40% 첫날, 신호 발생마다·신호별 250봉 독립 포지션, (a) 재정의, 가짜(사후 저점 전)/진짜 비율, 회복 vs 아직 안 간 군 | **탐색(판정 없음)** — 실행(10-09): 당시 정보·발생마다 세면 (a)~(e) 250봉 뒤 중앙값 −15.3~−18.2%, 가짜 신호율(−20% 먼저) 56~61%, 전환 신호 56~61%가 사후 저점 전. 1차 +37~+62%는 사후 선택 효과 | docs/ipo_decline_recovery_exploration.md §3 |
| 10-09 | 2026-10-09_ipo_decline_recovery_exploration_v3 | 탐색 3차: 분할 매수(시간·가격) vs 1회 진입 vs 전환·유지 확인(20봉) 6방식, 손절 없음, 250·500봉 금액 가중 수익률·최대 평가손실·도달률 | **탐색(판정 없음)** — 실행(10-09): 250봉 뒤 중앙값 / 최대 평가손실 / +100% 도달 — C 가격 분할 −0.3% / −35.5% / 38.5%가 가장 나음, A −17.8% / −50.1% / 31.7%. 20봉 유지 확인은 가짜 신호율을 못 줄임(E 58.0%·F 59.0%) | docs/ipo_decline_recovery_exploration.md §4 |

**메모(옮겨 적을 때 애매했던 건)**
- 09-10 종가베팅 매도 타이밍: 결과 절이 없어 2026-10-09에 결과 JSON 기준으로 보충했다. 그때 원자료에서 OHLC=0 오염 1건을 찾았다 —
  판정(미달)은 같지만 오염을 빼면 재현 게이트가 실패하는 조건이라 "무효 가능"으로 표시한다(문서 결과 절).
- 09-13 급등일 갭: 기준은 통과했지만 사전등록이 "기록만, 조건 변경 없음"이라 채택 분류가 아니다.
- 09-01 재점화 종가/고가: 문서 표기 "판단 불가(임의 채택 안 함)" 그대로.
- 09-11 score 순위: 문서 표기 "무의미" — 방향 가설 없는 측정을 기각으로 분류했다.
- 09-14 두 측정·09-12 정체 조기청산: 문서가 스크립트 파일명을 직접 인용하지 않거나 자리표시자로 적었다(내용·docstring으로 연결).
| 10-26 | 2026-10-26_lowpoint_fast_reach_exploration | 저점 주봉 히트 → 양봉 주 다음 거래일 시가 진입 → 20거래일 안 +5% 도달 vs −10% 손실(−20% 터치 별도) — KR+US 기준율 + 신호 시점 특징 F1~F18 사분위별 도달률·손실률 기술 | **등록(미실행)** — 탐색(판정 없음), 상위 특징은 별도 확인군 사전등록 후에만 채택 | docs/lowpoint_fast_reach_exploration.md |
| 11-10 | 2026-11-10_lowpoint_after5_exit_rules | 저점 주봉 신호 → 다음 첫 시가 매수(갭 +5% 제외) → +5% 도달 건에서 매도 규칙 R1(절반+5%·나머지 본전/20일선)·R2(20일선)·R3(주봉 직전 저가)·R4(절반+5%·나머지 R3) vs R0(전량 +5%), 짝 차이 z ≥ 2.50(Bonferroni 4)·반분 양쪽 +·n ≥ 100 · KR | **기각(R1~R4 전부)**: Rk−R0 평균 −0.47~−1.24%p, z −3.86~−6.01, 반분 모두 음수, n 4,922 — 현행 전량 +5% 유지. 실행 코드는 워밍업(§1-구현 7) 커밋 전(daf9cdc) | docs/lowpoint_after5_exit_rules.md |
| 11-10 | 2026-11-10_lowpoint_system_expectancy_listing | H1(측정만) 저점 매매 시스템 전체 — +5% 전량 익절·−50% 같은 수량 물타기·평단에서 추가분 덜어내기·250거래일·매도비용 0.25% · H2 "상장 후 큰 상승 없음"(창 안 상장 & 기준일까지 최고 종가 < 상장 첫날 시가×2) 그룹에서 R1~R4 vs R0, z ≥ 2.50·반분·n ≥ 100(11-10 결과 본 뒤의 세분 — 통과해도 후보로만) · KR | **H1 측정만**: 매매 2,117, 건당 평균 +2.78%·중앙 +4.74%, 미청산 6.8%(평균 −31.8%), 물타기 2.9% · **H2 기각(R1~R4)**: 그룹 455건 평균 차이 −0.72~−2.74%p, z −1.40~−2.10, 반분 모두 음수 | docs/lowpoint_system_expectancy_listing.md |
| 11-10 | 2026-11-10_lowpoint_post_listing_turn | 탐색: A 창 안 상장(2년+ 이력) 종목의 상장 후 바닥 시점·깊이·바닥×1.5 전환·상장가 회복 / B 상장 1년 뒤 신호 & 상장가×2 미만 그룹의 R1~R4 vs R0·시스템 수익, 바닥 전/후(사후 분류) · KR | **탐색(판정 없음)**: A 285종목 — 바닥까지 중앙 29.1개월(64%가 24개월+), 깊이 중앙 −72.9%, 바닥×1.5 전환 58%, 상장가 회복 30% · B 그룹 117건 R1~R4 모두 R0보다 낮음(z −1.42~−3.10), 바닥 이후(사후, n 13)만 양수 | docs/lowpoint_post_listing_turn.md |
| 11-10 | 2026-11-10_lowpoint_listing_monthly_entry | 탐색: 창 안 상장 285종목 — 상장 12개월 뒤 월봉 종가 ≤ 상장가×0.5 후보 → 음봉 1개+ 뒤 첫 월봉 양봉 → 다음 달 시가 진입(종목당 1회), 250일 시스템 수익 / 바닥 달 vs 나머지 후보 달 특징 비교(사후) · KR | **탐색 완료(11-10 실행, 채택 없음)** — 진입 162건: +5% 도달 95.7%, 250일 안 최저 중앙값 −32.3%, 진입의 81%가 실제 바닥 이전. 바닥 달 후보 특징 = 긴 아래꼬리(+0.73)·깊은 하락·연속 음봉·낮은 RSI, 거래량 차이 없음(사후·확인군 필요). 시스템 평균 +2.78%(n=162, JSON 2.7830 확인 — H1과 둘째 자리 일치는 우연) | docs/lowpoint_listing_monthly_entry.md |
| 11-10 | 2026-11-10_lowpoint_portfolio_backtest | 측정만: 저점 주봉 신호 포트폴리오 — 동시 10종목·1차 5%·거래대금 순·+5% 익절·−50% 물타기·평단 덜어내기·보유 기한 없음·슬리피지 0.2%/매도 0.25%, 실질 2023-08~2026-11, 민감도 N 5/10/20 · KR · 상장폐지 누락 한계 | **측정 완료(11-10~11 실행)** — 동시 10종목 연복리 +4.4%·최대 낙폭 −17.6%(5종목 +5.4%/−14.7%, 20종목 +2.1%/−13.1%), 건당 승률 94~98%, 자리 묶임으로 신호 약 2,700~3,000건 놓침·현금 평균 60% 유휴. 코스닥 보유 −30.5%(기록용). 상장폐지 누락 한계 | docs/lowpoint_portfolio_backtest.md |
| 11-11 | 2026-11-11_lowpoint_portfolio_cash_reserve | 측정만: 저점 포트폴리오 물타기 몫 줄이기 — (N, 1차 f) = A 10·5%(기본 재현) / B 14·5% / C 20·5% / D 10·7.5% / E 10·10%, 나머지 규칙 11-10 그대로, 물타기 현금 부족 시 건너뜀 · KR · 상장폐지 누락 한계 | 등록(미실행) — 측정만 | docs/lowpoint_portfolio_cash_reserve.md |
| 11-11 | 2026-11-11_lowpoint_hold_100 | 측정만: 저점 주봉 신호 S100(+100% 또는 756거래일) vs S5(+5%) — 물타기·덜어내기 같음, 4,000일 데이터, 상장폐지 종목 포함(목록 KIND·시세 naver→FDR, 하한 미달 시 하드 실패), 연환산 = 손익 ÷ 투입금×연수 | 등록(미실행) — 1차 데이터 확인: FDR 목록 0행 → KIND 목록으로 변경(probe2) | docs/lowpoint_hold_100.md |
| 11-05 | 2026-11-05_jongga_surge_subset_adoption | 종가베팅 조합 A 중 당일 ret_t ≥ +15%(09-13 사전등록 문턱 그대로) 채택 확인 — 정제(CleanView) + 채택 기준(비용 차감 EV ≥ +0.5%·z ≥ 1.96·반분·n ≥ 100·대조군 대비 z ≥ 1.96). 계기: 포워드 29건 −0.93%(백테스트 대비 z −3.8), 실전 0건 | **등록(미실행)** | docs/jongga_surge_subset_adoption.md |
| 11-14 | 2026-11-14_lowpoint_ma50_turn | H1 측정만: 저점(1년 고점 −40%↓)·바닥 다지기(60봉 중 40봉+ 50선 아래) 뒤 50일선 첫 돌파 → 다음 날 시가, +30% 먼저 vs −15% 먼저(120일), 대조 = 같은 조건 돌파 전 날 · H2 탐색: 성공 vs 실패 특징 F1~F15(Bonferroni 15, 반분 같은 부호) · KR · 유니버스 naver 목록(KIND 차단 — 생존 편향) | **H1 측정만**: 돌파 진입 성공 31.5%·실패 59.2%(n 10,914) vs 돌파 전 33.8%·55.5%(n 14,155), 차 −2.2%p z −3.75 — 돌파가 더 낫지 않음. 돌파 = 바닥 뒤 중앙 23일·+24.8% · **H2 탐색**: 차이 표시 6개 — 거래량 배수·몸통·RSI 클수록, 바닥 후 12일 이하일수록 실패↑, 저점 높이기 클수록 성공↑(40%), 200선 아래 멀수록 약간↑ · 효과 작음(사분위 29~40%) | docs/lowpoint_ma50_turn.md |
| 11-23 | 2026-11-23_lowpoint_stir_filter | H1 판정: 저점 주봉 신호 매매(11-10 시스템 기대값 표본) 중 매수 직전 거래일에 "일봉 준비"(세력 꿈틀이 검색식, stir_screen) 통과 vs 미통과 — O1(주) 20거래일 안 +5% 익절 비율, O2 건당 수익, O3 묶임률(Bonferroni 3, z ≥ 2.39, 반분 같은 부호, 각 n ≥ 100) · KR · 유니버스 naver 목록(KIND 차단) | **판단 불가(표본 부족)** — 통과 32 / 미통과 1,925. 방향은 통과가 나쁨(O1 53% vs 68%, z −1.78 · O3 묶임 22% vs 6%, z −3.66) | docs/lowpoint_stir_filter.md |
| 11-15 | 2026-11-15_lowpoint_kosdaq_ma5_filter | H1 판정: 저점 주봉 신호 매매(11-10 시스템 기대값 표본 재사용) 중 매수 직전 코스닥 종가 > 5일선인 매매 vs 아닌 매매 — O1 시스템 수익률 Welch z, O2 묶임률(Bonferroni 2, z ≥ 2.24, 반분 같은 부호, n ≥ 100) · KR · 유니버스 naver 목록(KIND 차단) | **기각**: 위 n 1,430 +2.96% vs 아래 n 770 +2.63%, 차 +0.32%p z 0.64, 반분 부호 갈림(−0.38/+0.60) · 묶임률 6.2% vs 7.4% z 1.13 — 코스닥 5일선 필터는 저점 매매 성과를 가르지 못함 | docs/lowpoint_kosdaq_ma5_filter.md |
| 11-24 | 2026-11-24_lowpoint_entry_timing | H1 판정: 저점 주봉 신호(상장 1년+) 뒤 120거래일 안 첫 트리거 다음 날 시가 진입 5후보(A 저점 높이기+양봉 · B 다이버전스+양봉 · C 조용한 20일선 돌파 · D 5·20·60 역배열→정배열 · E 600일선 강돌파) vs 같은 신호 직후 진입 — 짝 비교 O1(주) 20거래일 안 +5%, O2 수익, O3 묶임(Bonferroni 5, z ≥ 2.58, 반분 같은 부호, 짝 n ≥ 100) · KR · 유니버스 naver 목록(KIND 차단) | **B 채택**(다이버전스+양봉: 20일 +5% 54.5%→70.1%, z 4.32, 반분 둘 다 +, n 288, 묶임 z 3.07) · A·C·D 기각(D는 수익 z −3.79·묶임 z −3.35 나쁜 쪽) · E 판단 불가(n 78) | docs/lowpoint_entry_timing.md |
| 11-24 | 2026-11-24_lowpoint_div_skip | H1 판정: 같은 신호 표본(1,433)에서 다이버전스+양봉 매매(B, 288) vs 그 자리가 120거래일 안에 안 나온 신호의 직후 매매(N) — O1(주) 20거래일 안 +5% 비율, O2 수익, O3 묶임(Bonferroni 3, z ≥ 2.39, 반분 같은 부호, 각 n ≥ 100) · KR | **차이 없음**: 20일 +5% B 70.1% vs N 69.8% (z 0.12), 수익 z −1.29, 묶임 z −0.15, 반분 엇갈림 — 나머지 신호를 건너뛸 근거 없음 | docs/lowpoint_div_skip.md |
| 11-24 | 2026-11-24_lowpoint_double_features | 탐색+H1 확인: 저점 주봉 신호(상장 1년+) 뒤 250거래일 안 고가 ≥ 매수가×2 — 신호 당시 특징 F1~F16 사분위 성공률을 발견 절반(종목 해시)에서 보고 최대 3개 선택 → 확인 절반에서 좋은/나쁜 사분위 z ≥ 2.39(Bonferroni 3)·두 시기 같은 방향·n ≥ 50 · 기록: 신호 뒤 4일 수익 사분위 · KR · 상장폐지 없음(생존 편향) | **확인 2개**(기준율 17.7%): 200일선 38%+ 아래 30.5% vs 20% 이내 9.1% (z 5.21) · 60일 범위 65%+ 30.7% vs 30% 미만 9.0% (z 5.06) · 3년 낙폭은 발견만 · 4일 수익 사분위 차이 없음 | docs/lowpoint_double_features.md |
| 11-24 | 2026-11-24_lowpoint_double_downside | 측정만: 1년 +100% 특징(200일선 38%+ 아래 · 60일 범위 65%+) 군별 하락 쪽 — 최대 낙폭·−30/−50% 비율·250일 뒤 수익·손실 비율·도달 전 −30% 선행 · KR · 상장폐지 없음 | **측정 완료**: 둘 다 해당 212건 — +100% 37.7% vs 전체 17.7%, 그러나 −50% 이하 찍음 21.2% vs 12.0%, 1년 뒤 −50% 이하 13.7% vs 6.5% · 1년 뒤 손실 비율은 비슷(51~55%) · (사전등록 밖) +100% 매도 규칙 평균 +27.9% vs +12.6% | docs/lowpoint_double_downside.md |
| 11-30 | 2026-11-30_leader_pullback_vs_peers | H1 판정: 주도 섹터(테마 바구니 점수 상위 5, 판 v5.406 정의) 대장(RS 1·2등) 20일선 근처 눌림 다음 날 시가 진입 vs 같은 (날, 섹터)의 H1a 2등주(RS 3~5등) · H1b 안 오른 종목(RS 상위 5 밖 · 20일 수익률 하위 1/3) — 묶음 비교 O1(주) 20거래일 수익률, O2 +10% 먼저(Bonferroni 2, z ≥ 2.24, 반분 같은 부호, 묶음 n ≥ 100) · KR · 바구니 구성은 지금 것(과거 소급) | **차이 없음(둘 다)**: H1a 대장 눌림 vs 2등주 20일 +0.91% vs +1.08%, z −0.14, 반분 엇갈림(n 265) · H1b vs 안 오른 종목 +0.95% vs +2.08%, z −0.96, 반분 엇갈림(n 267) · +10% 먼저 34~37% 비슷 · 세 군 20일 중앙 음수 | docs/leader_pullback_vs_sector_peers.md |
