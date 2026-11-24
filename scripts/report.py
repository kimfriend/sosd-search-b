"""Render B-only release verification from saved measured results."""
import csv
import hashlib
import html
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
R=ROOT/'results'


def load(name): return json.loads((R/name).read_text(encoding='utf-8-sig'))
def csvread(name):
    with (R/name).open(encoding='utf-8-sig',newline='') as f: return list(csv.DictReader(f))
def table(head,rows):
    return '<table><tr>'+''.join('<th>'+html.escape(str(x))+'</th>' for x in head)+'</tr>'+''.join('<tr>'+''.join('<td>'+html.escape(str(x))+'</td>' for x in row)+'</tr>' for row in rows)+'</table>'


def main():
    b=load('b_only_integrity.json'); c=load('confirmation/verdict.json'); tests=load('tests.json')
    proto=load('b_only_protocol.json')
    assert b['errors']==0 and b['reference_checksums_agree'] and tests['only_B_selectable']
    assert hashlib.sha256((ROOT/'bin'/'sosd.exe').read_bytes()).hexdigest()==proto['binary_sha256']
    records=csvread('b_only_summary.csv')
    old=csvread('confirmation/summary.csv')
    label=lambda d:'Dense' if '_dense_' in d else 'Sparse'
    doc='<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>SOSD B 단일 배포본</title><style>body{font:15px/1.7 system-ui;max-width:1200px;margin:32px auto;padding:0 20px;color:#162632}table{border-collapse:collapse;width:100%;margin:18px 0}th,td{border:1px solid #d8e0e5;padding:8px;text-align:right;overflow-wrap:anywhere}th{background:#edf5f8}td:first-child{text-align:left}code{overflow-wrap:anywhere}h2{margin-top:34px}.note{padding:16px;background:#edf5f8;border-left:4px solid #0e7490}</style><h1>SOSD B 단일 배포본</h1>'
    doc+='<p class="note">사용자 최종 선택에 따라 검색 구현을 B로 단일화했다. 현재 실행 파일에는 A/C 및 별도 독립 탐색 모드가 없다. B 구간 내부의 보간·지수 확장·이진·순차 탐색은 B를 구성하는 보조 연산으로 유지했다.</p>'
    doc+='<h2>B가 모든 조건에서 가장 빠른가?</h2><p>추가 검증 결과는 그렇지 않다. Dense는 A가, Sparse의 1만 회 이상 검색은 B가 가장 빨랐다. 두 데이터셋에 같은 횟수의 많은 검색을 적용하는 합산 기준에서는 B가 가장 빨랐다. B 단일화는 이러한 장단점을 확인한 뒤 사용자가 선택한 배포 구성이다. 교수님의 평가 데이터 비중 및 검색 횟수가 별도로 제공된 것은 아니다.</p>'
    doc+='<p>아래는 A/C를 제거하기 전에 같은 version 2 Release 바이너리에서 새 seed 880301로 수행한 비교다. 후보 설정은 이전 실험에서 고정했다. 10만 회 조건은 각각 10회 반복이며 수치는 총시간 중앙값이다.</p>'
    doc+=table(['데이터','A(ms)','B(ms)','C(ms)','관측 최저'],[[label(d),*[f"{float(next(x for x in old if x['dataset']==d and x['queries']=='100000' and x['algorithm']==a)['total_ms_median']):.3f}" for a in ('A','B','C')],next(w['winner'] for w in c['winners'] if w['dataset']==d and w['queries']==100000)] for d in sorted({x['dataset'] for x in old})])
    doc+='<p>추가 비교: 독립 프로세스 132회, 정답 비교 '+f"{c['checked']:,}"+'회에서 오답 0건. 개선 B의 100만 회 검색도 두 데이터셋에서 각각 3회 확인했다. <a href="results/confirmation/REPORT.html">조건별 비교 및 합산 분석</a> · <a href="results/confirmation/runs.csv">실측 원본</a></p>'
    doc+='<h2>A/C 제거 후 새 B 실행 파일 검증</h2><p>검색 라이브러리에서 알고리즘 선택 분기를 제거하고 표본 인덱스와 구간 내부 탐색만 남겼다. 기본 stride는 65,536이고 지수 확장 옵션은 활성화했다. 아래 재측정에는 Dense 262,144·Sparse 65,536 프로필을 사용했다. 같은 확인용 키 및 검증 집합으로 새 version 3 바이너리를 각 조건에서 3회 실행했다. 위 비교 결과와 다른 빌드/별도 실행의 결과이므로 두 표의 시간 차이를 곧바로 개선율로 해석하지 않는다.</p>'
    doc+=table(['데이터','검색 수','준비 중앙값(ms)','검색 중앙값(ms)','총시간 중앙값(ms)','총시간 최소~최대(ms)'],[[label(x['dataset']),f"{int(x['queries']):,}",f"{float(x['prepare_ms_median']):.3f}",f"{float(x['search_ms_median']):.3f}",f"{float(x['total_ms_median']):.3f}",f"{float(x['total_ms_min']):.3f} ~ {float(x['total_ms_max']):.3f}"] for x in records])
    doc+=f'<p>새 B 실행 파일: {b["processes"]}개 독립 프로세스, 정답 비교 {b["checked"]:,}회에서 오답 0건. 이전 A/B/C 확인 결과의 같은 질의 checksum과 모두 일치했다. 최대 Peak Working Set {b["max_peak_working_set_mib"]:.3f}MiB, 최대 Peak Private {b["max_peak_private_mib"]:.3f}MiB. 자체 차등 검사 {tests["comparisons"]:,}회와 파일/한글 경로/빈 입력/선택기 거부 등 통합 비교 {tests["integration_comparisons"]:,}회를 통과했다.</p>'
    doc+='<h2>제약과 측정 범위</h2><p>Windows x64, C++17, MSVC /O2 Release, 단일 검색 스레드. Dense·Sparse는 공식 생성기의 각 200,000,000개 uint32_t이며 전체 복사를 하지 않는다. 중복은 첫 번째 위치, 없으면 -1. 워커 Working Set에는 448MiB hard 상한을 적용하고 실제 Working Set·Private가 각각 512MiB 이내인지 확인했다. 약 763MiB 파일 가상 주소 공간 자체의 512MiB 제한을 만족한 것은 아니다. 오프라인 NumPy 데이터 생성은 검색 메모리 평가 외 단계다.</p>'
    doc+='<p>준비 시간에는 공통 질의/검증 파일 읽기·결과 배열 할당·매핑·표본 구축이 포함된다. 총시간은 준비+batch 검색이며 콘솔/CSV/정답 비교는 시간 측정 이후 수행한다. 개별 지연은 별도 패스다. OS 파일 캐시는 초기화하지 않았고 콜드 캐시라고 표시하지 않는다. CPU 주파수와 백그라운드 작업을 고정하지 않았으므로 반복 분포도 함께 제시했다. 작은 차이는 확정적 우위로 해석하지 않는다.</p>'
    if (R/'index_experiment/focused_verdict.json').exists():
        extended=load('index_experiment/focused_verdict.json')
        doc+='<h2>수업 범위 자료구조의 응용을 결합한 추가 실험</h2><p>동적 배열로 만든 표본 구간 색인과, 배열·재귀로 구성한 균형 이진 탐색 트리를 시험했다. 원본 전체를 복사하지 않고 작은 표본 색인만 확장했다. 본 평가 및 새 키 재확인을 포함한 총 324회 실측에서 정확성과 실제 메모리 제한을 통과했다. 구간 색인 재확인 중앙값은 Dense 약 2.4%, Sparse 약 1.6% 감소했지만, 실행 편차를 고려한 참고 구간에는 0이 포함되어 확실한 개선으로 판단하지 않았다. 트리도 뚜렷한 이득이 없어 <strong>현재 B 검색 코드는 변경하지 않았다.</strong></p>'
        doc+=table(['데이터','응용 후보','재확인 총시간 개선율','참고 95% 구간'],[[label(x['dataset']),'구간 색인' if x['variant']=='B_radix' else '표본 보간 탐색',f"{x['gain_pct']:.2f}%",f"{x['bootstrap_95pct_interval'][0]:.2f}% ~ {x['bootstrap_95pct_interval'][1]:.2f}%"] for x in extended['decisions']])
        doc+='<p>재확인은 10만 회 검색을 각 후보 24회씩 독립 프로세스로 실행했다. 해석의 한계와 구체적인 기준은 <a href="results/index_experiment/protocol.json">실험 규격</a> 및 <a href="results/index_experiment/focused_summary.csv">평균·중앙값·최소·최대</a>에 보존했다. 실험용 응용 구현은 별도 자료로 제공하며, 현재 배포 실행 파일에는 추가하지 않았다.</p>'
    doc+='<h2>실제 검색 실행 확인</h2><p>배포 경로에서 실행: Dense 키 42 → index 0, Sparse 키 18 → index 0, Sparse 키 0 → index -1. <a href="results/release_smoke.json">실제 출력 기록</a>.</p>'
    doc+='<h2>파일과 재현</h2><p><a href="README.txt">실행/빌드 안내</a> · <a href="src/search.hpp">B 검색 코드</a> · <a href="results/b_only_runs.csv">B 새 빌드 실측</a> · <a href="results/b_only_summary.csv">평균·중앙값·최소·최대</a> · <a href="results/b_only_protocol.json">실행 설정</a></p><p>ZIP에는 B 실행 파일·소스·스크립트·확정 질의·검증 기록을 넣고 원본 데이터 1.6GB는 제외했다. 공식 생성기와 데이터 SHA256을 포함했다. 과거 세 알고리즘 프로젝트는 작업 폴더의 archive에 보관하며 현재 실행 경로와 배포 ZIP에 넣지 않았다.</p></html>'
    (ROOT/'REPORT.html').write_text(doc,encoding='utf-8')
    print('Generated B-only release report')


if __name__=='__main__': main()
