import json,os,sys,tempfile,subprocess
from pathlib import Path
root=Path(os.environ.get("SKILL_ROOT",Path(__file__).resolve().parents[1]))
ok=[]
with tempfile.TemporaryDirectory() as tmp:
 d=Path(tmp)
 cfg=dict(window=dict(start='2026-10-01',end='2026-11-01'),blocks=[dict(terms=['optics'])],alert=dict(min_blocks=1))
 (d/'cfg').write_text(json.dumps(cfg))
 def run(rows,prev=None):
  (d/'records.json').write_text(json.dumps(rows))
  cmd=[sys.executable,'-B',root/'scripts/increment_audit.py','--config',d/'cfg','--records',d/'records.json','--out',d]
  if prev is not None:
   if prev!='missing':(d/'prev').write_text(json.dumps(prev))
   cmd+=['--snapshot',d/('absent' if prev=='missing' else 'prev')]
  p=subprocess.run(cmd,capture_output=True)
  if prev=='missing':return p.returncode
  assert not p.returncode,p.stderr
  return json.loads((d/'snapshot_next.json').read_text()),[json.loads(x)['doi'] for x in (d/'increment.jsonl').read_text().splitlines() if x.strip()]
 a=dict(title='Shared title',author='Lee',doi='10.1234/a',abstract='optics',published='2026-10-02',version='1')
 b=dict(a,doi='10.1234/b',abstract='geometry')
 key='doi:10.1234/a'
 base,inc=run([a])
 ok.extend([inc==[a['doi']],not run([a],base)[1],run([a],'missing')!=0])
 for day in [None,'2026-11-01','2027-01-01']:
  snap,inc=run([dict(a,published=day,version='2')],base)
  ok.extend([not inc,key in snap['keys'],snap['signatures'].get(key)==base['signatures'][key],not run([a],snap)[1]])
 for rows in [[a,b],[b,a],[a,dict(b,author='Smith')],[dict(b,author='Smith'),a]]:
  snap,inc=run(rows)
  ok.append(inc==[a['doi']] and 'doi:10.1234/b' in snap['keys'])
print(sum(ok),len(ok),[i for i,x in enumerate(ok) if not x]);sys.exit(not all(ok))
