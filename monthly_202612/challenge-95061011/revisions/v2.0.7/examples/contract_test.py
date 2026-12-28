"""Synthetic, independently constructed end-to-end tests for a multi-report comparison."""
from pathlib import Path
import json, csv, sys, subprocess, os, tempfile
tmp=tempfile.TemporaryDirectory()
base=Path(tmp.name)
root=Path(os.environ.get("SKILL_ROOT",Path(__file__).resolve().parents[1])).resolve()
def write(p,k): p.write_text(json.dumps(k,ensure_ascii=False,indent=2),encoding='utf8')
def read(p): return json.loads(p.read_text(encoding='utf8'))
tests={}
for name in ['complete','one_missing','no_answer_slot','materials','reverse','embedded','condition','same','different_pollutant','manual','nospec']:
 d=base/name
 inp=d/'input'
 inp.mkdir(exist_ok=True,parents=True)
 out=d/'output'
 work=d/'work'
 prefix='materials/' if name=='materials' else ''
 required=['case_id','status','fields','comparison','sources','uncertainty','change_log']
 if name!='no_answer_slot':required+=['answer','limits']
 write(inp/'case.json',dict(case_id=name,output_contract=dict(required=required)))
 question='Compare Pb(II) removal efficiency for the two independent experiments at 60 minutes. State each value, the difference in percentage points and the conditions under which it was measured. Do not pool the studies.'
 (inp/'task.md').write_text(question)
 order=dict(research_question=question,comparability_checks=['task','metric','units','pollutant'],documents=[])
 for suffix,rate in [('A','84.2'),('B','73.1')]:
  file=prefix+'study-'+suffix+'.md'
  order['documents'].append(dict(file=file,source_document_id='Doc-'+suffix,study_id='Study-'+suffix,report_id='Report-'+suffix))
  if suffix=='B' and name=='one_missing':continue
  paper=inp/file
  paper.parent.mkdir(exist_ok=True)
  paper.write_text('# Removal of Pb(II) using activated carbon (synthetic report '+suffix+')\n\n## Methods\n\nActivated carbon was used as the adsorbent. All experiments were conducted at pH 7.0 with a contact time of 60 min.\n\n## Results\n\nThe removal efficiency was '+rate+' % after 60 min of contact.\n')
 if name=='condition' or name=='different_pollutant':
  path=inp/'study-B.md'
  path.write_text(path.read_text().replace('pH 7.0','pH 8.0') if name=='condition' else path.read_text().replace('Pb(II)','Cd(II)'))
 if name=='same':order['documents'][1]['study_id']='Study-A'
 if name=='reverse': order['documents'].reverse()
 write(inp/(prefix+'comparison-workorder.json'),order)
 write(inp/(prefix+'target-fields.json'),dict(fields=[dict(field_id='removal_efficiency',description='removal efficiency percent'),dict(field_id='ph',description='solution pH'),dict(field_id='contact_time',description='contact time in min')]))
 flags=[]
 spec=inp/(prefix+'target-fields.json')
 if name in ('embedded','manual','nospec'):
  if name=='embedded':
   order['common_fields']=read(spec)['fields']
   write(inp/'comparison-workorder.json',order)
  if name=='manual':
   write(d/'manual.json',read(spec));flags=['--fields',d/'manual.json']
  spec.unlink()
 proc=subprocess.run([sys.executable,'-B',root/'scripts/run_case.py','--input',inp,'--output',out,'--work',work,*flags],text=True,capture_output=True,timeout=20,env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1'))
 result=read(out/'result.json') if (out/'result.json').exists() else dict(status='no output',sources=[]);rows=result.get('fields') or []
 if isinstance(rows,dict):rows=rows.get('fields',[])
 audit_errors=result.get('audit',{}).get('errors',[])
 failures=next((c['failures'] for c in result.get('audit',{}).get('checks',[]) if c['id']=='A4'),[])
 sheet=read(work/'review_sheet.json')['fields'] if (work/'review_sheet.json').is_file() else []
 found={(item.get('source_document_id'),f) for item in result['sources'] for f in item.get('fields',[])}
 required_fields={(r.get('source_document_id'),r.get('field_id')) for r in rows if r.get('status')=='reported'}
 summary=dict(audit_errors=audit_errors,quote_failures=failures,review_count=len(sheet),lost_sources=sorted(required_fields-found),subset=result.get('comparison',{}).get('comparable_subset'),status=result.get('status'),answer=result.get('answer'),limits=result.get('limits'),audit=(result.get('audit') or {}).get('pass'),unresolved=result.get('uncertainty',{}).get('unresolved',[]),counts=len(rows),values=[(r.get('source_document_id'),r.get('field_id'),r.get('value')) for r in rows],stderr=proc.stderr[-300:])
 print(name,summary['subset'],summary['counts'],summary['review_count'],summary['lost_sources'],[e['code'] for e in audit_errors])
 tests[name]=summary
data=tests
tests={}
for name in ('complete','reverse','no_answer_slot','materials'):
 r=data[name]
 got={(d,f):v for d,f,v in r['values']}
 tests[name+'.extract']=len(got)==6 and got.get(('Doc-A','removal_efficiency'))=='84.2' and got.get(('Doc-B','removal_efficiency'))=='73.1'
 tests[name+'.sources']=len(got)==6 and not r['lost_sources']
 tests[name+'.review']=r['review_count']==6
 tests[name+'.quotes']=r['counts']==6 and not r['quote_failures']
 tests[name+'.audit']=r['audit'] is True
 if name!='no_answer_slot':
  tests[name+'.answer']=bool(r['answer']) and all(v in str(r['answer']) for v in ('84.2','73.1','11.1')) and 'answer' not in r['unresolved']
  tests[name+'.limits']=bool(r['limits']) and 'limits' not in r['unresolved']
r=data['one_missing']
tests['missing.no_invention']=r['status'] in ('partial','failed') and not r['subset'] and '73.1' not in str(r['answer']) and '11.1' not in str(r['answer'])
for name in ('embedded','manual'):
 tests[name+'.value']=data[name]['audit'] and '11.1' in str(data[name]['answer']) and data[name]['counts']==6
for name in ('same','condition','different_pollutant'):
 answer=str(data[name]['answer'])
 tests[name+'.separate']='11.1' not in answer and '73.1' in answer and '84.2' in answer
tests['nospec.partial']=data['nospec']['status']!='success'
test=base/'complete'
res=read(test/'output/result.json')
sys.path.insert(0,str(root/'scripts'))
from audit_result import audit
def accepted(r):
 return audit(r,read(test/'input/case.json'),{},read(test/'work/docset.json'))['pass']
tests['audit_full']=accepted(res)
res['answer']=str(res.get('answer')).replace('11.1','14.8')
tests['wrong_delta']=tests['audit_full'] and not accepted(res)
res=read(test/'output/result.json')
res['fields'][3]['candidates'][0]['source_document_id']='Doc-A'
tests['wrong_doc']=tests['audit_full'] and not accepted(res)
print(sum(map(bool,tests.values())),len(tests),[k for k,v in tests.items() if not v])
sys.exit(0 if all(tests.values()) else 1)
