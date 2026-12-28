"""Produce a source-linked reading of a comparison. Never pool reports."""
from decimal import Decimal
import re

def render(comp, issues=()):
    docs=comp.get('documents',[])
    subset=set(comp.get('comparable_subset',[]))
    rows=comp.get('rows',[])
    limits=list(issues)
    for check,info in comp.get('comparability',{}).items():
        if info['status']!='comparable':
            limits.append(check+' — '+info['reason'])
    identity=comp.get('independence',{})
    if identity.get('study_mapping')!='complete' or identity.get('duplicate_report_groups'):
        limits.append(identity.get('note','研究身份需复核'))
    limits.append('仅按所给材料进行逐项对照，不汇总效应，也不从数值差异推断因果。')
    if len(docs)<2:
        limits.append('可读文档不足两篇，无法跨文档比较。')
    # Differences in supplied conditions rule out a like-for-like contrast.
    conditions={'ph','contact_time','temperature','dataset','dataset_version','baseline',
                'sample_size','dose','dataset_name','material','task','test_set','metric','budget','protocol','cohort','control','timepoint','dosage','pollutant','adsorbent','split','duration'}
    different=[str(r['field_id']) for r in rows if str(r['field_id']).lower() in conditions
               and (r['relation']!='agree' or len(r['cells'])!=len(docs)
                    or any(c['status']!='reported' for c in r['cells'].values()))]
    if different:
        limits.append('以下条件不同或不完整，需分列查看：'+'、'.join(different))
    lines=[]
    for row in rows:
        fid=str(row['field_id'])
        cells=row['cells']
        evidence=[]
        for d in docs:
            key=d['source_document_id'];c=cells.get(key,{})
            if c.get('status')=='reported' and c.get('paragraph_id') and c.get('quote'):
                evidence.append(f"{key} {c['value']}{c.get('unit') or ''} [{c['paragraph_id']}]")
            else:
                state={'not_reported':'未报告','source_conflict':'来源冲突','extraction_failed':'抽取失败'}.get(c.get('status'),'缺少依据')
                evidence.append(key+' '+state)
                limits.append(fid+' / '+key+' '+state)
        line=fid+'：'+'，'.join(evidence)
        if row['relation']=='unit_mismatch':
            line+='。单位不同，不能直接比较。'
        elif row['relation']=='single_source':
            line+='。只有一个来源报告。'
        elif row['relation']=='agree':
            line+='。已报告的取值一致。'
        elif row['relation']=='differ':
            pair=sorted(cells.items(),key=lambda x:x[0])
            allowed=(not issues and not different and len(docs)==len(pair)==2
                and set(cells)==subset and identity.get('independent_studies')==2
                and all(c.get('status')=='reported' and c.get('unit') and c.get('quote')
                        and c.get('paragraph_id') and c.get('comparator') in (None,'','=','==')
                        and re.fullmatch(r'[+-]?(?:\d+(?:\.\d+)?|\.\d+)',str(c.get('value'))) for _,c in pair)
                and all(len({str(c.get(k) or '').strip() for _,c in pair})==1
                        for k in ('unit','statistic','experimental_condition')))
            if allowed:
                (da,a),(db,b)=pair
                delta=Decimal(str(a['value']))-Decimal(str(b['value']))
                unit='个百分点' if a['unit']=='%' else a['unit']
                line+=f"。按同单位原值计算，{da} − {db} = {delta:f} {unit}。差异原因尚待核实。"
            else:
                line+='。分列报告，暂不计算差值。'
        lines.append(line)
    return '\n'.join(lines),list(dict.fromkeys(limits))

def bind(rows, tiers):
    sources={}
    for row in rows:
        did,loc=row.get('source_document_id'),row.get('paragraph_id')
        if row.get('status')!='reported' or not loc or not did: continue
        ref=sources.setdefault((did,loc),dict(file=row.get('document_file') or did,
            locator=loc,fields=[],tier=tiers.get(did,'unknown'),source_document_id=did))
        if row.get('field_id') not in ref['fields']:
            ref['fields'].append(row.get('field_id'))
    return list(sources.values())
