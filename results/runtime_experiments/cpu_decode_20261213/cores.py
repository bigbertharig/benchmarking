"""Measure the entire observed window on each host using local elapsed times."""
from pathlib import Path
import sys
import json
import csv
import statistics


def summarize(root, name, run):
    start = json.loads((root/run/'events.jsonl').read_text().splitlines()[0])
    for host in start['hosts']:
        lines = (root/name/(host.split('-')[1]+'.log')).read_text().splitlines()
        meta = json.loads(lines[0])
        if meta['host']!=host or meta['affinity']!=[0,1,2,3] or meta['online']!='0-3':
            raise ValueError(meta)
        samples = [list(map(float,s.split())) for s in lines[1:]]
        if not samples:
            raise ValueError('No samples')
        _,cores,threads = zip(*samples)
        yield (run,host,len(samples),int(max(threads)),round(statistics.mean(cores),3),max(cores),
               sum(c>3 for c in cores))


if __name__=='__main__':
    writer = csv.writer(sys.stdout,lineterminator='\n')
    writer.writerow(['run','host','samples','max_threads','mean_cpu_equivalents','max_cpu_equivalents','samples_above_3'])
    for run in sys.argv[2:]:
        writer.writerows(summarize(Path(sys.argv[1]),'cores-'+run,run))
