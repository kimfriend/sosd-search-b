# SOSD Search B

정렬된 **uint32_t 2억 개**에서 숫자의 첫 번째 위치를 찾는 Windows C++ 검색 프로그램입니다. 원본 배열과 작은 표본 인덱스를 결합한 **B 방식**을 사용하며, 없으면 `-1`을 반환합니다.

표본 색인을 이진 탐색해 구간을 좁힌 다음 보간·지수 확장·이진/순차 탐색으로 정확한 위치를 찾습니다. 실행용 알고리즘은 B 하나입니다.

## 빠른 시작

Windows x64, Visual Studio C++ 도구, Python 3가 필요합니다. NumPy는 데이터 생성에만 사용합니다.

```powershell
.\scripts\build.ps1
python .\scripts\test.py
python -m pip install numpy==2.2.6
.\scripts\generate_data.ps1 -Python python
.\bin\sosd.exe --data .\data\uniform_sparse_200M_uint32 --key 18
```

출력 JSON의 `index`가 검색 결과입니다. 입력 형식은 `uint64_t 개수 + uint32_t 데이터 배열`이며 `--format raw`로 헤더 없는 정렬 배열도 읽습니다.

```powershell
python .\scripts\benchmark.py --data-dir .\data
python .\scripts\report.py
```

Release의 B ZIP과 실험 ZIP을 같은 폴더에 풀면 `sosd-search/experiments/index-layout`까지 함께 구성됩니다.

원본 데이터 약 **1.6GB**, 생성 질의, 빌드 산출물은 Git에서 제외했습니다. 공식 생성기와 데이터 SHA256은 포함합니다. 사전 빌드 실행 파일과 동일한 고정 질의는 GitHub Release의 ZIP에서 받을 수 있습니다.

## 결과와 제약

- 최종 B 실행 파일: 독립 프로세스 30회, 정답 비교 **14,561,946회**, 오답 0건.
- 최대 Working Set **448.004MiB**, 최대 Private **31.891MiB**.
- 모든 워커에 448MiB hard Working Set 상한을 적용하고 실제 사용량을 확인했습니다.
- 약 763MiB 파일의 **가상 매핑 주소 공간 자체**를 512MiB로 제한한 방식은 아닙니다.
- 준비 시간에는 파일 열기·매핑·표본 구축과 공통 질의/검증 파일 읽기 등을 포함합니다. 순위용 총시간은 준비+batch 검색입니다.
- OS 파일 캐시를 초기화하지 않았으며 콜드 캐시라고 표기하지 않았습니다.

B가 모든 조건에서 가장 빠르다는 결론은 아닙니다. 추가 비교에서 Dense는 A, Sparse의 1만 회 이상 검색은 B가 빨랐으며, 사용자 선택에 따라 B로 단일화했습니다. A/C 실행 코드는 포함하지 않고 비교 기록만 보존했습니다.

자세한 내용은 [결과 요약](docs/RESULTS.md), [원시 실측](results/b_only_runs.csv), [상세 사용법](README.txt)을 참고하세요. HTML 보고서는 다운로드 후 브라우저에서 열 수 있습니다.

## 수업 범위의 자료구조 응용 실험

[experiments/index-layout](experiments/index-layout)에는 동적 배열형 구간 색인과 배열·재귀로 구성한 이진 탐색 트리 응용을 별도로 보관했습니다. 총 **324회** 실측, 정답 비교 **128,716,290회**에서 오류가 없었지만, 실행 편차를 고려한 확실한 개선을 확인하지 못해 기본 B를 유지했습니다.

검색 코드는 Array, Dynamic Array, Pointers, Templates, Recursion, Trees 등 수업 범위와 그 응용을 사용합니다. 외부 검색 라이브러리나 Learned Index는 사용하지 않습니다.

[B 탐색 개선 설계](experiments/search-design)는 표본을 재사용하는 보간 보정과 배열 기반 압축 탐색을 다룹니다. 원본 2억 개 데이터의 구간별 개수 및 인접 차이 분석 JSON과 재실행 스크립트를 함께 제공합니다. 새 탐색 후보의 성능 측정은 아직 진행 전입니다.

## 파일 구성

| 경로 | 내용 |
|---|---|
| `src/` | 최종 B C++ 구현 |
| `scripts/` | 빌드, 데이터 생성, 테스트, 벤치마크, 보고서 생성 |
| `results/` | 실제 측정 CSV 및 정확성·메모리 검증 기록 |
| `experiments/index-layout/` | B 응용 실험 코드와 결과 |
| `experiments/original-comparison/` | 초기 A/B/C 원시 실측, 정확성 기록과 보고서 |
| `experiments/search-design/` | 보간·압축 설계, 원본 데이터 분석과 재현 스크립트 |
| `docs/RESULTS.md` | GitHub에서 읽는 결과 요약 |
| `REPORT.html` | 최종 B 상세 보고서 |

이 저장소의 CSV는 실제 실행 결과입니다. 새 환경의 결과와 구분하려면 기존 결과를 복사한 뒤 재실행하세요. 정확히 같은 고정 검증 키를 쓰려면 Release ZIP의 `workloads`를 함께 사용하세요.

## 참고 자료

- [SOSD 공식 저장소](https://github.com/learnedsystems/SOSD)
- [SOSD: A Benchmark for Learned Indexes](https://arxiv.org/abs/1911.13014)
- [Benchmarking Learned Indexes](https://arxiv.org/abs/2006.12804)
- [Efficiently Searching In-Memory Sorted Arrays](https://chronis.inf.ethz.ch/files/efficiently_searching_sorted_arrays.pdf)
- [Array Layouts for Comparison-Based Searching](https://arxiv.org/abs/1509.05053)

공식 데이터 생성기의 원래 GPL 라이선스는 [해당 파일](scripts/THIRD_PARTY_SOSD_LICENSE.txt)에 보존했습니다. 프로젝트 전체에 별도 라이선스를 새로 지정하지 않았습니다.
