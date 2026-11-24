"""Course-scoped B index hybrids, compared with the shipped B executable."""
import argparse
from collections import defaultdict
import csv
import hashlib
import itertools
import json
from pathlib import Path
import random
import statistics
import subprocess
import time

ROOT=Path(__file__).resolve().parents[1]
WS=ROOT.parents[1]
ART=ROOT
if (ROOT/'baseline').is_dir(): ART=ROOT
DATASETS={'uniform_dense_200M_uint32':262144,'uniform_sparse_200M_uint32':65536}
TUNE_SEED=194801
EVAL_SEED=194809


def save(name,value): (ART/name).write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')
def current_exe():
    frozen=ART/'baseline'/'bin'/'sosd.exe'
    return frozen if frozen.exists() else WS/'outputs'/'sosd-search'/'bin'/'sosd.exe'
def ensure_validation(data):
    (ART/'workloads').mkdir(exist_ok=True)
    for dataset in DATASETS:
        path=ART/'workloads'/f'{dataset}.validation.bin'
        if not path.exists():
            execute(current_exe(),dict(command='make-workload',data=data/dataset,out=path,
                queries=10000,seed=77191,edges=1))

def execute(exe,opts):
    command=[str(exe)]
    for k,v in opts.items(): command.extend(('--'+k,str(v)))
    start=time.perf_counter(); p=subprocess.run(command,capture_output=True,text=True,encoding='utf-8')
    if p.returncode: raise RuntimeError(f'{command}\n{p.stdout}\n{p.stderr}')
    return json.loads(p.stdout),(time.perf_counter()-start)*1000


def run_jobs(data,jobs,name):
    rows=[]
    with (ART/name).open('w',encoding='utf-8',newline='') as f:
        writer=None
        for order,(ds,variant,opts,q,repeat,split) in enumerate(jobs):
            exe=current_exe() if variant in ('B_current','B_interpolation') else ROOT/'bin'/'sosd.exe'
            validation=ART/'workloads'/f'{ds}.validation.bin'
            if not validation.exists(): validation=WS/'outputs'/'sosd-search'/'workloads'/f'{ds}.validation.bin'
            value,wall=execute(exe,dict(data=data/ds,workload=ART/'workloads'/f'{ds}.{split}.bin',
                validation=validation,queries=q,stride=DATASETS[ds],**opts))
            assert value['errors']==0 and value['memory_ok'] and value['algorithm']=='B'
            conservative=value['peak_working_set_bytes']+value['peak_private_bytes']
            assert conservative <= 512*2**20
            value.setdefault('index_search',opts.get('index-search','binary'))
            value.setdefault('radix_bits',opts.get('radix-bits',0))
            row=dict(dataset=ds,variant=variant,repeat=repeat,order=order,split=split,
                stride=DATASETS[ds],options=json.dumps(opts,sort_keys=True),wall_ms=wall,
                conservative_memory_bytes=conservative,**value)
            if writer is None: writer=csv.DictWriter(f,fieldnames=list(row)); writer.writeheader()
            writer.writerow(row); f.flush(); rows.append(row)
            if order%10==0 or order+1==len(jobs):
                print(f'{name}: {order+1}/{len(jobs)} {ds} {variant} q={q} total={value["total_ms"]:.3f}ms',flush=True)
    return rows


def summary(rows,name):
    groups=defaultdict(list); checksums=defaultdict(set)
    for r in rows:
        groups[(r['dataset'],int(r['queries']),r['variant'])].append(r)
        checksums[(r['dataset'],int(r['queries']),r['split'])].add(str(r['checksum']))
    assert all(len(v)==1 for v in checksums.values())
    result=[]
    for (ds,q,var),rs in sorted(groups.items()):
        s=dict(dataset=ds,queries=q,variant=var,runs=len(rs),options=rs[0]['options'])
        for metric in ('query_load_ms','map_ms','index_ms','prepare_ms','search_ms','total_ms','index_bytes',
            'median_latency_ns','p95_latency_ns','batch_page_faults','peak_working_set_bytes','peak_private_bytes','conservative_memory_bytes'):
            vs=[float(r[metric]) for r in rs]
            for suffix,v in (('mean',statistics.mean(vs)),('median',statistics.median(vs)),('min',min(vs)),('max',max(vs))): s[metric+'_'+suffix]=v
        result.append(s)
    with (ART/name).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(result[0])); w.writeheader(); w.writerows(result)
    return result


def bootstrap_gain(base,after,seed):
    rng=random.Random(seed); gains=[]
    for i in range(4000):
        b=statistics.median(rng.choices(base,k=len(base)))
        a=statistics.median(rng.choices(after,k=len(after)))
        gains.append(100*(1-a/b))
    gains.sort(); return [gains[100],gains[3899]]


