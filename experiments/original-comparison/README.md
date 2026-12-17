# 초기 A/B/C 비교 기록

B 단일화를 결정하기 전에 실행한 초기 실측 자료입니다. 원래 배포의 [HTML 보고서](REPORT.html), 원시 CSV, 설정과 검증 기록을 보존했습니다. 보고서를 내려받아 열 때는 이 폴더 구조를 유지하면 CSV 링크도 열 수 있습니다.

| 항목 | 기록 |
|---|---|
| 파라미터 탐색 | [기본 탐색](results/tuning.csv), [구간 내부 설정](results/tuning_inner.csv), [추가 최적화](results/improvement_tuning.csv) |
| 최종 평가 및 개선 전후 | [최종 원시 결과](results/final.csv), [개선 전후 원시 결과](results/before_after.csv), [비교](results/comparison.csv), [개선율](results/improvement.csv) |
| 결과 요약 및 선택 | [통계](results/summary.csv), [조건별 추천](results/recommendations.csv), [정확성 및 메모리](results/integrity.json), [측정 이력](results/measurement_notes.json) |
| 별도 검색 키로 재검증 | [확인 실험](../../results/confirmation/summary.csv), [판정](../../results/confirmation/verdict.json) |

초기 실험은 A/B/C, 순수 이진 탐색, Dense 직접 위치 계산 대조군을 포함합니다. 최종 실행 코드와 검증 절차는 [프로젝트 README](../../README.md)에서 확인할 수 있습니다. 데이터 파일 경로는 저장소 기준 상대 경로로 기록했습니다.
