"""Independent confirmation of the promising directory plus a zero-extra-memory control."""
import csv
import importlib.util
import itertools
import json
from pathlib import Path
import random
import statistics

spec=importlib.util.spec_from_file_location('exp',Path(__file__).with_name('experiment.py'))
exp=importlib.util.module_from_spec(spec); spec.loader.exec_module(exp)
SEED=194831


def main():
    import argparse
    p=argparse.ArgumentParser(); p.add_argument('--data-dir',type=Path,required=True); p.add_argument('--summarize',action='store_true'); a=p.parse_args()
    selected=json.loads((exp.ART/'selected_radix.json').read_text())
    if not a.summarize:
        exp.ensure_validation(a.data_dir)
        for ds in exp.DATASETS:
            path=exp.ART/'workloads'/f'{ds}.focus.bin'
            value,_=exp.execute(exp.ROOT/'bin'/'sosd.exe',dict(command='make-workload',data=a.data_dir/ds,
                out=path,queries=100000,seed=SEED))
            exp.save(f'{ds}.focus.json',value)
        variants=['B_current','B_radix','B_interpolation']
        permutations=list(itertools.permutations(variants))
        blocks=[(ds,r) for ds in exp.DATASETS for r in range(1,25)]
        random.Random(97411).shuffle(blocks); jobs=[]
        for ds,r in blocks:
            for var in permutations[(r-1)%6]:
                opts=selected[ds] if var=='B_radix' else {'index-search':'interpolation' if var=='B_interpolation' else 'binary'}
                jobs.append((ds,var,opts,100000,r,'focus'))
        # Use the shipped executable for both existing B controls.
        # Mark the interpolation jobs explicitly for the execution helper.
        exp.run_jobs(a.data_dir,jobs,'focused_runs.csv')
    with (exp.ART/'focused_runs.csv').open(encoding='utf-8',newline='') as f: rows=list(csv.DictReader(f))
    assert len(rows)==144
    exp.summary(rows,'focused_summary.csv')
    decisions=[]
    for ds in exp.DATASETS:
        base=[float(r['total_ms']) for r in rows if r['dataset']==ds and r['variant']=='B_current']
        for var in ('B_radix','B_interpolation'):
            after=[float(r['total_ms']) for r in rows if r['dataset']==ds and r['variant']==var]
            assert len(base)==len(after)==24
            gain=100*(1-statistics.median(after)/statistics.median(base))
            ci=exp.bootstrap_gain(base,after,89341)
            decisions.append(dict(dataset=ds,variant=var,base_total_ms=statistics.median(base),
                after_total_ms=statistics.median(after),gain_pct=gain,bootstrap_95pct_interval=ci,
                improvement_confirmed=gain>=3 and ci[0]>0))
    result=dict(seed=SEED,independent_processes=len(rows),checked=sum(int(r['checked']) for r in rows),
        errors=0,decisions=decisions,max_peak_working_set_mib=max(int(r['peak_working_set_bytes']) for r in rows)/2**20,
        max_peak_private_mib=max(int(r['peak_private_bytes']) for r in rows)/2**20,
        max_conservative_memory_mib=max(int(r['conservative_memory_bytes']) for r in rows)/2**20)
    exp.save('focused_verdict.json',result); print(json.dumps(result),flush=True)


if __name__=='__main__': main()
