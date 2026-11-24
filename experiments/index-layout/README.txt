B의 자료구조 결합 실험 — 수업 범위의 응용

결론
  배열형 구간 색인과 배열에 저장한 균형 이진 탐색 트리를 실제 구현·컴파일했다.
  두 구조 모두 정확성과 512MiB 실제 메모리 검사를 통과했다.
  다만 새 키로 24회씩 확인했을 때 성능 차이가 작고 변동 구간이 0을 포함하여,
  현재 기본 B를 대체할 만큼 개선이 확정되지는 않았다. 기존 B 배포본은 유지한다.

수업 범위와 구현의 대응
  Array / Dynamic Array: 원본 읽기 전용 배열, 표본 배열, 구간 색인 배열, 트리 노드 배열.
  Pointers: 원본 매핑 배열 접근. 원본 전체를 힙 배열로 복사하지 않는다.
  Recursion: 표본의 중위 순서로 균형 이진 탐색 트리를 구성한다.
  Trees: 왼쪽은 작고 오른쪽은 큰 표본을 저장한 정적 이진 탐색 트리.
  Templates: 공통 lower_bound 및 구간 내부 탐색의 접근자.
  String / Sets / Trees: 명령행 옵션 처리. 검색 핵심에는 복잡한 외부 인덱스가 없다.

후보
  B_current: 사용자가 받은 B 그대로. 표본 배열을 이진 탐색한다.
  B_radix: 표본 배열 앞에 값 구간 -> 표본 범위 표를 붙인다.
           원본 전체가 아니라 작은 표본 배열만 분류한다.
           Dense는 16비트 표(262,148바이트 추가), Sparse는 8비트 표(1,028바이트 추가)가
           별도의 tuning 키에서 선택되었다. 파일명으로 검색 동작을 바꾸지 않는다.
  B_tree: 표본들을 배열의 1번 루트, 2*i/2*i+1 자식 형태의 균형 BST로 저장한다.
          표본을 이중 보관하지 않으므로 기존 표본 배열 대비 약 8바이트만 추가된다.
  B_interpolation: 추가 구조 없이 기존 B의 표본 배열 자체를 보간 탐색하는 대조군.

파일
  REPORT.html              한국어 결과·제약·채택 판단
  tuning_runs.csv          tuning seed 194801, 36개 프로세스
  final_runs.csv           평가 seed 194809, 144개 프로세스
  focused_runs.csv         재확인 seed 194831, 144개 프로세스
  *_summary.csv            평균/중앙값/최소/최대/인덱스 및 실제 메모리
  verdict.json / focused_verdict.json
  src/ + bin/sosd.exe      결합 후보 구현·실행 파일 (검색 알고리즘은 B)
  baseline/                비교에 사용한 기존 B 소스·실행 파일
  workloads/               고정 질의와 std::lower_bound 기준 결과

재현 (Windows, Visual Studio C++, Python 3.12 사용)
  .\scripts\build.ps1
  .\baseline\scripts\build.ps1
  python .\scripts\test.py
  python .\scripts\experiment.py --data-dir ..\..\work\data
  python .\scripts\focus.py --data-dir ..\..\work\data
  python .\scripts\report.py
  .\bin\sosd.exe --data ..\..\work\data\uniform_sparse_200M_uint32 --key 18 --index-search radix --radix-bits 8
  .\bin\sosd.exe --data ..\..\work\data\uniform_sparse_200M_uint32 --key 18 --index-search eytzinger
  소스의 eytzinger 명칭은 완전 이진 트리의 배열 배치 방법을 가리킨다.
  별도 Learned Index나 외부 검색 라이브러리는 사용하지 않는다.
  이 실행 파일은 실험용이며 기본 배포본과 구분된다.

공통 제약
  원본은 Dense/Sparse 각 200,000,000개의 정렬 uint32_t. 첫 번째 위치/없으면 -1.
  동일 Release /O2 및 단일 검색 스레드. 독립 프로세스, 같은 키와 검색 순서.
  인덱스 구축과 검색 비용을 모두 포함하며, tuning과 평가 키를 분리했다.
  10만 회 본 평가는 각 12회, 재확인은 각 24회. 나머지 질의 수는 각 3회.
  같은 데이터/검색 수/회차 내 알고리즘 실행 순서를 균등하게 교차했다.
  실행 워커에 448MiB hard Working Set 상한을 설정했다.
  실제 Peak Working Set, Peak Private, 두 값을 보수적으로 합산한 값도 512MiB 이하 확인.
  원본의 약 763MiB 가상 매핑 주소 공간을 512MiB로 제한한 실험은 아니다.
  OS 공용 파일 캐시 및 오프라인 데이터 생성은 프로세스 메모리와 구분한다.
  OS 캐시를 초기화하지 않았고 콜드 캐시로 표시하지 않았다.
  검색 중 검증·콘솔·CSV 기록은 없으며, 결과 checksum과 사후 차등 검사 사용.
  개별 지연은 batch 이후 별도 패스다. 총시간 순위는 준비+batch 검색이다.
  CPU 주파수/백그라운드 작업을 완전히 통제하지 않아 작은 차이는 보수적으로 해석한다.
  채택 판단은 10만 회 총시간 중앙값 3% 이상 감소 + 참고 bootstrap 구간 하한 > 0.
  이는 배포 판단용 기준이며 교수님의 별도 채점 기준을 의미하지 않는다.

참고 아이디어 (독립 구현)
  Array Layouts for Comparison-Based Searching: https://arxiv.org/abs/1509.05053
  저자 구현: https://github.com/patmorin/arraylayout
  SOSD Radix Binary Search: https://github.com/learnedsystems/SOSD/blob/master/competitors/radix_binary_search.h
