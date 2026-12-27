#!/usr/bin/env python3
import importlib.util,os,sys
from pathlib import Path
ROOT=Path(os.environ.get('SKILL_ROOT',Path(__file__).resolve().parents[1])).resolve()
spec=importlib.util.spec_from_file_location('metadata',ROOT/'scripts/extract_metadata.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
tables=[{'path':'metadata.csv','index':{'a/paper.pdf':{'doi':'10.1/A'},'b/paper.pdf':{'doi':'10.1/B'},'unique.pdf':{'doi':'10.1/U'}}}]
checks=[]
def check(name,ok,detail=''):checks.append(bool(ok));print(('PASS ' if ok else 'FAIL ')+name,detail)
path,row=m.lookup_sidecar(tables,{'rel':'b/paper.pdf','path':'/root/b/paper.pdf'})
check('完整相对路径优先于同名文件',row and row['doi']=='10.1/B',row)
path,row=m.lookup_sidecar(tables,{'rel':'c/paper.pdf','path':'/root/c/paper.pdf'})
check('多个同名候选时拒绝兜底绑定',row is None,row)
path,row=m.lookup_sidecar(tables,{'rel':'elsewhere/unique.pdf','path':'/root/elsewhere/unique.pdf'})
check('全库唯一文件名仍可兜底',row and row['doi']=='10.1/U',row)
print('SUMMARY %d/%d'%(sum(checks),len(checks)));sys.exit(0 if all(checks) else 1)
