import json,os,sys,subprocess,tempfile
from pathlib import Path
root=Path(os.getenv("SKILL_ROOT",Path(__file__).resolve().parents[1]))
data=[('X','A','1.001'),('X','A','1.004'),('X','A','1.0010'),('Y','A','2'),('Y','B','2'),('Y','B','2.0'),('','A','3'),('','A','3'),('Z','A','10.001'),('P','A','1.00 ± 0.004'),('P','A','1.00 ± 0.003'),('Q','A','1.001–2.000'),('Q','A','1.002–2.000')]
case=dict(case_id='precision',fields=[dict(name='capacity',value_from='raw',unit='mAh/g',precision=2,range=[0,10])],key_fields=['material'],dedupe_on=['capacity'],rows=[dict(row_id=str(n),source_id=s,material=k,raw=x+' mAh/g') for n,(k,s,x) in enumerate(data)])
with tempfile.TemporaryDirectory() as tmp:
 d=Path(tmp);out=d/'out';(d/'case.json').write_text(json.dumps(case))
 proc=subprocess.run([sys.executable,root/'scripts/main.py',d,out],capture_output=True)
 assert proc.returncode==1 and json.loads(proc.stdout)["status"]=="partial"
 r=json.loads((out/'clean_table.json').read_text())['rows']
 p=json.loads((out/'pending.json').read_text());items=p['items'] if isinstance(p,dict) else p
 def has(n,code):return any(a['row_id']==str(n) and a['code']==code for a in items)
 checks=[not r[1].get('duplicate_of'),r[2].get('duplicate_of')=='0',not r[4].get('duplicate_of'),has(4,'same_key_different_source'),r[5].get('duplicate_of')=='4',not r[7].get('duplicate_of'),has(6,'incomplete_identity'),has(8,'out_of_range'),r[10]['capacity']['kind']=='value_pm' and not r[10].get('duplicate_of'),r[12]['capacity']['kind']=='range' and not r[12].get('duplicate_of')]
 print(sum(checks),len(checks),checks);sys.exit(not all(checks))
