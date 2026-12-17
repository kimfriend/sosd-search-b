"""Read-only prefix occupancy analysis. No candidate search implementation or benchmark."""
import argparse
import json
from pathlib import Path
import struct
import numpy as np

repo = Path(__file__).resolve().parents[2]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--data-dir', type=Path, default=repo / 'data')
parser.add_argument('--output-dir', type=Path, default=repo / 'build/search-design-analysis')
args = parser.parse_args()


def accumulate(histogram, lengths):
    if len(lengths):
        counts = np.bincount(lengths)
        if len(histogram) < len(counts):
            histogram = np.pad(histogram, (0, len(counts) - len(histogram)))
        histogram[:len(counts)] += counts
    return histogram


reports = []
for name in ('uniform_dense_200M_uint32', 'uniform_sparse_200M_uint32'):
    path = args.data_dir / name
    histogram = np.zeros(1, dtype=np.int64)
    previous_key = None
    pending_prefix = None
    pending_count = 0
    seen = 0
    minimum = None

    with path.open('rb') as stream:
        n, = struct.unpack('<Q', stream.read(8))
        assert n == 200_000_000 and path.stat().st_size == 8 + 4 * n
        while raw := stream.read(4 * 1024 * 1024):
            values = np.frombuffer(raw, dtype='<u4')
            assert not np.any(values[1:] < values[:-1])
            if previous_key is not None:
                assert int(values[0]) >= previous_key
            if minimum is None:
                minimum = int(values[0])
            previous_key = int(values[-1])
            prefixes = values >> 8
            boundaries = np.flatnonzero(prefixes[1:] != prefixes[:-1]) + 1
            lengths = np.diff(np.concatenate(([0], boundaries, [len(values)])))
            if pending_prefix is not None:
                if pending_prefix == int(prefixes[0]):
                    lengths[0] += pending_count
                else:
                    histogram = accumulate(histogram, np.array([pending_count], dtype=np.int64))
            histogram = accumulate(histogram, lengths[:-1])
            pending_prefix = int(prefixes[-1])
            pending_count = int(lengths[-1])
            seen += len(values)
    histogram = accumulate(histogram, np.array([pending_count], dtype=np.int64))
    assert seen == n
    assert sum(i * int(c) for i, c in enumerate(histogram)) == n
    nonempty = int(histogram.sum())
    directories = []
    for prefix_bits in (16, 20, 24):
        low_bits = 32 - prefix_bits
        entries = (previous_key >> low_bits) - (minimum >> low_bits) + 2
        directory_bytes = 4 * entries
        low_bytes = (n * low_bits + 7) // 8
        directories.append(dict(prefix_bits=prefix_bits, low_bits=low_bits,
            directory_bytes=directory_bytes, packed_payload_bytes=low_bytes,
            representation_mib=(directory_bytes + low_bytes) / 2**20))
    reports.append(dict(dataset=name, count=n, min=minimum, max=previous_key,
        prefix_bits_for_occupancy=24, nonempty_buckets=nonempty,
        mean_keys_per_nonempty_bucket=n/nonempty,
        maximum_keys_in_bucket=len(histogram)-1,
        occupancy_histogram={str(i):int(c) for i,c in enumerate(histogram) if c},
        proposed_prefix_layouts=directories))

args.output_dir.mkdir(parents=True, exist_ok=True)
output = args.output_dir / 'prefix_storage_analysis.json'
output.write_text(json.dumps(dict(
    analysis_type='Actual sorted-data occupancy and calculated proposed representation sizes. Not allocated candidate memory or search-speed measurements.',
    representation='uint32 prefix start/end offsets plus packed low bits in original order. Range-trimmed directory includes a sentinel.',
    datasets=reports), indent=2), encoding='utf-8')
for report in reports:
    print(json.dumps({k:v for k,v in report.items() if k != 'occupancy_histogram'}))
