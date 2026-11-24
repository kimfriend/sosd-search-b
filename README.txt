SOSD B 단일 배포본 — 이중 배열 인덱스 + 보간 탐색

현재 배포 범위
  검색 알고리즘은 B만 포함한다. A/C 및 추가 독립 검색 모드는 제거했다.
  B 구간 내부에서 사용하는 보간·지수 확장·이진·순차 탐색 보조 함수는 유지한다.
  std::lower_bound는 표본 인덱스 검색 및 정답 검증 기준으로 사용한다.
  기본 설정: stride=65536, index-search=binary, gallop=1, reuse=1.
  Dense 실측 프로필은 --stride 262144, Sparse 실측 프로필은 --stride 65536.
  파일명으로 검색 알고리즘을 자동 변경하지 않는다.

검색 실행 (프로젝트 루트, PowerShell)
  .\bin\sosd.exe --command search --data .\data\uniform_dense_200M_uint32 --key 42
  .\bin\sosd.exe --data .\data\uniform_sparse_200M_uint32 --key 18
  .\bin\sosd.exe --data .\data\uniform_sparse_200M_uint32 --key 123456 --stride 65536
  출력 JSON의 index: 존재하면 첫 번째 0-based 위치, 없으면 -1.
  --alg B는 이전 B 명령 호환용이며, --alg A/C/D/std는 거부한다.

파일 형식
  기본 SOSD: little endian uint64_t 개수 + 정렬된 uint32_t 키 배열.
  --format raw: 헤더 없는 정렬된 uint32_t 배열.
  빈 데이터, 중복, 범위 밖 키, uint32_t 최대값을 처리한다.
  전체 정렬 검사는 --command audit --data 파일경로.
  원본 전체를 새 배열로 복사하지 않고 Windows 읽기 전용 파일 매핑을 사용한다.

빌드 및 재현
  Windows x64 + Visual Studio C++ 도구 필요. 실행 파일은 정적 CRT로 빌드됨.
  .\scripts\build.ps1
  python .\scripts\test.py
  python .\scripts\benchmark.py --data-dir .\data
  python .\scripts\report.py
  python .\scripts\package.py
  데이터 생성에만 NumPy 필요: python -m pip install numpy==2.2.6
  .\scripts\generate_data.ps1 -Python python

현재 PC의 기존 데이터와 로컬 Python 사용
  ..\..\work\tools\python\python.exe .\scripts\benchmark.py --data-dir ..\..\work\data
  데이터 본체 약 1.6GB는 ZIP에 넣지 않음. 공식 생성기와 SHA256은 포함.

핵심 코드
  src/search.hpp: B의 표본 키/위치 인덱스, 중복 경계를 보존하는 구간 선택,
                  안전한 보간, 작은 구간 순차 탐색, 지수 확장/이진 폴백.
  src/main.cpp: Windows 매핑, 메모리 제한/측정, 단일 검색, 검증, 벤치마크.
  sosd::Search(data, count, config); build(); find(key).
  데이터는 정렬되어 있어야 하며 Search 객체보다 오래 유효해야 한다.
  build() 이전 find()는 오류. 큰 표본 인덱스는 128MiB 할당 전에 거부.

메모리와 시간
  모든 검색 워커에 448MiB hard Working Set 상한을 적용하고 활성화 여부를 확인.
  실제 Peak Working Set 및 Peak Private가 각각 512MiB 이하인지 검사한다.
  전체 파일 가상 매핑 약 763MiB를 512MiB로 제한한 방식은 아니다.
  교수님이 가상 주소 공간 자체를 제한한다면 별도 제한 크기 매핑 창 구현 필요.
  데이터 생성은 오프라인 단계이며 검색 프로세스 메모리 제한 대상에서 제외.
  prepare_ms는 공통 질의/검증 파일 읽기·결과 배열 할당·매핑·인덱스 구축 포함.
  total_ms = prepare_ms + search_ms. 프로세스 로더/종료·검증·별도 지연 패스 제외.
  검색 중 콘솔/CSV/정답 비교 없음. 결과 checksum으로 연산 제거를 방지.
  개별 지연 중앙값/P95는 batch 후 별도 패스이며 QPC 호출 비용을 포함한다.
  OS 캐시는 초기화하지 않았고 콜드 캐시라고 표시하지 않았다.

최종 확인 결과를 읽는 방법
  추가 수업 응용 실험도 results/index_experiment/에 보존했다.
  동적 배열형 구간 색인·배열 저장 BST를 시험했지만 확실한 개선이 확인되지 않아
  현재 검색 코드와 실행 파일은 기존 B를 유지한다. 실험 코드 자체는 별도 자료로 제공.
  REPORT.html: B 단일 배포 선택의 범위와 새 실행 파일 검증 결과.
  results/confirmation/: A/B/C를 이전과 다른 키로 재검증한 역사 기록.
    기존 알고리즘별 최상 설정을 고정해 132개 독립 프로세스로 실행.
    데이터별 1·100·10000·100000·1000000회. 10만 회는 각 10회, 나머지는 각 3회.
    B가 모든 조건에서 가장 빠르다는 결론은 나오지 않았다.
    Dense에서는 A, Sparse 1만 회 이상에서는 B가 가장 빨랐다.
    두 데이터셋에 같은 검색 수를 적용한 합산은 1만 회 이상에서 B가 가장 빨랐다.
    합산은 별도 프로세스 실측값의 회차별 합이며 새로운 통합 실행 시간은 아니다.
  results/b_only_runs.csv: A/C 제거 후 새 B 실행 파일의 추가 30회 실측.
  results/b_only_integrity.json: 기존 비교와 checksum 일치, 정확성/메모리 결과.
  사용자 선택에 따라 B로 단일화했으며 모든 입력 조건의 절대 최적이라고 주장하지 않는다.

출처
  https://github.com/learnedsystems/SOSD
  https://arxiv.org/abs/1911.13014
  https://arxiv.org/abs/2006.12804
  https://chronis.inf.ethz.ch/files/efficiently_searching_sorted_arrays.pdf
  공식 생성기의 GPL 라이선스는 scripts/THIRD_PARTY_SOSD_LICENSE.txt에 포함.
