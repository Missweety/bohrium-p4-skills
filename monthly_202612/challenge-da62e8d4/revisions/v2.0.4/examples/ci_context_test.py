#!/usr/bin/env python3
"""Same-input CI and context-attribution tests through real run_case."""
from pathlib import Path
import argparse,json,os,subprocess as sp,sys,tempfile
ROOT=Path(__file__).resolve().parents[1]
CASES=[
 ('ci_consistent','The mean difference = 2.0 with 95% CI [0.5, 3.5], p = 0.0090.',['consistent']),
 ('ci_inconsistent','The mean difference = 2.0 with 95% CI [0.5, 3.5], p = 0.80.',['inconsistent']),
 ('ci_99','The mean difference = 2.0 with 99% CI [-0.575, 4.575], p = 0.0454.',['consistent']),
 ('ci_decrease','The mean difference = -2.0 with 95% CI [-3.5, -0.5], p = 0.0090, a decrease.',['consistent']),
 ('ci_wrong_direction','The mean difference = -2.0 with 95% CI [-3.5, -0.5], p = 0.0090, an increase.',['inconsistent']),
 ('ci_no_effect_conflict','The mean difference = 2.0 with 95% CI [0.5, 3.5], p = 0.0090, no effect.',['inconsistent']),
 ('ci_missing_estimate','The result had 95% CI [0.5, 3.5], p = 0.0090.',['not_checkable']),
 ('ci_invalid_bounds','The mean difference = 2.0 with 95% CI [3.5, 0.5], p = 0.0090.',['not_checkable']),
 ('ci_missing_p','The mean difference = 2.0 with 95% CI [0.5, 3.5].',['not_checkable']),
 ('group_switch','Treatment A gave z = 1.96, treatment B gave p = 0.80.',['not_checkable']),
 ('time_switch','At 24 h, z = 1.96, at 48 h, p = 0.80.',['not_checkable']),
 ('same_group','Treatment A gave z = 1.96, p = 0.05.',['consistent']),
 ('cross_sentence','Treatment A gave z = 1.96. Treatment B reported p = 0.02.',['not_checkable']),
 ('ci_scientific','The mean difference = 2e0 with 95% CI [5e-1, 3.5e0], p = 9.0e-3.',['consistent']),
 ('ci_invalid_confidence','The mean difference = 2.0 with 0% CI [0.5, 3.5], p = 0.0090.',['not_checkable']),
 ('ci_post_write_tamper','The mean difference = 2.0 with 95% CI [0.5, 3.5], p = 0.0090.',['consistent']),
]

base="mean difference = 2 with 95% CI [0.5, 3.5], p = 0.0090."
CASES.extend([(key,text,["not_checkable"]) for key,text in [
 ("asymmetric",base.replace("0.5","0.2")),("outside",base.replace("= 2","= 8")),
 ("bootstrap","bootstrap "+base),("one_side","one-sided "+base),
 ("changed_group","Group A "+base.replace("with","with group B")),
 ("changed_unit",base.replace("0090.","0090%."))]])
def run(skill,label,artifacts):
 details=[]
 for name,sentence,expected in CASES:
  with tempfile.TemporaryDirectory() as td:
   root=Path(td);inp,out,work=(root/x for x in ('input','out','work'));inp.mkdir();out.mkdir();work.mkdir()
   case=dict(case_id=name,synthetic=True,output_contract={'required':['case_id','status','answer','reproduction','evidence','sources','uncertainty','limits','change_log']})
   (inp/'case.json').write_text(json.dumps(case));(inp/'paper.md').write_text('# Synthetic CI fixture\n\n## Results\n\n'+sentence+'\n')
   proc=sp.run([sys.executable,'-B',skill/'scripts/run_case.py','--input',inp,'--output',out,'--work',work],capture_output=True,text=True,timeout=45,env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1'))
   result=json.loads((out/'result.json').read_text());checks=(result.get('reproduction') or {}).get('checks') or []
   actual=[c.get('verdict') for c in checks];ok=proc.returncode==0 and actual==expected and 'audit=True' in proc.stdout
   if name=='ci_post_write_tamper' and checks:
    checks[0]['computed_p']=0.5;(out/'result.json').write_text(json.dumps(result))
    audit=sp.run([sys.executable,'-B',skill/'scripts/audit_result.py','--result',out/'result.json','--doc',work/'doc.json'],capture_output=True,text=True,timeout=30)
    ok=ok and audit.returncode!=0
   details.append({'case':name,'expected':expected,'actual':actual,'pass':ok})
   dest=artifacts/label/name;dest.mkdir(parents=True,exist_ok=True)
   (dest/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=1),encoding='utf-8');(dest/'stdout.txt').write_text(proc.stdout+proc.stderr,encoding='utf-8')
 failed=[d['case'] for d in details if not d['pass']];report={'label':label,'passed':len(details)-len(failed),'total':len(details),'failed':failed,'cases':details}
 artifacts.mkdir(parents=True,exist_ok=True);(artifacts/(label+'.json')).write_text(json.dumps(report,ensure_ascii=False,indent=1),encoding='utf-8')
 print(label,'%d/%d'%(report['passed'],report['total']),'failed:',failed);return int(bool(failed))

if __name__=='__main__':
 ap=argparse.ArgumentParser();ap.add_argument('--skill-dir',type=Path,default=ROOT);ap.add_argument('--label',default='candidate');ap.add_argument('--artifacts',type=Path,default=ROOT/'artifacts/ci_context');a=ap.parse_args()
 raise SystemExit(run(a.skill_dir.resolve(),a.label,a.artifacts.resolve()))
