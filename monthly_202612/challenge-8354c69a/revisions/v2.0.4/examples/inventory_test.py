"""Check report status and byte consistency on small synthetic files."""
import os,sys,tempfile,json,subprocess
from pathlib import Path
root=Path(os.environ.get("SKILL_ROOT",Path(__file__).resolve().parents[1])).resolve()
sys.path.insert(0,str(root/'scripts'))
import run_case
checks=[]
with tempfile.TemporaryDirectory() as td:
 d=Path(td);m=d/'m';m.mkdir();p=m/'beam.csv';p.write_text("x,y\n1,5\n2,7\n3,9\n4,11\n")
 files=run_case.inventory(m,[])
 for j,obj in enumerate([{'case_id':'beam'},None,[],42]):
  case=d/'case.json';case.write_text(json.dumps(obj))
  out=d/str(j)
  r=subprocess.run([sys.executable,'-B',root/'scripts/run_case.py','--case',case,'--work',d/'work','--materials',m,'--out',out],capture_output=True)
  data=json.loads((out/'result.json').read_text()) if (out/'result.json').exists() else {}
  checks.append(r.returncode==0 and data.get('status')==('ok' if not j else 'partial'))
 if hasattr(run_case,'unchanged_inputs'):
  checks.append(run_case.unchanged_inputs(files))
  p.write_text(p.read_text().replace('11','12'))
  checks.append(not run_case.unchanged_inputs(files))
  p.unlink()
  checks.append(not run_case.unchanged_inputs(files))
 else:checks.extend([False]*3)
print(sum(checks),len(checks));assert all(checks)
