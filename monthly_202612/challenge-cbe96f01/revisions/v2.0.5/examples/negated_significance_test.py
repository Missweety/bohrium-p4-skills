#!/usr/bin/env python3
import importlib.util,os,sys
from pathlib import Path
ROOT=Path(os.environ.get('SKILL_ROOT',Path(__file__).resolve().parents[1])).resolve();spec=importlib.util.spec_from_file_location('audit',ROOT/'scripts/audit.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
def records(text):return [{'source_id':'S','locator':'p.1/para.1','quote':text,'sha256':'x'}]
checks=[]
def check(name,ok,detail=''):checks.append(bool(ok));print(('PASS ' if ok else 'FAIL ')+name,detail)
out=m.numeric_candidates(records('The result was not statistically significant (p=0.08).'))
check('英文否定显著性不产生矛盾候选',not out,out)
out=m.numeric_candidates(records('该结果不显著（p=0.08）。'))
check('中文否定显著性不产生矛盾候选',not out,out)
out=m.numeric_candidates(records('The result was significant (p=0.08).'))
check('真实自称显著且 p>0.05 仍提示',len(out)==1,out)
print('SUMMARY %d/%d'%(sum(checks),len(checks)));sys.exit(0 if all(checks) else 1)
