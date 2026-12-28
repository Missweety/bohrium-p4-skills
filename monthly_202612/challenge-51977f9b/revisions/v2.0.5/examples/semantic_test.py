#!/usr/bin/env python3
"""Same-input synthesis semantics and independent-study tests."""
from pathlib import Path
import argparse, copy, json, sys, tempfile
import selftest as t
ROOT = Path(__file__).resolve().parents[1]
INCREASE = "Lifetime increased with Ni loading up to 12 wt%."
NO_GAIN = "We found no lifetime gain above 8 wt% Ni loading."
MAY = "Ni loading lifetime may increase up to 12 wt%."
CONDITION = "Under hypoxia, Ni loading lifetime increased up to 12 wt%."
ASSOCIATION = "Ni loading lifetime was associated with increase up to 12 wt%."

# name, claim text, quote(s), expected accepted, special mode
MIXED="Ni loading lifetime increased up to 12 wt%; Cu loading lifetime decreased up to 8 wt%."
CASES = [
 ("same_clause", "Ni loading lifetime increased up to 12 wt%.", [MIXED], True, ""),
 ("borrowed_result", "Ni loading lifetime increased up to 8 wt%.", [MIXED], False, ""),
 ("wrong_unit", "Ni loading lifetime increased up to 12 mg.", [MIXED], False, ""),
 ("borrowed_direction", "Ni loading lifetime decreased up to 12 wt%.", [MIXED], False, ""),
 ("valid_v2", "Ni loading lifetime increased up to 12 wt%.", [INCREASE], True, ""),
 ("legacy_regression", "Ni loading lifetime increased up to 12 wt%.", [INCREASE], True, "legacy"),
 ("wrong_subject", "Ni loading lifetime increased up to 12 wt%.", [INCREASE], False, "wrong_subject"),
 ("wrong_metric", "Ni loading lifetime increased up to 12 wt%.", [INCREASE], False, "wrong_metric"),
 ("missing_subject", "Ni loading lifetime increased up to 12 wt%.", [INCREASE], False, "missing_subject"),
 ("negation_dropped", "Ni lifetime showed gain above 8 wt%.", [NO_GAIN], False, "ni_subject"),
 ("uncertainty_dropped", "Ni loading lifetime increased up to 12 wt%.", [MAY], False, ""),
 ("qualified_regression", "Ni loading lifetime may increase up to 12 wt%.", [MAY], True, ""),
 ("condition_dropped", "Ni loading lifetime increased up to 12 wt%.", [CONDITION], False, ""),
 ("condition_regression", "Under hypoxia, Ni loading lifetime increased up to 12 wt%.", [CONDITION], True, ""),
 ("causality_overstated", "Ni loading caused lifetime increase up to 12 wt%.", [ASSOCIATION], False, ""),
 ("multi_without_facets", "Ni loading lifetime evidence facets.", [INCREASE, MAY], False, ""),
 ("multi_with_facets", "Ni loading lifetime evidence facets.", [INCREASE, MAY], True, "facets"),
 ("contradictory_stances", "Ni loading lifetime findings are merged.", [INCREASE, NO_GAIN], False, "stances"),
 ("registered_conflict", "Ni loading lifetime findings conflict.", [INCREASE, NO_GAIN], True, "conflict"),
 ("study_count_wrong", "Ni loading lifetime increased up to 12 wt%.", [INCREASE], False, "count_two"),
 ("same_study_two_reports", "Ni loading lifetime reports differ.", [INCREASE, NO_GAIN], True, "same_study"),
 ("mapping_incomplete", "Ni loading lifetime increased up to 12 wt%.", [INCREASE], False, "incomplete"),
]


