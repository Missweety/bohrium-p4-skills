"""Offline checks at the CLI boundary. All measurements are synthetic."""
import os,sys,tempfile,json,subprocess
from pathlib import Path
skill=Path(os.environ.get('SKILL_ROOT',Path(__file__).resolve().parents[1])).resolve()
header='Dose (uM),Viability (%),SEM (%)\n'
a=header+'10,61.50,1.2\n'
b=header+'10,78.25,2.1\n'
both={'A/run.csv':a,'B/run.csv':b}
desc='Viability at dose 10'
def run(files,fields):
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        inp=root/'input';inp.mkdir()
        for name,s in files.items():
            p=inp/name;p.parent.mkdir(exist_ok=True);p.write_text(s)
        (inp/'paper.md').write_text('# Synthetic report\n\nRead each measurement from its supplied table.\n')
        (inp/'case.json').write_text(json.dumps(dict(case_id='synthetic',output_contract=dict(required=['fields','parsed','evidence','coverage','status']))))
        (inp/'target-fields.json').write_text(json.dumps({'fields':[dict(field_id='f'+str(i),**v) for i,v in enumerate(fields)]}))
        subprocess.run([sys.executable,'-B',skill/'scripts/run_case.py','--input',inp,'--work',root/'work','--output',root/'out'],capture_output=True,check=True,timeout=20)
        return json.loads((root/'out/result.json').read_text())
tests={}
def check(name,test): tests[name]=bool(test)
def query(files,text=desc,**options):
    return run(files,[dict(description=text,**options)])
r=run(both,[dict(description=v,source_file='B/run.csv') for v in (desc,'SEM at dose 10')])
v,e=r['fields']
check('same_basename',v['value']=='78.25')
check('error_column',e['value']=='2.1')
check('row_source',any(x['file']=='B/run.csv' and set(x['fields'])=={'f0','f1'} for x in r['sources']))
check('column_provenance',v.get('column_index')==2 and e.get('column_index')==3 and v.get('source_file')=='B/run.csv')
check('table_paths',[t.get('source_file') for t in r['parsed']['tables']]==list(both))
check('real_audit',r['audit']['pass'])
check('table_id',query(both,table_id='tab.2')['fields'][0]['value']=='78.25')
for label,files,text,options in [
    ('duplicate_files',both,desc,{}),('missing_file',both,desc,dict(source_file='C/run.csv')),
    ('repeated_dose',{'a.csv':a+'10,44.7,0.1\n'},desc,{}),
    ('unit_mismatch',{'a.csv':a},desc+' mM',{}),('endpoint_mismatch',{'a.csv':a},'Absorbance at dose 10',{}),
    ('axis_mismatch',{'a.csv':a},'Viability at time 10',{}),
    ('uncertainty_missing',{'a.csv':'Dose (uM),Viability (%)\n10,1.0\n'},'SEM at dose 10',{}),
    ('range_is_not_exact',{'a.csv':header+'<10,61,1\n'},desc,{})]:
    r=query(files,text,**options)
    check(label,r['fields'][0]['status']=='extraction_failed' and r['status']=='partial' and r['fields'][0].get('value') is None)
for name,body,text,expected in [('zero','10,0,1',desc,'0'),('sci','1e1,0.20,1',desc,'0.20'),('micro','10,6.00,1',desc+' µM','6.00'),('precision','9007199254740992,4,1\n9007199254740993,5,2','Viability at dose 9007199254740993','5')]:
    row=query({'a.csv':header+body+'\n'},text)['fields'][0]
    check(name,row.get('value')==expected and row.get('status')=='reported')
bad=[k for k,v in tests.items() if not v]
print(sum(tests.values()),len(tests),bad)
sys.exit(bool(bad))
