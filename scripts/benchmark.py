"""B-only benchmark; uses the same frozen confirmation keys when supplied."""
import argparse
from collections import defaultdict
import csv
import hashlib
import json
from pathlib import Path
import random
import statistics
import subprocess
import time

ROOT=Path(__file__).resolve().parents[1]
PROFILES={'uniform_dense_200M_uint32':262144,'uniform_sparse_200M_uint32':65536}


def execute(opts):
    command=[str(ROOT/'bin'/'sosd.exe')]
    for k,v in opts.items(): command.extend(('--'+k,str(v)))
    start=time.perf_counter(); p=subprocess.run(command,capture_output=True,text=True,encoding='utf-8')
    if p.returncode: raise RuntimeError(f'{command}\n{p.stdout}\n{p.stderr}')
    return json.loads(p.stdout),(time.perf_counter()-start)*1000


def main():
    p=argparse.ArgumentParser(); p.add_argument('--data-dir',type=Path,required=True)
    p.add_argument('--workloads-dir',type=Path,default=ROOT/'workloads')
    reference=ROOT/'results'/'confirmation'/'runs.csv'
    p.add_argument('--reference-results',type=Path,default=reference if reference.exists() else None)
    args=p.parse_args(); workloads=args.workloads_dir.resolve(); workloads.mkdir(exist_ok=True)
    out=ROOT/'results'; out.mkdir(exist_ok=True)
    expected={}
    if args.reference_results:
        with args.reference_results.open(encoding='utf-8',newline='') as f:
            for r in csv.DictReader(f):
                k=(r['dataset'],int(r['queries']))
                if k in expected: assert expected[k]==r['checksum']
                expected[k]=r['checksum']
    for dataset in PROFILES:
        for split,seed,q,edges in (('confirm',880301,1000000,0),('validation',77191,10000,1)):
            path=workloads/f'{dataset}.{split}.bin'
            if not path.exists(): execute(dict(command='make-workload',data=args.data_dir/dataset,out=path,seed=seed,queries=q,edges=edges))
    protocol=dict(implementation='B only',binary_sha256=hashlib.sha256((ROOT/'bin'/'sosd.exe').read_bytes()).hexdigest(),
        compiler_flags='/std:c++17 /O2 /DNDEBUG /EHsc /W4 /utf-8 /MT',seed=880301,
        profiles=PROFILES,working_set_hard_max_mib=448,memory_budget_mib=512,cache='uncontrolled; not reset',
        threads=1,query_counts=[1,100,10000,100000,1000000],repeats=3)
    (out/'b_only_protocol.json').write_text(json.dumps(protocol,indent=2),encoding='utf-8')
    jobs=[(d,q,r) for d in PROFILES for q in (1,100,10000,100000,1000000) for r in (1,2,3)]
    random.Random(61093).shuffle(jobs); rows=[]
    with (out/'b_only_runs.csv').open('w',encoding='utf-8',newline='') as f:
        writer=None
        for order,(d,q,r) in enumerate(jobs):
            v,wall=execute(dict(data=args.data_dir/d,workload=workloads/f'{d}.confirm.bin',
                validation=workloads/f'{d}.validation.bin',queries=q,stride=PROFILES[d]))
            assert v['algorithm']=='B' and v['errors']==0 and v['memory_ok']
            if expected: assert str(v['checksum'])==expected[(d,q)]
            row=dict(dataset=d,repeat=r,order=order,stride=PROFILES[d],wall_ms=wall,**v)
            if writer is None: writer=csv.DictWriter(f,fieldnames=list(row)); writer.writeheader()
            writer.writerow(row); f.flush(); rows.append(row)
            if order%5==0 or order+1==len(jobs): print(f'B-only {order+1}/{len(jobs)} {d} q={q} total={v["total_ms"]:.3f}ms',flush=True)
    groups=defaultdict(list)
    for r in rows: groups[(r['dataset'],r['queries'])].append(r)
    summary=[]
    for (d,q),values in sorted(groups.items()):
        s=dict(dataset=d,queries=q,runs=len(values),algorithm='B',stride=PROFILES[d])
        for metric in ('prepare_ms','search_ms','total_ms','peak_working_set_bytes','peak_private_bytes'):
            vs=[r[metric] for r in values]
            for suffix,v in (('mean',statistics.mean(vs)),('median',statistics.median(vs)),('min',min(vs)),('max',max(vs))): s[metric+'_'+suffix]=v
        summary.append(s)
    with (out/'b_only_summary.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(summary[0])); w.writeheader(); w.writerows(summary)
    result=dict(processes=len(rows),checked=sum(r['checked'] for r in rows),errors=0,reference_checksums_agree=bool(expected),
        max_peak_working_set_mib=max(r['peak_working_set_bytes'] for r in rows)/2**20,
        max_peak_private_mib=max(r['peak_private_bytes'] for r in rows)/2**20)
    (out/'b_only_integrity.json').write_text(json.dumps(result,indent=2),encoding='utf-8'); print(json.dumps(result),flush=True)


if __name__=='__main__': main()
