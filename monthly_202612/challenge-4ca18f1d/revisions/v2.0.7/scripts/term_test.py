import sys,json,subprocess,tempfile
from pathlib import Path
r=Path(__file__).resolve().parents[1]
bad=[]
for name in ('valid','blank','duplicate','partial_alias','missing'):
 with tempfile.TemporaryDirectory() as tmp:
    d=Path(tmp);p=json.loads((r/'records/curator-proposals.json').read_text());t=p[0]
    if name=='blank':t['term_zh']=''
    if name=='duplicate':t['evidence_ids'].append('en-qcnn')
    if name=='partial_alias':t.update(aliases=['uantum'],alias_evidence_ids={'uantum':'en-qcnn'})
    if name=='missing':t['evidence_ids']=['unknown']
    (d/'input.json').write_text(json.dumps(p))
    subprocess.run([sys.executable,r/'scripts/run_cases.py','--input',r/'cases/C01/input.json','--proposals',d/'input.json','--out',d],check=True,capture_output=True)
    terms=json.loads((d/'terms.json').read_text());pending=json.loads((d/'pending.json').read_text())
    if any(x['topic']==t['topic'] for x in terms)!=(name=='valid') or any(x['topic']==t['topic'] for x in pending)==(name=='valid'):bad.append(name)
print(5-len(bad),'/ 5',bad)
sys.exit(int(bool(bad)))
