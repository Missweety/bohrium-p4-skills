from pathlib import Path
import csv,subprocess,tempfile,sys
import os
r=Path(os.getenv("SKILL_ROOT",Path(__file__).resolve().parents[1]))
bad=[]
cases=[('2万元','10000元',True),('1万元','10000元',False),('90 min','1 h',True),('60 min','1 h',False),('1.2小时','70分钟',True),('61 s','1 min',True),('8天','1周',True),('1,200元','1000元',True),('12元','10元',True),('9元','10元',False),('10 hours','2 h',False),('10元/天','2元',False)]
for x,y,expect in cases:
 with tempfile.TemporaryDirectory() as tmp:
  d=Path(tmp);(d/'corpus.txt').write_text(f'===== FILE: plan.md =====\n计划需要 {x}。\n===== FILE: budget.md =====\n最高 {y}。\n')
  subprocess.run([sys.executable,'-B',r/'scripts/feasibility_audit.py','--work',d],check=True,capture_output=True,timeout=10)
  with (d/'findings.csv').open() as f: rows=[a for a in csv.DictReader(f) if a['category']=='parameter']
  if len(rows)!=int(expect) or any(a['status']!='conflict' or 'budget.md' not in a['evidence'] for a in rows):bad.append(x)
print(len(cases)-len(bad),len(cases),bad)
sys.exit(bool(bad))
