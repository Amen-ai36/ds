"""Use only after member C delivers merged B+C source. Never claims C is already integrated."""
import argparse,json
from build import BASE,build
from run_experiments import run_one

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--source-dir',required=True,help='Merged B+C src root containing de/ and B parameter changes')
    args=parser.parse_args()
    build('integrated',args.source_dir)
    result=run_one('integrated',1,'basic')
    print('B+C basic verification:','PASS' if result['passed'] else 'FAIL')
    print('C-specific query trace and method-improvement acceptance must additionally follow C delivery steps.')
    raise SystemExit(0 if result['passed'] else 1)
