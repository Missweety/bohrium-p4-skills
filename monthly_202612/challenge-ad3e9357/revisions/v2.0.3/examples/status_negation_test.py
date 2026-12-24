#!/usr/bin/env python3
import importlib.util,os,sys
from pathlib import Path
ROOT=Path(os.environ.get('SKILL_ROOT',Path(__file__).resolve().parents[1])).resolve()
spec=importlib.util.spec_from_file_location('patent',ROOT/'scripts/patent_normalize.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
cases=[('not expired','unknown'),('not pending','unknown'),('未公开','unknown'),('active and maintained','active'),('expired at term','expired'),('under examination','pending')]
passed=0
for raw,want in cases:
 got=m.classify_status(raw);ok=got==(want,want!='unknown');passed+=ok;print(('PASS ' if ok else 'FAIL ')+raw,{'got':got,'want':want})
print('SUMMARY %d/%d'%(passed,len(cases)));sys.exit(0 if passed==len(cases) else 1)
