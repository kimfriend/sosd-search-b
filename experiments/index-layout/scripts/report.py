import csv
from collections import defaultdict
import hashlib
import html
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
NAMES={'B_current':'기존 B','B_radix':'B + 배열형 구간 색인','B_tree':'B + 배열 저장 BST','B_interpolation':'B 표본 보간 탐색'}
def load(name): return json.loads((ROOT/name).read_text(encoding='utf-8-sig'))
def read(name):
    with (ROOT/name).open(encoding='utf-8-sig',newline='') as f: return list(csv.DictReader(f))
def table(headers,rows):
    return '<table><tr>'+''.join('<th>'+html.escape(str(x))+'</th>' for x in headers)+'</tr>'+''.join('<tr>'+''.join('<td>'+html.escape(str(x))+'</td>' for x in row)+'</tr>' for row in rows)+'</table>'
def label(ds): return 'Dense' if '_dense_' in ds else 'Sparse'


def main():
    initial=load('verdict.json'); focus=load('focused_verdict.json'); tests=load('tests.json'); protocol=load('protocol.json')
    all_rows=[]
    for file,count in [('tuning_runs.csv',36),('final_runs.csv',144),('focused_runs.csv',144)]:
        rows=read(file); assert len(rows)==count
        checksums=defaultdict(set)
        for r in rows:
            assert int(r['errors'])==0 and r['memory_ok'].lower()=='true'
            assert float(r['peak_working_set_bytes'])+float(r['peak_private_bytes'])<=512*2**20
            checksums[(r['dataset'],r['queries'])].add(r['checksum'])
        assert all(len(x)==1 for x in checksums.values())
        all_rows.extend(rows)
    assert hashlib.sha256((ROOT/'baseline/bin/sosd.exe').read_bytes()).hexdigest()==protocol['binary_sha256']['current']
    assert hashlib.sha256((ROOT/'bin/sosd.exe').read_bytes()).hexdigest()==protocol['binary_sha256']['experimental']
    integrity=dict(processes=len(all_rows),checked=sum(int(r['checked']) for r in all_rows),errors=0,checksums_agree=True,
        peak_working_set_mib=max(int(r['peak_working_set_bytes']) for r in all_rows)/2**20,
        peak_private_mib=max(int(r['peak_private_bytes']) for r in all_rows)/2**20,
        conservative_memory_mib=max(int(r['conservative_memory_bytes']) for r in all_rows)/2**20,
        production_action='Keep the original B; no tested candidate met the predeclared adoption criterion')
    (ROOT/'integrity.json').write_text(json.dumps(integrity,indent=2),encoding='utf-8')
    doc='<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>B 자료구조 응용 실측</title><style>body{font:15px/1.7 system-ui;max-width:1250px;margin:32px auto;padding:0 20px;color:#182a36}table{border-collapse:collapse;width:100%;margin:16px 0;font-size:13px}th,td{border:1px solid #d6e0e6;padding:8px;text-align:right;overflow-wrap:anywhere}th{background:#eef6f8}td:first-child{text-align:left}h2{margin-top:36px}.note{background:#edf5f8;padding:16px;border-left:4px solid #0e7490}</style><h1>B 자료구조 응용 및 제약 검증</h1>'
    doc+='<p class="note">동적 배열·포인터·재귀·트리 등 수업 범위의 응용으로 B를 확장했다. 원본 2억 개 전체에 새 구조를 만들지 않고 작은 표본 색인만 바꿨다. 정확성과 512MiB 실제 메모리 검사는 통과했으나, 최종 재확인에서 성능 이득이 작고 변동 구간이 0을 포함했다. <strong>기존 B 배포본은 유지한다.</strong> 실험 코드와 결과는 별도 제공한다.</p>'
    doc+='<h2>수업에서 배운 자료구조를 어떻게 사용했나</h2>'
    doc+=table(['후보','배운 자료구조','적용','추가 메모리'],[
        ['기존 B','동적 배열','정렬된 표본 key/position 배열에서 이진 탐색','기준'],
        ['B + 구간 색인','Array / Dynamic Array','값의 일부 비트로 표본 배열의 작은 검색 구간을 바로 선택','Dense 262,148B / Sparse 1,028B'],
        ['B + BST','Trees / Array / Recursion','표본을 중위 순서로 균형 BST 구성, 배열에서 자식 2i / 2i+1로 탐색','기존 표본 저장 공간 대비 8B'],
        ['B 표본 보간','Array / Templates','새 구조 없이 표본 배열의 위치를 예측해 탐색','추가 표 없음']])
    doc+='<p>구간 색인은 원본 배열 위치가 아닌 <strong>표본 배열의 범위</strong>를 가리킨다. BST도 표본에만 적용하며, 표본 배열을 이중으로 보관하지 않는다. 두 방식 모두 구간을 찾은 뒤 기존 B의 구간 내부 보간/지수 확장/이진 폴백을 사용한다. Learned Index나 외부 검색 라이브러리는 사용하지 않았다.</p>'
    doc+='<h2>새 검색 키로 후보별 24회 재확인</h2><p>10만 회 검색의 준비+검색 총시간 중앙값. 최초 tuning(seed 194801)과 본 평가(seed 194809) 이후 다른 seed 194831로 추가 확인했다. 구간 색인 비트 수는 tuning에서 Dense 16비트, Sparse 8비트로 선정하고 고정했다. 새 결과를 보고 다시 변경하지 않았다.</p>'
    rs=read('focused_summary.csv')
    doc+=table(['데이터','후보','준비(ms)','검색(ms)','총시간 중앙값(ms)','총시간 최소~최대(ms)'],[[label(r['dataset']),NAMES.get(r['variant'],r['variant']),f"{float(r['prepare_ms_median']):.3f}",f"{float(r['search_ms_median']):.3f}",f"{float(r['total_ms_median']):.3f}",f"{float(r['total_ms_min']):.3f} ~ {float(r['total_ms_max']):.3f}"] for r in rs])
    doc+=table(['데이터','후보','관측 중앙값 개선율','참고 95% 재표본 구간','배포 판단'],[[label(r['dataset']),NAMES[r['variant']],f"{r['gain_pct']:.2f}%",f"{r['bootstrap_95pct_interval'][0]:.2f}% ~ {r['bootstrap_95pct_interval'][1]:.2f}%",'확정 기준 미충족'] for r in focus['decisions']])
    doc+='<p>개선율은 (기존 중앙값−후보 중앙값)/기존 중앙값×100. 구간은 독립 재표본 bootstrap 4,000회의 참고 백분위 구간으로, 프로세스 실행 편차와 파일 캐시의 시간적 상관을 완벽히 모델링하는 값은 아니다. 배포 채택 기준은 측정 전에 10만 회 총시간 중앙값 3% 이상 감소 및 구간 하한 &gt; 0으로 정했다. 이 기준은 교수님의 채점 기준이 아니라 이번 변경의 보수적인 판단 기준이다. 작은 관측 개선을 개선 없음으로 단정하지도, 확실한 우위로 주장하지도 않는다.</p>'
    doc+='<h2>첫 본 평가: 다른 검색 횟수와 트리 후보</h2><p>각 데이터에 1·100·10,000·100,000·1,000,000회 검색을 수행했다. 10만 회는 후보별 12회, 다른 조건은 각 3회다. 표는 총시간 중앙값이며 괄호는 메모리 사용량이 아닌 검색 횟수다.</p>'
    final=read('final_summary.csv')
    grouped=defaultdict(dict)
    for r in final: grouped[(r['dataset'],int(r['queries']))][r['variant']]=float(r['total_ms_median'])
    doc+=table(['데이터','검색 수','기존 B(ms)','구간 색인(ms)','BST(ms)'],[[label(ds),f'{q:,}',*[f'{vals[v]:.3f}' for v in ('B_current','B_radix','B_tree')]] for (ds,q),vals in sorted(grouped.items())])
    doc+='<p>BST는 표본 크기가 작은 이 환경에서 안정적인 이득을 보이지 않았다. 표본은 약 6KiB(Dense)·24KiB(Sparse)이므로 이미 작은 구조이며, 표본 찾기를 바꿔도 원본 구간 접근은 계속 필요하다. 원본 데이터 접근과 페이지 폴트는 공통으로 남으므로, 표본 색인만의 개선이 전체 시간으로 그대로 이어지지는 않는 것으로 해석한다.</p>'
    doc+='<h2>메모리·정확성 및 기타 제약</h2>'
    doc+=f'<p>실제 벤치마크 <strong>{integrity["processes"]}개 독립 프로세스</strong>, 정답 비교 <strong>{integrity["checked"]:,}회</strong>에서 오답 0건이며 같은 키 집합의 checksum도 일치했다. 반복 검증 키가 포함된 비교 횟수다. 별도 자체 차등 검사 {tests["comparisons"]:,}회와 통합 검사 {tests["integration_comparisons"]:,}회를 통과했다. 중복은 첫 번째 위치, 없는 키는 -1을 반환한다.</p>'
    doc+=f'<p>전체 실측 최대 Peak Working Set <strong>{integrity["peak_working_set_mib"]:.3f}MiB</strong>, 최대 Peak Private <strong>{integrity["peak_private_mib"]:.3f}MiB</strong>. 두 값을 보수적으로 합산한 동일 행 최대값도 <strong>{integrity["conservative_memory_mib"]:.3f}MiB</strong>로 512MiB 이내다. 모든 워커에 448MiB hard Working Set 상한을 설정하고 활성화를 확인했다. 이 합산에는 일부 중복 집계가 있으므로 별도의 엄밀한 총메모리 지표로 간주하지 않는다.</p>'
    doc+='<p>원본 파일은 각 800,000,008바이트(8바이트 개수+uint32_t 2억 개). 원본을 힙 배열로 복사하지 않고 읽기 전용 매핑한다. 약 763MiB 가상 주소 공간 자체를 512MiB로 제한한 실험은 아니다. OS 공용 파일 캐시와 오프라인 데이터 생성은 프로세스 실제 메모리와 구분된다. 교수님 규격이 가상 주소 공간까지 512MiB로 제한한다면 기존 B부터 제한 크기 매핑 창으로 다시 설계해야 한다.</p>'
    doc+='<p>동일 PC·MSVC C++17 Release /O2 /MT·단일 검색 스레드. 같은 키와 순서를 사용하며 후보별 독립 프로세스를 실행했다. 같은 회차의 후보 순서를 순환/교차해 각 후보가 먼저 실행되는 횟수를 균등하게 맞췄다. OS 캐시를 실제 초기화하지 않았으므로 콜드 캐시라고 표기하지 않는다. CPU 주파수와 백그라운드 작업을 고정하지 않아 반복 분포를 함께 보존한다.</p>'
    doc+='<p>준비 시간에는 공통 질의/검증 파일 읽기, 결과 및 지연 배열 할당, 파일 열기·매핑, 실제 인덱스 구축을 포함한다. 검색 중 콘솔·CSV·정답 검증은 없고 checksum을 계산한다. 검증과 개별 지연 중앙값/P95는 별도 패스로 총시간에 넣지 않는다. 개별 지연은 QPC 호출 비용과 분해능 영향을 포함한다. 원래 B와 확장 후보는 같은 컴파일 조건의 별도 실행 파일이며, 변화는 자료구조만의 순수 비용 분리라기보다 실제 프로그램 전체 비용 비교다.</p>'
    doc+='<h2>다른 후보를 무작정 붙이지 않은 이유</h2><p>예를 들어 전체 2억 개를 key·position 각 4바이트인 메모리 해시 테이블에 복사하면 항목 자체만 약 1,526MiB이고 관리 공간은 별도다. 따라서 이번에는 작은 표본만 재구성했다. 반복 키가 많은 서비스에서는 제한된 결과 캐시도 검토할 수 있지만, 이번 무작위 검색 결과만으로 그 효과를 주장하지 않는다. 수업 범위에서 응용이 가능하더라도 메모리와 구축 비용을 함께 평가해야 한다.</p>'
    doc+='<h2>재현과 원시 자료</h2><p><a href="README.txt">설명 및 실행법</a> · <a href="protocol.json">실험 규격</a> · <a href="tuning_runs.csv">tuning 36회</a> · <a href="final_runs.csv">본 평가 144회</a> · <a href="focused_runs.csv">재확인 144회</a> · <a href="focused_summary.csv">최종 통계</a> · <a href="src/search.hpp">결합 후보 코드</a></p><p>기존 B 실행 파일과 소스는 baseline에 보존하고 실험용 실행 파일은 bin에 분리했다. 입력 데이터 본체는 포함하지 않으며 데이터 SHA256은 datasets.json에 기록했다. 모든 수치는 실제 실행 결과이며, 측정하지 않은 자료구조의 속도는 수치로 추정하지 않았다.</p>'
    doc+='<h2>참고 자료</h2><p>배열에 저장하는 트리 배치의 아이디어는 <a href="https://arxiv.org/abs/1509.05053">Array Layouts for Comparison-Based Searching</a> 및 <a href="https://github.com/patmorin/arraylayout">저자 구현</a>을 참고했다. 구간 축소 아이디어는 <a href="https://github.com/learnedsystems/SOSD/blob/master/competitors/radix_binary_search.h">SOSD Radix Binary Search</a>를 참고하되 B의 작은 표본 배열에 적용하도록 독립 구현했다.</p></html>'
    (ROOT/'REPORT.html').write_text(doc,encoding='utf-8')
    print(json.dumps(integrity))


if __name__=='__main__': main()
