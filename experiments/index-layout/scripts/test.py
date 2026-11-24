"""B-only regression tests, including first duplicate and disabled selectors."""
import json
from pathlib import Path
import struct
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parents[1]
EXE=ROOT/'bin'/'sosd.exe'


def run(opts, success=True):
    command=[str(EXE)]
    for k,v in opts.items(): command.extend(('--'+k,str(v)))
    p=subprocess.run(command,capture_output=True,text=True,encoding='utf-8')
    if (p.returncode==0)!=success: raise RuntimeError(f'{command}\n{p.stdout}\n{p.stderr}')
    return json.loads(p.stdout) if success else p.stderr


def main():
    result=run({'command':'self-test'})
    checks=0; rejected=0
    with tempfile.TemporaryDirectory(prefix='B-test-',dir=ROOT) as tmp:
        folder=Path(tmp); values=[0]*17+[55]*20000+[4294967295]*13
        payload=struct.pack('<'+'I'*len(values),*values)
        data=folder/'한글 데이터.bin'; data.write_bytes(struct.pack('<Q',len(values))+payload)
        workload=folder/'queries.bin'
        run({'command':'make-workload','data':data,'out':workload,'queries':10000,'edges':1})
        for fmt in ('sosd','raw'):
            target=data
            if fmt=='raw': target=folder/'raw.bin'; target.write_bytes(payload)
            for index in ('binary','interpolation','radix','eytzinger'):
                for gallop in (0,1):
                    r=run({'data':target,'format':fmt,'workload':workload,'validation':workload,
                           'queries':10000,'index-search':index,'gallop':gallop})
                    assert r['errors']==0 and r['memory_ok'] and r['algorithm']=='B'
                    checks+=r['checked']
            for key,expected in ((0,0),(55,17),(4294967295,20017),(54,-1),(56,-1)):
                r=run({'command':'search','data':target,'format':fmt,'key':key})
                assert r['index']==expected and r['algorithm']=='B'; checks+=1
        for opts in ({'alg':'A'},{'alg':'C'},{'alg':'D'},{'alg':'std'},{'stride':0},
                     {'queries':0},{'format':'wrong'},{'arithmetic':'wrong'},{'bits':12},{'radix-bits':17},
                     {'command':'search','key':-1},{'command':'search','key':4294967296}):
            run({'data':data,'workload':workload,**opts},False); rejected+=1
        bad=folder/'bad.bin'
        for content in (b'',b'123',struct.pack('<Q',200000000),struct.pack('<Q',2**64-1),struct.pack('<Q',0)+b'1234'):
            bad.write_bytes(content); run({'command':'audit','data':bad},False); rejected+=1
        empty=folder/'empty.bin'; empty.write_bytes(struct.pack('<Q',0))
        assert run({'command':'search','data':empty,'key':0})['index']==-1; checks+=1
    result.update(integration_comparisons=checks,invalid_inputs_rejected=rejected,
                  unicode_paths_passed=True,raw_and_sosd_passed=True,only_B_selectable=True)
    (ROOT/'tests.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result))


if __name__=='__main__': main()