def evaluate(rows):
    stats=summary(rows,'final_summary.csv')
    assert len(rows)==144
    gains=[]
    for ds in DATASETS:
        before=[float(r['total_ms']) for r in rows if r['dataset']==ds and int(r['queries'])==100000 and r['variant']=='B_current']
        for var in ('B_radix','B_tree'):
            after=[float(r['total_ms']) for r in rows if r['dataset']==ds and int(r['queries'])==100000 and r['variant']==var]
            assert len(before)==len(after)==12
            pct=100*(1-statistics.median(after)/statistics.median(before))
            ci=bootstrap_gain(before,after,87041)
            gains.append(dict(dataset=ds,variant=var,median_total_gain_pct=pct,bootstrap_95pct_interval=ci,
                improvement_confirmed=pct>=3 and ci[0]>0))
    verdict=dict(independent_final_processes=len(rows),checked=sum(int(r['checked']) for r in rows),errors=0,
        checksums_agree=True,max_peak_working_set_mib=max(int(r['peak_working_set_bytes']) for r in rows)/2**20,
        max_peak_private_mib=max(int(r['peak_private_bytes']) for r in rows)/2**20,
        max_conservative_memory_mib=max(int(r['conservative_memory_bytes']) for r in rows)/2**20,
        adoption_rule='100k median total improvement >=3% AND independent-resampling bootstrap lower bound >0; dataset-specific',
        improvements=gains)
    save('verdict.json',verdict); print(json.dumps(verdict),flush=True)


def main():
    p=argparse.ArgumentParser(); p.add_argument('--data-dir',type=Path,required=True); p.add_argument('--summarize',action='store_true'); a=p.parse_args()
    ART.mkdir(exist_ok=True); (ART/'workloads').mkdir(exist_ok=True)
    if a.summarize:
        with (ART/'final_runs.csv').open(encoding='utf-8',newline='') as f: evaluate(list(csv.DictReader(f)))
        return
    ensure_validation(a.data_dir)
    protocol=dict(tuning_seed=TUNE_SEED,evaluation_seed=EVAL_SEED,threads=1,working_set_hard_max_mib=448,
        memory_budget_mib=512,profiles=DATASETS,cache='OS cache not reset, not cold-cache claims',
        primary_repeats=12,other_repeats=3,compiler_flags='/std:c++17 /O2 /DNDEBUG /EHsc /W4 /utf-8 /MT',
        adoption_rule='100k median total gain >=3% and bootstrap lower bound >0',
        course_types=['Array','Dynamic Array','Recursion','Binary Search Tree'],
        binary_sha256={label:hashlib.sha256(path.read_bytes()).hexdigest() for label,path in
            [('current',current_exe()),('experimental',ROOT/'bin'/'sosd.exe')]})
    save('protocol.json',protocol)
    for ds in DATASETS:
        for split,seed,q in [('tune',TUNE_SEED,100000),('eval',EVAL_SEED,1000000)]:
            path=ART/'workloads'/f'{ds}.{split}.bin'
            info,_=execute(ROOT/'bin'/'sosd.exe',dict(command='make-workload',data=a.data_dir/ds,out=path,queries=q,seed=seed))
            save(f'{ds}.{split}.json',info)
        print('Prepared holdout workloads: '+ds,flush=True)
    candidates=[('B_current',{'index-search':'binary'}),('B_binary_control',{'index-search':'binary'}),
        ('B_radix_8',{'index-search':'radix','radix-bits':8}),('B_radix_12',{'index-search':'radix','radix-bits':12}),
        ('B_radix_16',{'index-search':'radix','radix-bits':16}),('B_tree',{'index-search':'eytzinger'})]
    jobs=[(ds,var,opt,100000,r,'tune') for ds in DATASETS for var,opt in candidates for r in (1,2,3)]
    random.Random(95131).shuffle(jobs); tune=run_jobs(a.data_dir,jobs,'tuning_runs.csv'); ts=summary(tune,'tuning_summary.csv')
    selected={}
    for ds in DATASETS:
        r=min((s for s in ts if s['dataset']==ds and s['variant'].startswith('B_radix_')),key=lambda s:s['total_ms_median'])
        selected[ds]=json.loads(r['options'])
    save('selected_radix.json',selected)
    blocks=[(ds,q,r) for ds in DATASETS for q in (1,100,10000,100000,1000000) for r in range(1,(12 if q==100000 else 3)+1)]
    random.Random(71059).shuffle(blocks); jobs=[]
    variants=['B_current','B_radix','B_tree']; permutations=list(itertools.permutations(variants))
    for ds,q,r in blocks:
        order=permutations[(r-1)%6] if q==100000 else tuple(variants[(r-1+i)%3] for i in range(3))
        for var in order:
            opt=selected[ds] if var=='B_radix' else {'index-search':'eytzinger' if var=='B_tree' else 'binary'}
            jobs.append((ds,var,opt,q,r,'eval'))
    evaluate(run_jobs(a.data_dir,jobs,'final_runs.csv'))


if __name__=='__main__': main()
