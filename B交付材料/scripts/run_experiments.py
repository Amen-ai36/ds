"""Run real OpenChord processes, retain complete stdout/stderr and machine-readable metrics."""
import argparse, concurrent.futures, csv, datetime, json, os, pathlib, subprocess, time
from build import BASE, tool

PROFILES = ['original','stabilize-fast','predecessor-fast','successors-3']

def run_one(profile, trial, mode='experiment'):
    version = 'original' if profile == 'original' else ('integrated' if profile == 'integrated' else 'b')
    jar = BASE / 'dist' / ('openchord-'+version+'.jar')
    folder = BASE / 'results' / (mode+'-'+profile+'-'+str(trial))
    folder.mkdir(parents=True, exist_ok=True)
    cp = os.pathsep.join([str(jar), str(BASE / 'openchord/lib/log4j.jar')])
    cmd = [tool('java'), '-XX:-UsePerfData', '--add-opens=java.base/java.util.concurrent=ALL-UNNAMED',
           '-Dlab.b.profile='+('baseline' if profile=='original' else profile), '-cp', cp,
           'de.uniba.wiai.lspi.chord.service.impl.BExperiment', mode]
    receipt = {'profile':profile,'trial':trial,'mode':mode,'started_at':datetime.datetime.now().astimezone().isoformat(),
               'command':cmd,'log':(folder/'console.log').relative_to(BASE).as_posix()}
    (folder/'command.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2),encoding='utf-8')
    start=time.monotonic()
    print('START',mode,profile,trial,flush=True)
    with (folder/'console.log').open('wb') as output:
        try:
            result=subprocess.run(cmd,cwd=BASE,stdout=output,stderr=subprocess.STDOUT,timeout=185)
            receipt['exit_code']=result.returncode
        except subprocess.TimeoutExpired:
            receipt['exit_code']=124
    receipt['elapsed_seconds']=round(time.monotonic()-start,3)
    text=(folder/'console.log').read_text(encoding='utf-8',errors='replace')
    metrics={}
    for line in text.splitlines():
        if line.startswith('METRIC '):
            key,value=line[7:].split('=',1)
            try:value=int(value)
            except ValueError:pass
            metrics[key]=value
    receipt['metrics']=metrics;receipt['passed']=receipt['exit_code']==0 and 'RESULT PASS' in text
    (folder/'result.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2),encoding='utf-8')
    print('DONE',mode,profile,trial,'PASS' if receipt['passed'] else 'FAIL',receipt['elapsed_seconds'],flush=True)
    return receipt

def write_summary(results):
    out=BASE/'results';out.mkdir(exist_ok=True)
    (out/'summary.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
    names=sorted({k for r in results for k in r['metrics']})
    with (out/'metrics.csv').open('w',newline='',encoding='utf-8-sig') as f:
        writer=csv.DictWriter(f,fieldnames=['profile','trial','mode','passed','exit_code','elapsed_seconds']+names)
        writer.writeheader()
        for r in sorted(results,key=lambda r:(r['mode'],r['profile'],r['trial'])):
            row={k:r[k] for k in ['profile','trial','mode','passed','exit_code','elapsed_seconds']};row.update(r['metrics']);writer.writerow(row)

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--repetitions',type=int,default=3)
    parser.add_argument('--start-trial',type=int,default=1)
    parser.add_argument('--jobs',type=int,default=1,help='Default serial execution; concurrent runs share CPU and are not latency benchmarks.')
    parser.add_argument('--profiles',nargs='+',choices=PROFILES,default=PROFILES)
    parser.add_argument('--basic',action='store_true');args=parser.parse_args()
    jobs=[(p,i,'experiment') for i in range(args.start_trial,args.start_trial+args.repetitions) for p in args.profiles]
    if args.basic:jobs.insert(0,('original',1,'basic'))
    rerun={(mode,p,i) for p,i,mode in jobs}
    results=[]
    for path in (BASE/'results').glob('*/result.json'):
        old=json.loads(path.read_text(encoding='utf-8'))
        if 'metrics' in old and (old['mode'],old['profile'],old['trial']) not in rerun:results.append(old)
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futures=[pool.submit(run_one,*job) for job in jobs]
        for future in concurrent.futures.as_completed(futures):
            results.append(future.result());write_summary(results)
    print('TOTAL',len(results),'PASS',sum(r['passed'] for r in results),flush=True)
    raise SystemExit(0 if all(r['passed'] for r in results) else 1)
