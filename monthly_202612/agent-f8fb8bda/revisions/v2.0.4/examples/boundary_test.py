from pathlib import Path
import os,sys,json,subprocess,tempfile
root=Path(os.environ.get('SKILL_ROOT',Path(__file__).resolve().parents[1]))/'scripts'
sys.path.insert(0,str(root))
ok=[]
with tempfile.TemporaryDirectory() as td:
 p=Path(td);q='A specific observation in the study.'
 (p/'c').write_text('===== FILE: a.md =====\n'+q+'\nOther text.\n===== FILE: b.md =====\nOther text.')
 a=dict(id='e1',source_path='a.md',locator='L1',subq='Q',quote=q,source_type='peer_reviewed',directness='direct',stance='support')
 strict='--corpus' in (root/'evidence_rank.py').read_text()
 for rows,n,conflict in [([a],1,False),([dict(a,source_path='b.md')],0,False),([dict(a,locator='L2')],0,False),([dict(a,locator='p.3')],0,False),([dict(a,quote=q+' changed')],0,False),([a,a],0,False),([a,dict(a,id='e2',stance=' Refute ')],2,True),([a,dict(a,id='e2',locator='L2',stance='refute')],1,False),([dict(a,subq='bad')],0,False)]:
  (p/'t').write_text(json.dumps(dict(subquestions=[dict(id='Q')],evidence=rows)))
  proc=subprocess.run([sys.executable,root/'evidence_rank.py','--table',p/'t','--out',p/'o']+(['--corpus',p/'c'] if strict else []),capture_output=True)
  o=json.loads((p/'o').read_text());c=o['coverage'][0]
  ok.append(c['evidence_count']==n and c['conflict']==conflict and proc.returncode==int(n<len(rows)) and len(o['inadmissible'])==len(rows)-n)
print(sum(ok),"/",len(ok),"failures",[i for i,x in enumerate(ok) if not x]); sys.exit(not all(ok))
