from pathlib import Path
import os,sys,json,subprocess,tempfile
root=Path(os.environ.get('SKILL_ROOT',Path(__file__).resolve().parents[1]))/'scripts'
sys.path.insert(0,str(root))
ok=[]
from patent_normalize import analyse,parse_status_date,classify_source
from datetime import date
for v in ['202602290','20260101error','2026011','20261130 10:31','2026-13-01','26','20260229']:
 ok.append(parse_status_date(v)[2]=='invalid')
for v in ['20261130','2026-11-30','2026/11','2026','2024.02.29']:
 ok.append(not parse_status_date(v)[2])
for src,flag in [('unofficial.pdf',False),('not-official-uspto.pdf',False),('deposit.pdf',False),('register.csv',True),('epo_export.xml',True),('uspto.csv',True)]:
 ok.append((classify_source(src,'')[0]=='official')==flag)
for v,high in [('2026-12-02',True),('2026-12-04',False),('2026-12',False),('2026',False),('2025-01-01',False)]:
 item=dict(raw=dict(number='US10123456B2',status='active',status_date=v,legal_scope='official'),container_file='uspto.csv',container_locator='row2',seq=1)
 r=analyse([item],date(2026,12,3),180)[0][0]
 ok.append((r['evidence_strength']=='high')==high)
print(sum(ok),"/",len(ok),"failures",[i for i,x in enumerate(ok) if not x]); sys.exit(not all(ok))
