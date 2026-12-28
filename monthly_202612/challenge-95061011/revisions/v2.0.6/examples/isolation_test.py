"""Synthetic multi-document isolation, missingness and comparability checks."""
import copy,csv,json,os,subprocess,sys,tempfile
from pathlib import Path
root=Path(os.environ.get("SKILL_ROOT",Path(__file__).resolve().parents[1])).resolve()
sys.path.insert(0,str(root/'scripts'))
import compare_docs as comp
def doc(k,study,value):
    return dict(source_document_id=k,study_id=study,report_id='R'+k,file=k+'.md',
                doc=dict(text='Measured capacity was %s units.'%value))
def field(k,v):
    return dict(source_document_id=k,field_id="capacity",status="reported",value=v,
                quote='Measured capacity was %s units.'%v,paragraph_id="p.1",unit='units')
docs=[doc('A','S1',13),doc('B','S2',15)]
work=dict(comparability_checks=['task','units'])
cases=[]
def check(label,ok):cases.append((label,bool(ok)))
def build(lhs,rhs,studies=('S1','S2'),mutate=None):
    pair=copy.deepcopy(docs)
    for d,s in zip(pair,studies):d['study_id']=s
    if mutate:mutate(pair)
    return comp.build(work,pair,dict(A=[lhs],B=[rhs]))
a=field('A',13); b=field('B',13)
def compare(l,r):return build(l,r)['rows'][0]['relation']
check('equal',compare(a,b)=='agree')
check('same_number_different_statistic',compare(dict(a,statistic='median'),dict(b,statistic='mean'))!='agree')
check('different_condition',compare(dict(a,experimental_condition='10 K'),dict(b,experimental_condition='20 K'))!='agree')
check('missing_condition',compare(dict(a,experimental_condition='10 K'),b)!='agree')
check('unit_conflict',compare(a,dict(b,unit='kg'))=='unit_mismatch')
check('zero_not_missing',compare(field('A',0),field('B','0'))=='agree')
check('different_labels',compare(field('A','Type 1'),field('B','Group 1'))!='agree')
check('big_integer_precision',compare(field('A','9007199254740992'),field('B','9007199254740993'))!='agree')
for s in [None,' ','N/A','unknown']:
    out=build(a,b,('S1',s))
    check('mapping_'+str(s),out.get('independence',{}).get('study_mapping')=='incomplete' and out['rows'][0].get('evidence_scope')!='same_study_reports')
check('same_study',build(a,b,(' S1 ','S1')).get('independence',{}).get('independent_studies')==1)
check('two_studies',build(a,b).get('independence',{}).get('independent_studies')==2)
check('report_collision',build(a,b,mutate=lambda d:d[1].update(report_id='RA')).get('independence',{}).get('study_mapping')=='incomplete')
with tempfile.TemporaryDirectory() as tmp:
    p=Path(tmp)
    comp.build(work,docs,dict(A=[field('A',0)],B=[b]),out_dir=tmp)
    with (p/'comparison_matrix.csv').open() as f:check('zero_csv',next(csv.DictReader(f))['A.value']=='0')
    rows=[dict(field('A',8),needs_review=True),field('B',15)]
    result=dict(fields=rows,parsed={'fields':rows},comparison=comp.build(work,docs,dict(A=[rows[0]],B=[rows[1]])))
    for name,payload in [('docs',dict(documents=docs)),('verdict',dict(fields={'capacity':a})),('result',result)]:
        (p/name).write_text(json.dumps(payload))
    cmd=[sys.executable,'-B',root/'scripts/review_fields.py','--docset',p/'docs','--result',p/'result','--verdicts',p/'verdict','--out',p/'updated','--no-audit']
    r=subprocess.run(cmd,capture_output=True)
    updated=json.loads((p/'updated').read_text()) if (p/'updated').exists() else {}
    check('reviewed_source',r.returncode==0 and updated['fields'][0]['value']==13)
    check('preserve_peer',updated.get('fields',[{},{}])[1]==rows[1])
    check('preserve_peer_copy',updated.get('parsed',{}).get('fields',[{},{}])[1]==rows[1])
    check('matrix_refresh',updated.get('comparison',{}).get('matrix',{}).get('A',{}).get('capacity',{}).get('value')==13)
    check('keep_peer_matrix',updated.get('comparison',{}).get('matrix',{}).get('B',{}).get('capacity',{}).get('value')==15)
    with (p/'comparison_matrix.csv').open() as f:
        line=next(csv.DictReader(f))
        check('refresh_csv',line['A.value']=='13' and line['B.value']=='15')
    (p/'docs').write_text(json.dumps(dict(documents=docs+[docs[0]])))
    r=subprocess.run(cmd,capture_output=True)
    check('duplicate_doc_id',r.returncode==1 and b'rejected=1' in r.stdout)
failed=[k for k,v in cases if not v]
print(len(cases)-len(failed),len(cases),failed)
sys.exit(bool(failed))
