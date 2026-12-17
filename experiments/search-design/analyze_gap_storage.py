"""Read-only bounded-memory data analysis, not a compressed-search benchmark."""
import argparse
import ctypes as C
from ctypes import wintypes as W
import json
from pathlib import Path
import struct
import time
import numpy as np

repo = Path(__file__).resolve().parents[2]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--data-dir', type=Path, default=repo / 'data')
parser.add_argument('--output-dir', type=Path, default=repo / 'build/search-design-analysis')
args = parser.parse_args()

kernel=C.WinDLL('kernel32',use_last_error=True)
psapi=C.WinDLL('psapi',use_last_error=True)
kernel.GetCurrentProcess.restype=W.HANDLE
handle=kernel.GetCurrentProcess()
kernel.SetProcessWorkingSetSizeEx.argtypes=[W.HANDLE,C.c_size_t,C.c_size_t,W.DWORD]
if not kernel.SetProcessWorkingSetSizeEx(handle,1<<20,448<<20,6): raise C.WinError(C.get_last_error())

class Counters(C.Structure):
    _fields_=[('cb',W.DWORD),('faults',W.DWORD)]+[(name,C.c_size_t) for name in
        ('peak_ws','ws','peak_paged','paged','peak_nonpaged','nonpaged','commit','peak_commit','private')]

psapi.GetProcessMemoryInfo.argtypes=[W.HANDLE,C.POINTER(Counters),W.DWORD]


def memory():
    result=Counters(); result.cb=C.sizeof(result)
    if not psapi.GetProcessMemoryInfo(handle,C.byref(result),C.sizeof(result)): raise C.WinError(C.get_last_error())
    assert result.peak_ws<=512*2**20 and result.peak_commit<=512*2**20
    return dict(peak_working_set_mib=result.peak_ws/2**20,peak_private_mib=result.peak_commit/2**20)


results=[]
for name in ('uniform_dense_200M_uint32','uniform_sparse_200M_uint32'):
    path = args.data_dir / name
    start=time.perf_counter(); count=0; previous=None; minimum=None; maximum=None
    maximum_gap=0; duplicates=0; escapes={length:0 for length in (64,128,256)}
    with path.open('rb') as f:
        n=struct.unpack('<Q',f.read(8))[0]
        assert n==200000000 and path.stat().st_size==8+4*n
        while raw:=f.read(4*1024*1024):
            values=np.frombuffer(raw,dtype='<u4')
            if minimum is None: minimum=int(values[0])
            if previous is not None:
                assert int(values[0])>=previous
                gap=int(values[0])-previous
                duplicates+=gap==0; maximum_gap=max(maximum_gap,gap)
                if gap>=255:
                    for length in escapes: escapes[length]+=count%length!=0
            assert not np.any(values[1:]<values[:-1])
            gaps=values[1:]-values[:-1]
            if len(gaps):
                duplicates+=int(np.count_nonzero(gaps==0))
                maximum_gap=max(maximum_gap,int(gaps.max()))
                positions=np.flatnonzero(gaps>=255)+count+1
                for length in escapes: escapes[length]+=int(np.count_nonzero(positions%length))
            count+=len(values); previous=int(values[-1]); maximum=previous
    assert count==n
    designs=[]
    for length,large in escapes.items():
        blocks=(n+length-1)//length
        deltas=n-blocks
        payload=deltas+4*large
        headers=blocks*12  # first key, last key, compressed-byte offset
        worst=deltas+4*min(deltas,(maximum-minimum)//255)+headers
        designs.append(dict(block_length=length,blocks=blocks,non_anchor_gaps=deltas,
            gaps_requiring_escape=large,payload_bytes=payload,checkpoint_bytes=headers,
            exact_representation_bytes=payload+headers,exact_representation_mib=(payload+headers)/2**20,
            safe_capacity_upper_bound_bytes=worst,safe_capacity_upper_bound_mib=worst/2**20))
    universe=maximum-minimum+1
    low_bits=max(0,(universe//n).bit_length()-1)
    ef_low=(n*low_bits+7)//8
    ef_high=(n+(universe+(1<<low_bits)-1)//(1<<low_bits)+7)//8
    item=dict(dataset=name,count=n,min=minimum,max=maximum,duplicate_adjacent_pairs=duplicates,
        maximum_gap=maximum_gap,raw_mib=4*n/2**20,block_delta_designs=designs,
        elias_fano_base_bit_arrays_mib=(ef_low+ef_high)/2**20,
        elias_fano_low_bits=low_bits,
        elias_fano_note='Theoretical raw bit arrays only; rank/select metadata and construction buffers are additional.',
        analysis_seconds=time.perf_counter()-start,analysis_memory=memory())
    results.append(item)
    print(json.dumps(item),flush=True)
args.output_dir.mkdir(parents=True, exist_ok=True)
(args.output_dir / 'gap_storage_analysis.json').write_text(json.dumps(dict(
    analysis_type='read-only dataset statistics and exact proposed encoded size; no search-speed measurement',
    escape_format='uint8 gap 0..254; marker 255 followed by uint32 gap; block bases stored in 12-byte checkpoints',
    datasets=results),indent=2),encoding='utf-8')
