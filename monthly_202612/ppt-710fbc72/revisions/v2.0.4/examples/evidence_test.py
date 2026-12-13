"""Run after examples/selftest.py in the same checkout."""
import json, subprocess, sys, tempfile
from pathlib import Path
root=Path(__file__).resolve().parents[1]
base=root/'examples/_out'
work=base/'work'
template=(root/'scripts/template_fit.py').exists()
raw=(work/'corpus.txt').read_text()
results={}
def run(args,report,ok,standalone=False):
    p=subprocess.run([sys.executable,'-B',*args],cwd=root,capture_output=True,text=True,timeout=20)
    if not report.exists():
        raise RuntimeError(p.stdout[-250:]+p.stderr[-250:])
    data=json.loads(report.read_text())
    if standalone:
        return data['total']==1 and (data['verdict']=='pass')==ok and p.returncode==int(not ok)
    if data['ok']!=ok or p.returncode!=int(not ok):
        print('unexpected',p.returncode,str(data)[:130])
        return False
    return ok or any((x.get('check')=='source_quote' if template else x.get('id')=='slide2.evidence1' and not x['ok']) and x['level']=='error' for x in data['checks'])
for name,src,other,duplicate,fake,ok in [
 ('basic','','misc/other.md',False,False,True),
 ('filename','paper.md','misc/other.md',False,False,True),
 ('wrong','misc/other.md','misc/other.md',False,False,False),
 ('missing','absent.md','misc/other.md',False,False,False),
 ('ambiguous','paper.md','alt/paper.md',False,False,False),
 ('duplicate','','misc/other.md',True,False,False),
 ('specific','paper.md','misc/other.md',True,False,True),
 ('invented','paper.md','misc/other.md',False,True,False)]:
    with tempfile.TemporaryDirectory() as tmp:
        out=Path(tmp)
        spec=json.loads((base/'deck_spec.json').read_text())
        item=spec['slides'][1]['evidence'][0]
        if src:item['source_path']=src
        if fake:item['quote']='This quotation was never in the input.'
        corpus=out/'corpus.txt'
        corpus.write_text(raw+'\n===== FILE: '+other+' =====\n'+(item['quote'] if duplicate else 'Unrelated material.')+'\n')
        path=out/'input.json'
        path.write_text(json.dumps(spec))
        args=['scripts/template_fit.py' if template else 'scripts/deck_plan.py','check','--spec',path,'--out',out,'--case',base/('input/case.json' if template else 'case.json')]
        args+=['--profile',work/'template_profile.json'] if template else ['--paper',work/'paper.json','--corpus',corpus]
        results[name]=run(args,out/('compliance.json' if template else 'deck_check.json'),ok)
for name,quote,ok in [('map','Measured level was 130 units.',True),('substring','30 units.',False),
                      ('negative','2.5 was the estimate',False),('space','Measured  level was 130 units.',True),
                      ('short','130',False),('whole','Table A',True)]:
    with tempfile.TemporaryDirectory() as tmp:
        out=Path(tmp)
        corpus=out/'corpus.txt'
        corpus.write_text('===== FILE: paper.md =====\nMeasured level was 130 units.\n-2.5 was the estimate\nTable A\n')
        path=out/'quotes.json'
        ev=[dict(quote=quote,source_path='paper.md')]
        path.write_text(json.dumps({'evidence_map':ev} if name=='map' else ev))
        report=out/'report.json'
        results[name]=run(['scripts/quote_check.py','--corpus',corpus,'--evidence',path,'--out',report],report,ok,True)
print(sum(results.values()),'/',len(results),'failed:',[k for k,v in results.items() if not v])
sys.exit(int(not all(results.values())))
