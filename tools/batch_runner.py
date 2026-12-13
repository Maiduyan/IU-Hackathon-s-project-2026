import argparse
import csv
import json
import math
import os
import os
import re
import statistics
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from checker import check


def area(vertices):
    return abs(sum(x*v-y*u for (x,y),(u,v) in zip(vertices,vertices[1:]+vertices[:1])))/2


def run_one(path, solver, budget, temp):
    with path.open(encoding='utf-8') as f:
        p=json.load(f)
    area_set=sum(t['quantity']*(math.pi*t['radius']**2 if 'radius' in t else area(t['vertices'])) for t in p['pieces'])
    ub=math.floor(p['L']*p['W']/area_set+1e-10)
    output=Path(temp)/(path.stem+'.out.json')
    start=time.perf_counter()
    try:
        proc=subprocess.run([str(solver),'--input',str(path),'--output',str(output),'--time-budget',str(budget)],
                            capture_output=True,text=True,timeout=max(5,budget+20))
        ms=(time.perf_counter()-start)*1000
        with output.open(encoding='utf-8') as f:
            s=json.load(f)
        n=check(p,s)
        valid=proc.returncode==0
        error='' if valid else proc.stderr.strip()
    except Exception as ex:
        ms=(time.perf_counter()-start)*1000
        n=0;valid=False;error=str(ex)
    return dict(file=path.name,n=n,n_ub=ub,n_over_ub=n/ub if ub else 0,
                util=n*area_set/(p['L']*p['W']),WA=p['L']*p['W']-n*area_set,
                ms=round(ms,2),valid=valid,error=error)


def main():
    a=argparse.ArgumentParser()
    a.add_argument('--train',type=Path,default=Path('../ITHackathon-main/ITHackathon-main/train'))
    a.add_argument('--solver',type=Path,default=Path('build/solver.exe' if os.name=='nt' else 'build/solver'))
    a.add_argument('--limit',type=int,default=20)
    a.add_argument('--sample',action='store_true',help='spread selected inputs across the directory')
    a.add_argument('--time-budget',type=float,default=10)
    a.add_argument('--workers',type=int,default=4)
    a.add_argument('--csv',type=Path,default=Path('results/benchmark.csv'))
    args=a.parse_args()
    all_paths=sorted(args.train.glob('*.json'))
    if args.sample and 0 < args.limit < len(all_paths):
        paths=[all_paths[i*(len(all_paths)-1)//(args.limit-1)] for i in range(args.limit)] if args.limit>1 else [all_paths[len(all_paths)//2]]
    else:
        paths=all_paths[:args.limit]
    solver=args.solver.resolve()
    args.csv.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as temp:
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futures=[pool.submit(run_one,path.resolve(),solver,args.time_budget,temp) for path in paths]
            rows=[f.result() for f in as_completed(futures)]
    rows.sort(key=lambda r:r['file'])
    with args.csv.open('w',newline='',encoding='utf-8') as f:
        writer=csv.DictWriter(f,fieldnames=['file','n','n_ub','n_over_ub','util','WA','ms','valid','error'])
        writer.writeheader();writer.writerows(rows)
    if rows:
        print(f"tests={len(rows)} valid={sum(r['valid'] for r in rows)} "
              f"median_n={statistics.median(r['n'] for r in rows):g} "
              f"median_n_over_ub={statistics.median(r['n_over_ub'] for r in rows):.3f} "
              f"median_ms={statistics.median(r['ms'] for r in rows):.0f} "
              f"max_ms={max(r['ms'] for r in rows):.0f}")
        for r in rows:
            if not r['valid']:print(f"INVALID {r['file']}: {r['error']}")


if __name__=='__main__':main()
