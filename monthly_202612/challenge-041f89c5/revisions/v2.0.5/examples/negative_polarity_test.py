#!/usr/bin/env python3
import importlib.util,os,sys
from pathlib import Path
ROOT=Path(os.environ.get('SKILL_ROOT',Path(__file__).resolve().parents[1])).resolve();spec=importlib.util.spec_from_file_location('proposal',ROOT/'scripts/core.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
sources=[{'source_id':'A','abstract':'catalyst reaction performance with shared conditions'},{'source_id':'B','abstract':'catalyst reaction performance with shared conditions'}];decisions=[{'source_id':'A','decision':'include'},{'source_id':'B','decision':'include'}]
def conflicts(ca,cb):return m.detect_conflicts(sources,decisions,[{'source_id':'A','conclusion':ca,'data':'same data','method':'same method'},{'source_id':'B','conclusion':cb,'data':'same data','method':'same method'}])
checks=[]
def check(name,ok,detail=''):checks.append(bool(ok));print(('PASS ' if ok else 'FAIL ')+name,detail)
out=conflicts('The method is effective for catalyst reaction performance.','The method is ineffective for catalyst reaction performance.')
check('effective 与 ineffective 识别为冲突',len(out)==1 and out[0]['unresolved'],out)
out=conflicts('该方法没有提升催化剂反应性能。','该方法提升了催化剂反应性能。')
check('中文否定提升与正向提升识别为冲突',len(out)==1,out)
out=conflicts('The method is ineffective for catalyst reaction performance.','The method shows decrease in catalyst reaction performance.')
check('两个否定结论不得被伪报为相互冲突',not out,out)
print('SUMMARY %d/%d'%(sum(checks),len(checks)));sys.exit(0 if all(checks) else 1)