def run(skill, label, artifacts):
    details=[]
    for name,text,quotes,expected,mode in CASES:
        with tempfile.TemporaryDirectory() as td:
            d=Path(td); t.build_fixture(td)
            with (d/'materials/A.md').open('a',encoding='utf-8') as fh: fh.write('\n\n'+MAY+'\n\n'+CONDITION+'\n\n'+ASSOCIATION+'\n\n'+MIXED+'\n')
            with (d/'materials/B.md').open('a',encoding='utf-8') as fh: fh.write('\n\n'+NO_GAIN+'\n')
            records=json.loads((d/'records.json').read_text(encoding='utf-8'))
            for r in records: r['study_id']='S1' if mode=='same_study' else ('S1' if r['id']=='R1' else 'S2')
            if mode=='incomplete': records[1].pop('study_id',None)
            (d/'records.json').write_text(json.dumps(records),encoding='utf-8')
            old_script=t.ENTRY
            t.ENTRY=str(skill/'scripts/synthesis.py')
            p,_=t.run(['prepare','--input','materials','--protocol','protocol.json','--records','records.json','--out','frozen'],td)
            work=t.load(t.write_synthesis(str(d/'frozen'))); frozen=t.load(d/'frozen/sources.json')
            claim={'kind':'finding','text':text,'claim_schema_version':2,'subject':'Ni loading','metric':'lifetime','asserted_study_count':1,'evidence':[]}
            if mode=='legacy': claim.pop('claim_schema_version'); claim.pop('asserted_study_count')
            if mode=='wrong_subject': claim['subject']='Catalyst'
            if mode=='wrong_metric': claim['metric']='temperature'
            if mode=='missing_subject': claim['subject']=''
            if mode=='ni_subject': claim['subject']='Ni'
            if mode=='count_two': claim['asserted_study_count']=2
            if mode=='conflict': claim['asserted_study_count']=2
            if mode in {'same_study','conflict'}: claim['kind']='comparison' if mode=='same_study' else 'conflict'
            for i,quote in enumerate(quotes):
                para=next(p for p in frozen['paragraphs'] if p['quote']==quote)
                ev={'source_id':para['source_id'],'locator':para['locator'],'quote':quote,'sha256':para['sha256']}
                if mode in {'facets','same_study','stances','conflict'}:
                    ev['claim_text']=('Ni loading lifetime showed no gain above 8 wt%.' if quote==NO_GAIN else
                                      'Ni loading lifetime may increase up to 12 wt%.' if quote==MAY else
                                      'Ni loading lifetime increased up to 12 wt%.')
                    if quote==NO_GAIN: ev['subject']='Ni'
                if mode in {'stances','conflict'}: ev['stance']='support' if i==0 else 'refute'
                claim['evidence'].append(ev)
            # Facet-specific subject/metric are bound by the shared claim anchors; Ni is present in Ni loading.
            work['sections']=[{'heading':'SEMANTIC_CASE','claims':[claim]}]
            (d/'input.json').write_text(json.dumps(work),encoding='utf-8')
            proc,_=t.run(['assemble','--sources','frozen/sources.json','--work','input.json','--systematic','--out','out'],td)
            t.ENTRY=old_script
            result=t.load(d/'out/result.json'); flow=t.load(d/'out/flow.json')
            accepted=bool(result.get('evidence_matrix')) and not result.get('rejected')
            ok=proc.returncode==0 and accepted==expected
            if name=='same_study_two_reports': ok=ok and flow.get('included_studies')==1 and len(flow.get('study_report_groups') or [])==1
            if name=='mapping_incomplete': ok=ok and flow.get('study_mapping')=='incomplete' and 'included_studies' not in flow
            details.append({'case':name,'expected_accept':expected,'accepted':accepted,'pass':ok,'errors':result.get('errors')})
            dest=artifacts/label/name; dest.mkdir(parents=True,exist_ok=True)
            (dest/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=1),encoding='utf-8')
            (dest/'flow.json').write_text(json.dumps(flow,ensure_ascii=False,indent=1),encoding='utf-8')
    failed=[x['case'] for x in details if not x['pass']]
    report={'label':label,'passed':len(details)-len(failed),'total':len(details),'failed':failed,'cases':details}
    artifacts.mkdir(parents=True,exist_ok=True); (artifacts/(label+'.json')).write_text(json.dumps(report,ensure_ascii=False,indent=1),encoding='utf-8')
    print(label,'%d/%d'%(report['passed'],report['total']),'failed:',failed)
    return int(bool(failed))

if __name__=='__main__':
    ap=argparse.ArgumentParser(); ap.add_argument('--skill-dir',type=Path,default=ROOT); ap.add_argument('--label',default='candidate'); ap.add_argument('--artifacts',type=Path,default=ROOT/'artifacts/semantic'); a=ap.parse_args()
    raise SystemExit(run(a.skill_dir.resolve(),a.label,a.artifacts.resolve()))
