"""Synthetic screening cases using prepare and assemble."""
from pathlib import Path
import tempfile,json,copy
import selftest as t

def test():
 with tempfile.TemporaryDirectory() as td:
    d=Path(td)
    t.build_fixture(td)
    p,_=t.run(['prepare','--input','materials','--protocol','protocol.json','--records','records.json','--out','frozen'],td)
    assert p.returncode==0
    orig=t.load(t.write_synthesis(str(d/'frozen')))
    failed=[]
    cases=['valid','reason','quality','basis','judgment','forged','other_record','hash','duplicate','bad_claim','bad_gap','missing_fulltext']
    for name in cases:
        tpl=copy.deepcopy(orig)
        r=tpl['decisions'][0]
        if name=='reason':r['reason']='  '
        if name=='quality':r['quality']=[]
        if name=='basis':r['quality'][0]['basis']=' '
        if name=='judgment':r['quality'][0]['judgment']=' '
        if name=='forged':r['evidence'][0]['quote']='Absent from document'
        if name=='other_record':r['quality'][0]['evidence']=tpl['decisions'][1]['evidence']
        if name=='hash':r['evidence'][0]['sha256']='bad'
        if name=='duplicate':tpl['decisions'].append(copy.deepcopy(r))
        if name=='bad_claim':tpl['sections'][0]['claims'][0]['evidence'][0]['quote']='invented'
        if name=='bad_gap':tpl['gaps'][0]['evidence'][0]['quote']='invented'
        if name=='missing_fulltext':r['fulltext']='unretrieved'
        (d/'input.json').write_text(json.dumps(tpl))
        p,_=t.run(['assemble','--sources','frozen/sources.json','--work','input.json','--systematic','--out',name],td)
        out=d/name
        res=t.load(out/'result.json')
        flow=t.load(out/'flow.json')
        md=(out/'review.md').read_text()
        evidence=t.load(out/'evidence-matrix.json')
        ids={x['evidence']['source_id'] for x in evidence}
        eligible=name in ('valid','bad_claim','bad_gap')
        keep_a=name in ('valid','bad_gap')
        ok=(flow['closed'] and flow['included_reports']==(2 if eligible else 1)
            and ('A 报告 1200' in md)==keep_a and ('A.md' in ids)==keep_a
            and ('8–12 wt%' in md)==(name in ('valid','bad_claim'))
            and 'B 报告烧结' in md and 'B.md' in ids
            and (res['status']=='success')==(name=='valid'))
        if not ok:failed.append(name)
    print(len(cases)-len(failed),'/',len(cases),failed)
    return bool(failed)

if __name__=='__main__':raise SystemExit(test())
