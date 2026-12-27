import os,sys,tempfile,json,subprocess
from pathlib import Path
root=Path(os.getenv('SKILL_ROOT',Path(__file__).resolve().parents[1]))
ok=[]
with tempfile.TemporaryDirectory() as tmp:
 p=Path(tmp)
 (p/'files').write_text('{"files_readable":2}')
 for mode in ['normal','mixed','bad_tag','missing_id','missing_query','wrong_subq','false_zero','source_alias','no_rank','duplicate','excluded','false_nonempty','strong','same_study','same_doi','same_hash']:
  rows=[dict(id='E01',subq='Q1',source_path='a.md',stance='support',grade='A',admissible=True),
        dict(id='E02',subq='Q1',source_path='b.md',stance='mixed',grade='B',admissible=True)]
  log=[dict(query='optics',subq='Q2',empty=True,hits=0)]
  if mode=='missing_query':log=[]
  if mode=='false_zero':log[0]['hits']=3
  if mode=='false_nonempty':log[0]['empty']=False
  if mode=='no_rank':rows=[]
  if mode=='duplicate':rows.append(rows[0])
  if mode=='bad_tag':rows[0].update(grade='X',admissible=False)
  if mode=='excluded':rows[1]['admissible']=False
  if mode=='source_alias':rows[1]['source_path']='./a.md'
  if mode=='same_study':
   for r in rows:r['study_id']='TRIAL-3'
  if mode=='same_doi':
   rows[0]['doi']='10.1234/XYZ'
   rows[1]['doi']='https://doi.org/10.1234/xyz'
  if mode=='same_hash':
   for r in rows:r['sha256']='9'*64
  sentence=('已证实' if mode in ('strong','source_alias','same_doi','same_study','same_hash') else '可观察到')+'差异 [E01,E02]。'
  if mode=='missing_id':sentence='未知结果 [E99]。'
  body=['范围','Q1','[E01,E02]',sentence,'E01' if mode=='mixed' else 'E01 E02','Q20 零命中' if mode=='wrong_subq' else 'Q2 零命中','复核','仅限输入材料']
  (p/'report').write_text('\n'.join('## '+title+'\n'+text+'\n' for title,text in zip(['研究问题','拆解','证据矩阵','综合结论','冲突','研究空白','待验证','限制'],body)))
  (p/'rank').write_text(json.dumps(dict(ranked=rows,gaps=['Q2'],conflicts=[dict(subq='Q1')])))
  (p/'log').write_text(json.dumps(log))
  a=subprocess.run([sys.executable,root/'scripts/report_audit.py','--strict','--report',p/'report','--rank',p/'rank','--search-log',p/'log','--evidence',p/'files','--out',p/'out'],capture_output=True)
  ok.append(a.returncode==int(mode not in ('normal','strong')) and bool(json.loads((p/'out').read_text())['errors'])==(mode not in ('normal','strong')))
print(sum(ok),len(ok),[i for i,x in enumerate(ok) if not x]);sys.exit(not all(ok))
