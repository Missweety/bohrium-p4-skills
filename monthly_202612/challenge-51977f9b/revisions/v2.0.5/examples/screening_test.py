"""Offline synthetic end-to-end checks. SKILL_ROOT selects the implementation."""
from pathlib import Path
import os, copy, json, tempfile
import selftest as t

root = Path(os.environ.get('SKILL_ROOT',Path(__file__).resolve().parents[1])).resolve()
t.ENTRY = str(root/'scripts/synthesis.py')
checks={}
def put(p,x):
    p.write_text(json.dumps(x,ensure_ascii=False),encoding='utf-8')

with tempfile.TemporaryDirectory() as td:
    d=Path(td)
    t.build_fixture(td)
    records=t.load(d/'records.json')
    records[0]['study_id']='T1'
    records[1]['study_id']=' T1 '
    put(d/'records.json',records)
    p,_=t.run(['prepare','--input','materials','--protocol','protocol.json','--records','records.json','--out','frozen'],td)
    assert p.returncode==0
    base=t.load(t.write_synthesis(str(d/'frozen')))
    source=t.load(d/'frozen/sources.json')
    def run(w,s=source):
        put(d/'work.json',w)
        put(d/'manifest.json',s)
        p,_=t.run(['assemble','--sources','manifest.json','--work','work.json','--systematic','--out','out'],td)
        out=d/'out'
        return (t.load(out/'result.json'),t.load(out/'flow.json'),t.load(out/'evidence-matrix.json'),
                (out/'review.md').read_text(encoding='utf-8'),t.load(out/'validation.json'))
    result,flow,matrix,md,v=run(base)
    checks['valid']=v['passed'] and flow['closed'] and len(matrix)==4 and flow['included_reports']==2
    checks['groups']=flow['included_studies']==1 and len(flow['study_report_groups'])==1
    checks['matrix_ids']=all(x['study_ids']==['T1'] for x in matrix)
    checks['quality_render']='纳入证据与质量' in md and '未给重复次数' in md and 'B.md' in md
    checks['gap_source']=result.get('gaps')==base['gaps'] and any('8–12 wt%' in x and 'A.md' in x and 'text/para.3' in x for x in md.splitlines())
    for stage in ['title','fulltext']:
        for error in ['valid','unknown','quote','blank','other','repeat']:
            w=copy.deepcopy(base)
            w['sections'][0]['claims'].pop()
            dec=w['decisions'][1]
            if stage=='title':
                dec.update(title_abstract='exclude',fulltext='not_applicable')
            else:
                dec.update(fulltext='exclude')
            dec.update(reason='无指定对照 | 证据不足',quality=[],criterion='C1')
            if error=='unknown':dec['criterion']='E3'
            if error=='quote':dec['evidence'][0]['quote']='invented'
            if error=='blank':dec['reason']=' '
            if error=='other':dec['evidence']=w['decisions'][0]['evidence']
            if error=='repeat':w['decisions'].append(copy.deepcopy(dec))
            res,flow,matrix,md,v=run(w)
            ok=flow['closed'] and flow['included_reports']==1 and all(x['evidence']['source_id']=='A.md' for x in matrix)
            if error=='valid':
                ok=ok and v['passed'] and flow.get(stage+'_excluded')==1
                checks[stage+'_trace']='排除理由' in md and '无指定对照 \\| 证据不足' in md and 'B.md' in md
            else:
                ok=ok and not v['passed'] and flow.get(stage+'_excluded',0)==0 and flow.get(stage+'_pending')==1 and '排除理由' not in md
            checks[stage+'_'+error]=ok
    w=copy.deepcopy(base)
    w['decisions'][1].update(fulltext='unretrieved',quality=[],evidence=[],reason='全文尚不可得')
    w['sections'][0]['claims'].pop()
    _,flow,_,md,v=run(w)
    checks['missing']=v['passed'] and flow['closed'] and flow['fulltext_unretrieved']==1 and '全文尚不可得' in md
    for name in ['protocol','quote','study','work','missing_key']:
        run(base)
        s=copy.deepcopy(source)
        w=copy.deepcopy(base)
        if name=='protocol':s['protocol']['criteria']['C1']='other'
        if name=='quote':
            s['paragraphs'][1]['quote']='replaced text'
            w['sections'][0]['claims'][0]['evidence'][0]['quote']='replaced text'
            w['decisions'][0]['evidence'][0]['quote']='replaced text'
            w['decisions'][0]['quality'][0]['evidence'][0]['quote']='replaced text'
        if name=='study':s['records'][0]['study_id']='T2'
        if name=='work':w['manifest_sha256']='wrong'
        if name=='missing_key':w.pop('manifest_sha256',None)
        res,flow,matrix,md,v=run(w,s)
        checks['changed_'+name]=not v['passed'] and not matrix and not flow.get('closed') and 'B 报告烧结' not in md
    w=copy.deepcopy(base)
    s=copy.deepcopy(source)
    w.pop('manifest_sha256',None);s.pop('manifest_sha256',None)
    res,flow,matrix,md,v=run(w,s)
    checks['legacy']=v['passed'] and len(matrix)==4 and flow['closed']
bad=[k for k,v in checks.items() if not v]
print(len(checks)-len(bad),len(checks),bad)
raise SystemExit(bool(bad))
