from pathlib import Path
import tempfile,sys,json,subprocess as sp,os,csv

cases=[
('valid_t','The comparison gave t(28) = 2.45, p = 0.02.',['consistent']),
('valid_z','The comparison gave z = 1.96, p = .05.',['consistent']),
('broken_z','The comparison gave z = 1.96, p = 0.80.',['inconsistent']),
('upper','The comparison gave z = 3.2, p ≤ 0.05.',['consistent']),
('lower','The comparison gave z = 0.1, p ≥ 0.05.',['consistent']),
('equal','The comparison gave z = 0, p <= 1.0.',['consistent']),
('invalid_p','The comparison gave z = 2.2, p < 1.5.',['not_checkable']),
('negative_p','The comparison gave z = 2.2, p = -0.01.',['not_checkable']),
('bad_df','The first test gave t(0) = 2.45, p = 0.02. The second test gave z = 1.96, p = 0.05.',['not_checkable','consistent']),
('zero','The count increased from 0 to 5, a 30% increase. A second test used z = 1.96, p = 0.05.',['not_checkable','consistent']),
('shared_p','Results gave t(28) = 2.45 and z = 0.2, p = .84.',['not_checkable','consistent']),
('reuse_p','Results gave t(28) = 2.45, p = 0.02 and t(28) = 0.2.',['consistent','not_checkable']),
('one_sided','A one-sided test gave z = 1.96, p = .025.',['not_checkable']),
('decrease','The count decreased from 100 to 80, a 20% reduction.',['consistent']),
('reverse','The count decreased from 100 to 120, a 20% reduction.',['inconsistent']),
('percent','The rate increased from 10% to 12%, a 20% increase.',['consistent']),
('scientific','The comparison gave z = 3.2, p < 2e-3.',['consistent']),
('sci_decimal','The comparison gave z = 3.2, p = 1.37e-3.',['consistent']),
('unlinked','The first comparison gave z = 3.2, p = .001, p = .02.',['not_checkable']),
('mixed','The first test gave z = 1.96, p = .05 and t(28) = 2.45, p = .02.',['consistent','consistent'])]
def run(root,c,here):
 idx=c[0]
 tgt=here/'runs'/root.parent.name/root.name/idx
 inp,out,w=(tgt/k for k in ['input','out','work'])
 inp.mkdir(parents=True);out.mkdir();w.mkdir()
 base=[sys.executable,str(root/'scripts/run_case.py'),'--work',str(w)]
 name,sent,expected=c
 (inp/'case.json').write_text(json.dumps(dict(case_id=idx,synthetic=True,output_contract={'required':['case_id','status','answer','reproduction','evidence','sources','uncertainty','limits','change_log']})))
 (inp/'paper.md').write_text('# Synthetic numerical checks\n\n## Results\n\n'+sent+'\n')
 base+=['--input',str(inp),'--output',str(out)]
 p=sp.run(base,cwd=tgt,capture_output=True,text=True,timeout=40,env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1'))
 (tgt/'log').write_text(p.stdout+p.stderr)
 res=json.loads((out/'result.json').read_text())
 r=res.get('reproduction') or {}; ch=r.get('checks') or []
 measured=[x['verdict'] for x in ch];ok=measured==expected and res['status']!='failed'
 assert (out/'reproduction_report.md').is_file() and (w/'checks.csv').is_file(),idx
 assert len(list(csv.DictReader((w/'checks.csv').open())))==len(ch),idx
 assert 'audit=PASS' in p.stdout or 'audit=True' in p.stdout, (idx,p.stdout[:400])
 if 'not_checkable' in expected:assert res['status']!='success' and all(x.get('reason') for x in ch if x['verdict']=='not_checkable'),idx
 if idx=='mixed':assert [x['test'] for x in ch]==['normal_z','student_t']
 return {'name':idx,'ok':ok and p.returncode==0,'actual':measured,'expected':expected}
if __name__ == '__main__':
 root=Path(__file__).resolve().parents[1]
 with tempfile.TemporaryDirectory() as td:
  results=[run(root,c,Path(td)) for c in cases]
 for x in results:
  if not x['ok']: print(x)
 print(sum(x['ok'] for x in results), '/', len(cases))
 if not all(x['ok'] for x in results):sys.exit(1)
