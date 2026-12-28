"""Synthetic load traces exercise the CLI, including incompatible scales."""
import json,sys,tempfile,os,subprocess
from pathlib import Path
from xml.etree import ElementTree as ET
root=Path(os.getenv("SKILL_ROOT",Path(__file__).resolve().parents[1])).resolve()
checks=[]
def run(t,case,sources):
 d=Path(t);m=d/'in';m.mkdir()
 for name,body in sources.items():(m/name).write_text(body)
 (d/'case.json').write_text(json.dumps(dict(case_id='beam-test',**case)))
 subprocess.run([sys.executable,'-B',root/'scripts/run_case.py','--case',d/'case.json','--materials',m,'--work',d/'work','--out',d/'out'],check=True,capture_output=True)
 return json.loads((d/'out/result.json').read_text()),(d/'out/report.md').read_text()
data="specimen_id,displacement_mm,force_N\n"+"".join(f"A&B,{x},{2*x+3}\n" for x in range(10))
with tempfile.TemporaryDirectory() as t:
 a,b=run(t,{},{"beam.csv":data})
 p=Path(t)/'out'/'representative.svg'
 xml=ET.parse(p).getroot() if p.is_file() else None
 label=' '.join(xml.itertext()) if xml is not None else ''
 checks.extend([a['status']=='ok',a['metrics'][0]['slope']==2,a['metrics'][0]['peak_row']==11,a.get('artifacts',{}).get('representative.svg')=='representative.svg','representative.svg' in b,all(k in label for k in ('A&B','displacement_mm','force_N')),a.get('independent_check',{}).get('slope')==2,a.get('independent_check',{}).get('peak_row')==11])
with tempfile.TemporaryDirectory() as t:
 a,b=run(t,{'x_column':'displacement_mm','y_column':'invalid'},{"beam.csv":data})
 checks.extend([a['status']!='ok',not a['metrics'],'invalid' in str(a['uncertainty'])])
with tempfile.TemporaryDirectory() as t:
 a,b=run(t,{'output_contract':{'required':['metrics','unknown_requested']}},{"beam.csv":data})
 checks.extend([a['status']=='partial',a.get('unknown_requested') is None,'partial' in b,'unknown_requested' in b])
with tempfile.TemporaryDirectory() as t:
 m="specimen_id,displacement_mm,force_N\n"+"".join(f"S{i},{x},{(1+i/100)*x}\n" for i in range(9) for x in range(6))
 a,b=run(t,{},{"load.csv":m,"other.csv":data.replace('force_N','force_mN').replace('21\n','21000\n')})
 checks.extend([len(a['metrics'])==10,not any(v['type']=='specimen_outlier' for v in a['anomalies']),len(a.get('curve_cohorts',[]))==2,'force_mN' in b and 'force_N' in b])
with tempfile.TemporaryDirectory() as t:
 a,b=run(t,{},{"gap.csv":data.replace(',4,11',',4,')})
 checks.extend([a['metrics'][0]['missing_rows']==[6],a['metrics'][0]['auc_norm'] is None,a['status']=='partial'])
print(sum(checks),len(checks),[i for i,v in enumerate(checks) if not v]);assert all(checks)
