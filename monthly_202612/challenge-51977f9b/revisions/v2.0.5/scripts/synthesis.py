#!/usr/bin/env python3
"""Bind an authored research synthesis to a frozen protocol and actual source paragraphs."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import unicodedata
import xml.etree.ElementTree as ET
import zipfile

from evidence_semantics import audit_support

SUPPORTED = {'.pdf', '.docx', '.md', '.txt', '.tex', '.json', '.csv', '.tsv', '.bib', '.ris'}
ROOT_SKIP = {'case.json', 'task.md', 'resources.yaml', 'readme.md'}
CONTRACT_KEYS = ('output_contract', 'output_contracts', 'required_output_fields',
                 'required_fields', 'result_contract', 'output_fields', 'contract')
ALIAS_FIELDS = {
    'researchproduct': 'review', 'review': 'review', 'report': 'review', 'reviewmd': 'review',
    'synthesis': 'review', 'draft': 'review', 'reviewtext': 'review', 'systematicreview': 'review',
    'evidence': 'evidence_matrix', 'matrix': 'evidence_matrix', 'evidencetable': 'evidence_matrix',
    'screeningdecisions': 'screening', 'screeningrecords': 'screening', 'decisions': 'screening',
    'screeninglog': 'screening', 'uncertainties': 'uncertainty', 'changelog': 'change_log',
    'prisma': 'flow', 'prismaflow': 'flow', 'searchflow': 'flow', 'searchstrategy': 'protocol',
    'protocol': 'protocol', 'sourcefiles': 'sources', 'sourcelist': 'sources',
    'artifacts': 'deliverables', 'files': 'deliverables',
}

def save(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_suffix(path.suffix+'.tmp')
    temp.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    temp.replace(path)

def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()

def _plausible(text):
    sample=text[:4000]
    if not sample:return True
    bad=sum(1 for ch in sample if (ord(ch)<32 and ch not in '\n\r\t') or ch=='\ufffd')
    return bad/len(sample)<0.05

def read_text(path):
    """Decode a local material or JSON file; real corpora mix UTF-8, BOM, UTF-16 and GBK."""
    data=Path(path).read_bytes()
    if data.startswith((b'\x00\x00\xfe\xff',b'\xff\xfe\x00\x00')):
        return data.decode('utf-32'),'utf-32'
    if data.startswith((b'\xff\xfe',b'\xfe\xff')):
        return data.decode('utf-16'),'utf-16'
    if data.startswith(b'\xef\xbb\xbf'):
        return data[3:].decode('utf-8','replace'),'utf-8-sig'
    try:return data.decode('utf-8'),'utf-8'
    except UnicodeDecodeError:pass
    try:
        text=data.decode('gb18030')
        if _plausible(text):return text,'gb18030'
    except UnicodeDecodeError:pass
    return data.decode('utf-8','replace'),'utf-8-replace'

def load_json(path,label):
    try:text,enc=read_text(path)
    except OSError as exc:raise ValueError(f'{label} file is unreadable ({Path(path).name}): {exc.strerror}')
    text=text.lstrip('\ufeff')
    try:return json.loads(text),enc
    except json.JSONDecodeError as exc:
        raise ValueError(f'{label} is not valid JSON ({Path(path).name}), line {exc.lineno} '
                         f'column {exc.colno}: {exc.msg}')

def norm_rel(value):
    s=str(value).replace('\\','/').strip()
    while s.startswith('./'):s=s[2:]
    return unicodedata.normalize('NFC',s).lstrip('/')

def criterion_text(value):
    """Operational definition of one inclusion/exclusion criterion."""
    if isinstance(value,str):return value.strip()
    if isinstance(value,dict):
        for key in ('definition','text','description','rule','criteria'):
            if isinstance(value.get(key),str) and value[key].strip():return value[key].strip()
    return ''

def _pdf_pdftotext(path):
    if not shutil.which('pdftotext'):raise RuntimeError('pdftotext unavailable')
    p=subprocess.run(['pdftotext','-layout',str(path),'-'],capture_output=True,timeout=180)
    if p.returncode:
        msg=(p.stderr.decode('utf-8','replace').strip().splitlines() or ['unknown error'])[-1]
        raise RuntimeError('pdftotext exit %d: %s'%(p.returncode,msg))
    data=p.stdout.decode('utf-8','replace').split('\f')
    if data and not data[-1].strip():data.pop()
    return [(f'p.{i}',t) for i,t in enumerate(data,1)]

def _pdf_pypdf(path):
    try:
        from pypdf import PdfReader
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError('pypdf unavailable: %s'%type(exc).__name__)
    try:
        reader=PdfReader(str(path))
        return [(f'p.{i}',page.extract_text() or '') for i,page in enumerate(reader.pages,1)]
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError('pypdf failed: %s: %s'%(type(exc).__name__,exc))

def read_pages(path):
    """Return ([(locator,text)], extraction metadata) for one material file."""
    suffix=path.suffix.lower()
    if suffix=='.pdf':
        tried=[];best=None
        for fn in (_pdf_pdftotext,_pdf_pypdf):
            try:pages=fn(path)
            except Exception as exc:  # noqa: BLE001
                tried.append(f'{fn.__name__}: {exc}');continue
            size=sum(len(t.strip()) for _,t in pages)
            tried.append(f'{fn.__name__}: {len(pages)} pages, {size} chars')
            if best is None or size>best[0]:best=(size,pages,fn.__name__)
        if best is None:raise ValueError('PDF text extraction failed ('+'; '.join(tried)+')')
        return best[1],{'engine':best[2],'attempts':tried}
    if suffix=='.docx':
        with zipfile.ZipFile(path) as z:root=ET.fromstring(z.read('word/document.xml'))
        ns={'w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
        return [('document','\n\n'.join(''.join(e.itertext()) for e in root.findall('.//w:p',ns)))],{'engine':'docx-xml'}
    text,enc=read_text(path)
    return [('text',text)],{'encoding':enc}

def manifest_digest(snapshot):
    # Stable across JSON pretty-printing. Binds the work to a particular freeze.
    payload={k:v for k,v in snapshot.items() if k!='manifest_sha256'}
    data=json.dumps(payload,ensure_ascii=False,sort_keys=True,separators=(',',':'))
    return hashlib.sha256(data.encode('utf-8')).hexdigest()


def prepare(a):
    if not a.input.is_dir():raise ValueError('material directory missing: '+str(a.input))
    protocol,protocol_enc=load_json(a.protocol,'protocol')
    if not isinstance(protocol,dict) or not isinstance(protocol.get('question'),str) or not protocol['question'].strip():
        raise ValueError('protocol needs a non-empty research question')
    if not isinstance(protocol.get('criteria'),dict) or not protocol['criteria']:
        raise ValueError('protocol criteria must be a non-empty id-to-definition dictionary')
    blank=[str(cid) for cid,value in protocol['criteria'].items() if not criterion_text(value)]
    if blank:raise ValueError('protocol criteria need a non-empty definition: '+', '.join(blank))
    snapshot={'input_root':str(a.input.resolve()),'protocol':protocol,'protocol_sha256':sha(a.protocol),
              'protocol_encoding':protocol_enc,'prepared_at':datetime.now(timezone.utc).isoformat(),
              'files':[],'paragraphs':[],'failures':[],'skipped':[]}
    skip={a.protocol.resolve()}
    if a.records:skip.add(a.records.resolve())
    root=a.input.resolve()
    for path in sorted(a.input.rglob('*')):
        if not path.is_file():continue
        rel=str(path.relative_to(a.input))
        if path.is_symlink():
            snapshot['failures'].append({'source_id':rel,'error':'symlink skipped'});continue
        # Platform control files are only skipped at the material root; a nested task.md/README.md
        # can be a legitimate supplementary document.
        if path.parent.resolve()==root and path.name.lower() in ROOT_SKIP:
            snapshot['skipped'].append({'source_id':rel,'reason':'platform control file at input root'})
            continue
        if path.resolve() in skip:continue
        if path.suffix.lower() not in SUPPORTED:
            snapshot['failures'].append({'source_id':rel,'error':'unsupported material; convert with provenance'})
            continue
        h=sha(path)
        entry={'source_id':rel,'path':str(path.resolve()),'sha256':h}
        before=len(snapshot['paragraphs'])
        try:
            pages,meta=read_pages(path)
            entry['extraction']=meta
            for page,text in pages:
                if not text.strip():
                    snapshot['failures'].append({'source_id':rel,'locator':page,'error':'empty_text_page'})
                for n,part in enumerate(re.split(r'\n\s*\n',text),1):
                    if part.strip():snapshot['paragraphs'].append({
                        'source_id':rel,'sha256':h,'locator':f'{page}/para.{n}','quote':part.strip()})
        except Exception as exc:  # noqa: BLE001
            snapshot['failures'].append({'source_id':rel,'error':str(exc)})
        snapshot['files'].append(entry)
        if len(snapshot['paragraphs'])==before and not any(f.get('source_id')==rel for f in snapshot['failures']):
            snapshot['failures'].append({'source_id':rel,'error':'no_extractable_text'})
    if a.records:
        records,records_enc=load_json(a.records,'records')
        snapshot['records_encoding']=records_enc
    else:
        records=[{'id':f['source_id'],'source_id':f['source_id'],
                  'record_basis':'one record per file; use supplied bibliography when present'}
                 for f in snapshot['files']]
    if not isinstance(records,list) or not all(isinstance(r,dict) and isinstance(r.get('id'),str)
          and r['id'].strip() and isinstance(r.get('source_id'),str) and r['source_id'].strip() for r in records):
        raise ValueError('records must be objects with nonempty id and source_id')
    if len({r['id'] for r in records})!=len(records):raise ValueError('record ids must be unique')
    if not records and snapshot['files']:
        raise ValueError('records list is empty while the corpus has %d usable files; omit --records '
                         'to use one record per file'%len(snapshot['files']))
    for record in records:
        if 'study_id' in record and not (isinstance(record['study_id'],str) and record['study_id'].strip()):
            raise ValueError('record study_id must be a non-empty string when provided: '+record['id'])
    by_rel={norm_rel(f['source_id']):f['source_id'] for f in snapshot['files']}
    resolved=[]
    for record in records:
        r=dict(record)
        original=r['source_id'];key=None
        if os.path.isabs(original):
            try:key=norm_rel(Path(original).resolve().relative_to(root))
            except ValueError:key=None
        else:key=norm_rel(original)
        canon=by_rel.get(key)
        if canon is None:
            r['source_resolved']=False
            snapshot['failures'].append({'source_id':original,'record_id':r['id'],
                                         'error':'record source_id not found in frozen corpus'})
        else:
            if canon!=original:r['source_id_original']=original
            r['source_id']=canon;r['source_resolved']=True
        resolved.append(r)
    snapshot['records']=resolved
    if not snapshot['paragraphs']:
        snapshot['failures'].append({'error':'no extractable paragraphs in corpus; check material '
                                              'types, encodings and whether OCR is required'})
    snapshot['manifest_sha256']=manifest_digest(snapshot)
    save(a.out/'sources.json',snapshot)
    text='\n\n'.join(f"## {p['source_id']} — {p['locator']}\n\n{p['quote']}" for p in snapshot['paragraphs'])
    (a.out/'source-index.md').write_text(text,encoding='utf-8')
    # Title/abstract is decided first; full-text screening only applies to included records, so the
    # template must not pre-fill a full-text state that contradicts the documented contract.
    template={'manifest_sha256':snapshot['manifest_sha256'],'case_id':protocol.get('case_id'),'protocol_sha256':snapshot['protocol_sha256'],
              'title':'','question':protocol['question'],'decisions':[
                  {'record_id':r['id'],'title_abstract':'pending','fulltext':'not_applicable',
                   'duplicate_of':None,'criterion':None,'reason':'','quality':[],'evidence':[]}
                  for r in resolved],
              'sections':[],'gaps':[],'limitations':[]}
    save(a.out/'synthesis-template.json',template)
    return {'status':'partial' if snapshot['paragraphs'] else 'failed',
            'sources':len(snapshot['files']),'records':len(resolved),
            'unresolved_records':sum(1 for r in resolved if not r.get('source_resolved',True)),
            'failures':len(snapshot['failures']),'skipped':len(snapshot['skipped']),
            'stage':'evidence_prepared'}

def contract_names(obj,depth=0):
    names=set()
    if depth>6:return names
    if isinstance(obj,str):
        for part in re.split(r'[,;，；\n]+',obj):
            p=part.strip()
            if re.fullmatch(r'[A-Za-z_][A-Za-z0-9_.\- ]{0,63}',p):names.add(p)
    elif isinstance(obj,(list,tuple)):
        for item in obj:
            if isinstance(item,str) and item.strip():names.add(item.strip())
            elif isinstance(item,dict):
                for k in ('name','field','key','id','title'):
                    if isinstance(item.get(k),str) and item[k].strip():names.add(item[k].strip());break
                else:names|=contract_names(item,depth+1)
            elif isinstance(item,(list,dict)):names|=contract_names(item,depth+1)
    elif isinstance(obj,dict):
        for k in ('fields','required','properties','schema','items','columns'):
            if k in obj:names|=contract_names(obj[k],depth+1)
        if not names:
            for k,v in obj.items():
                if isinstance(v,(dict,list)) and k in ('spec','contract'):
                    names|=contract_names(v,depth+1)
                else:names.add(str(k))
    return {n for n in names if n}

def find_contract(obj,depth=0):
    if depth>6:return None
    if isinstance(obj,dict):
        for k in CONTRACT_KEYS:
            if k in obj:return obj[k]
        for v in obj.values():
            found=find_contract(v,depth+1)
            if found is not None:return found
    elif isinstance(obj,list):
        for v in obj:
            found=find_contract(v,depth+1)
            if found is not None:return found
    return None

def apply_contract(result,case,out_dir):
    case_id=case.get('case_id') or case.get('caseId') or case.get('id')
    if case_id and not result.get('case_id'):result['case_id']=case_id
    contract=find_contract(case)
    for _ in range(4):
        if not isinstance(contract,dict):break
        for k in CONTRACT_KEYS:
            if k in contract:
                contract=contract[k];break
        else:break
    if contract is None:return None
    names=sorted(contract_names(contract))
    if not names:return None
    def key(s):return re.sub(r'[^a-z0-9]','',str(s).lower())
    existing={key(k) for k in result}
    filled,unmapped=[],[]
    review=None
    for name in names:
        n=key(name)
        if n in existing:continue
        target=ALIAS_FIELDS.get(n)
        if target=='review':
            if review is None:review=(out_dir/'review.md').read_text(encoding='utf-8')
            result[name]=review;filled.append(name);continue
        if target and target in result:
            result[name]=result[target];filled.append(name);continue
        result[name]=None;unmapped.append(name)
    return {'filled':filled,'unmapped':unmapped}

def dedupe(items):
    seen=set();out=[]
    for item in items:
        marker=json.dumps(item,ensure_ascii=False,sort_keys=True) if isinstance(item,(dict,list)) else str(item)
        if marker in seen:continue
        seen.add(marker);out.append(item)
    return out

def format_search(search):
    if isinstance(search,str):return [search.strip()] if search.strip() else []
    lines=[]
    if isinstance(search,dict):
        for key,value in search.items():
            if isinstance(value,(dict,list)):
                rendered=json.dumps(value,ensure_ascii=False)
            elif value is None:rendered='未记录'
            else:rendered=str(value)
            lines.append(f'- {key}: {rendered}')
    elif isinstance(search,list):
        for item in search:
            lines.append('- '+json.dumps(item,ensure_ascii=False) if not isinstance(item,str) else '- '+item)
    return lines

def screening_report(flow,decided,included_rids):
    def cell(value):
        return " ".join(str(value).split()).replace('|',r'\|')
    def refs(item):
        return '、'.join(f"{e['source_id']} · {e['locator']}" for e in item['evidence'])
    labels=[('检索题录','records_identified'),('重复题录','duplicates'),
            ('题录筛选排除','title_excluded'),('题录待复核','title_pending'),
            ('拟获取全文','fulltext_requested'),('未取得全文','fulltext_unretrieved'),
            ('全文筛选排除','fulltext_excluded'),('全文待复核','fulltext_pending'),
            ('纳入题录','included_records'),('纳入报告（按文件内容去重）','included_reports')]
    lines=['','## 筛选计数','','| 环节 | 数量 |','|---|---:|']
    for label,key in labels:
        lines.append(f"| {label} | {flow.get(key,0)} |")
    lines+=['| 独立研究 | '+str(flow.get('included_studies','映射不足，暂不计数'))+' |',
            '', '两轮题录数量核对一致。' if flow['closed'] else '两轮题录数量未能核对一致，请检查筛选记录。']
    excluded=[];pending=[];quality=[]
    for rid,d in decided.items():
        title,full=d.get('title_abstract'),d.get('fulltext')
        if title=='exclude' or (title=='include' and full=='exclude'):
            excluded.append(('题录' if title=='exclude' else '全文',rid,d['criterion'],d['reason'],refs(d)))
        if title=='pending' or (title=='include' and full in ('unretrieved','pending')):
            state='题录待复核' if title=='pending' else '未取得全文' if full=='unretrieved' else '全文待复核'
            pending.append((rid,state,'、'.join(d.get('review_issues') or []) or d.get('reason','')))
        if rid in included_rids and isinstance(d.get('quality'),list):
            for v in d['quality']:
                quality.append((rid,v['domain'],v['judgment'],v['basis'],refs(v)))
    for heading,headers,rows in [
            ('排除理由',['阶段','题录','条款','理由','原文位置'],excluded),
            ('未取得全文与待复核记录',['题录','状态','说明'],pending),
            ('纳入证据与质量',['题录','评估维度','判断','依据','原文位置'],quality)]:
        if rows:
            lines+=['','### '+heading,'','| '+' | '.join(headers)+' |','|'+'---|'*len(headers)]
            lines.extend('| '+' | '.join(map(cell,row))+' |' for row in rows)
    return lines


def assemble(a):
    snapshot,snap_enc=load_json(a.sources,'frozen sources manifest')
    work,work_enc=load_json(a.work,'authored synthesis')
    if not isinstance(snapshot,dict) or 'protocol' not in snapshot or not isinstance(snapshot.get('files'),list):
        raise ValueError('frozen sources manifest is incomplete; rerun prepare against the same corpus')
    if not snapshot.get('paragraphs'):
        raise ValueError('frozen corpus has no extractable paragraphs; prepare must read real text before assembling')
    if not isinstance(work,dict):raise ValueError('authored synthesis must be a JSON object')
    protocol=snapshot['protocol'];errors=[];warnings=dedupe(list(snapshot.get('failures',[])))
    if 'manifest_sha256' in snapshot or 'manifest_sha256' in work:
        frozen=manifest_digest(snapshot)
        if frozen!=snapshot.get('manifest_sha256') or frozen!=work.get('manifest_sha256'):
            raise ValueError('frozen manifest mismatch: rerun prepare and use its matching synthesis-template.json')
    else:
        warnings.append('legacy manifest without record and paragraph binding; rerun prepare')
    if work.get('protocol_sha256')!=snapshot['protocol_sha256']:errors.append('frozen protocol hash mismatch')
    if work.get('case_id')!=protocol.get('case_id'):errors.append('case_id mismatch')
    sources={f['source_id']:f for f in snapshot['files']}
    for f in sources.values():
        p=Path(f['path'])
        if not p.is_file() or p.is_symlink() or sha(p)!=f['sha256']:
            errors.append('source changed: '+f['source_id'])
    context_errors=list(errors)
    paragraphs={(p['source_id'],p['locator']):p for p in snapshot['paragraphs']}
    def evidence(items,allowed=None):
        if not isinstance(items,list) or not items:return ['evidence missing']
        bad=list(context_errors)
        for e in items:
            if not isinstance(e,dict):bad.append('malformed evidence');continue
            if not isinstance(e.get('source_id'),str) or not isinstance(e.get('locator'),str):
                bad.append('malformed source or locator');continue
            sid=norm_rel(e.get('source_id',''))
            p=paragraphs.get((sid,e.get('locator')))
            if p is None or not isinstance(e.get('quote'),str) or not e['quote'].strip() or e['quote'] not in p['quote']:
                bad.append('exact quote/locator mismatch')
            elif e.get('sha256')!=p['sha256']:bad.append('quote source hash mismatch')
            if allowed is not None and sid not in allowed:bad.append('claim uses excluded/unretrieved source')
        return bad

    def claim_semantics(claim):
        """Check qualifiers for all claims; v2 additionally binds claim context anchors."""
        bad=[]
        strict=claim.get('claim_schema_version')==2
        evidence_items=claim.get('evidence') or []
        if strict and len(evidence_items)>1 and any(not isinstance(e,dict) or not str(e.get('claim_text') or '').strip() for e in evidence_items):
            bad.append('v2 multi-evidence claim requires claim_text for each evidence facet')
        for e in evidence_items:
            if not isinstance(e,dict):continue
            if len(evidence_items)>1 and not strict:continue  # legacy aggregate prose cannot be bound facet-by-facet
            p=paragraphs.get((norm_rel(e.get('source_id','')),e.get('locator')))
            if not p:continue
            facet_text=e.get('claim_text') if strict and len(evidence_items)>1 else claim.get('text')
            item={'claim':facet_text,'subject':claim.get('subject'),'metric':claim.get('metric'),
                  'evidence_schema_version':2 if strict else 1,
                  'population':claim.get('population'),'intervention':claim.get('intervention'),'comparator':claim.get('comparator'),'outcome':claim.get('outcome'),'group':claim.get('group'),'timepoint':claim.get('timepoint'),'condition':claim.get('condition'),
                  'kind':'my_inference' if claim.get('kind')=='inference' else 'my_report',
                  'basis':claim.get('basis') or claim.get('evidence')}
            issues=audit_support(item,e.get('quote') or '')
            if not strict:issues=[x for x in issues if not x.startswith('missing_anchor:')]
            bad.extend(issues)
        stances={e.get('stance') for e in claim.get('evidence') or [] if isinstance(e,dict) and e.get('stance')}
        if 'support' in stances and 'refute' in stances and claim.get('kind')!='conflict':
            bad.append('contradictory evidence stances require kind=conflict')
        if any(isinstance(e,dict) and e.get('conflict_group') for e in claim.get('evidence') or []) and claim.get('kind')!='conflict':
            bad.append('registered conflict_group requires kind=conflict')
        if strict and claim.get('kind')=='inference' and not claim.get('basis'):
            bad.append('inference basis missing')
        return bad

    records={r['id']:r for r in snapshot.get('records',[])}
    for rid,r in records.items():
        if r.get('source_resolved') is False:
            errors.append('record source unresolved: %s -> %s'%(rid,r.get('source_id')))
    decisions=work.get('decisions',[])
    if not isinstance(decisions,list):raise ValueError('decisions must be a list')
    decided={};counts=Counter();included=set();included_rids=set()
    frequency=Counter(d.get("record_id") for d in decisions if isinstance(d,dict) and isinstance(d.get("record_id"),str))
    for d in decisions:
        if not isinstance(d,dict) or not isinstance(d.get("record_id"),str):
            errors.append("malformed decision");continue
        start_errors=len(errors)
        rid=d.get('record_id')
        if rid not in records or rid in decided:
            errors.append('unknown/duplicate record decision: '+str(rid));continue
        decided[rid]=d
        title,full=d.get('title_abstract'),d.get('fulltext')
        if title not in {'include','exclude','duplicate','pending'}:
            errors.append('invalid title/abstract decision: '+rid);continue
        if title=='duplicate':
            parent=d.get('duplicate_of')
            if parent not in records or parent==rid:errors.append('invalid duplicate target: '+rid)
            elif parent in decided and decided[parent].get('title_abstract')=='duplicate':
                errors.append('duplicate chains must reference a retained primary record')
            counts['duplicates']+=1
        elif title=='exclude':counts['title_excluded']+=1
        elif title=='pending':counts['title_pending']+=1
        else:
            counts['fulltext_requested']+=1
            if full=='include':
                quality=d.get('quality')
                if a.systematic and (not isinstance(quality,list) or not quality):
                    errors.append('included study quality appraisal missing: '+rid)
                elif isinstance(quality,list):
                    for item in quality:
                        if not isinstance(item,dict) or not all(isinstance(item.get(k),str) and item[k].strip() for k in ('domain','judgment','basis')):
                            errors.append('incomplete quality appraisal: '+rid)
                            continue
                        errors.extend(evidence(item.get('evidence'),{records[rid]['source_id']}))
            elif full=='exclude':counts['fulltext_excluded']+=1
            elif full=='unretrieved':counts['fulltext_unretrieved']+=1
            elif full=='pending':counts['fulltext_pending']+=1
            else:errors.append('invalid fulltext decision: '+rid)
        if title in {'duplicate','exclude','pending'} and full not in {None,'not_applicable'}:
            errors.append('fulltext state contradicts title decision: '+rid)
        if not isinstance(d.get('reason'),str) or not d['reason'].strip():errors.append('decision reason missing: '+rid)
        if title=='exclude' or (title=='include' and full=='exclude'):
            if d.get('criterion') not in protocol['criteria']:errors.append('unknown exclusion criterion: '+rid)
        if title!='pending' and not (title=='include' and full in {'unretrieved','pending'}):
            bad=evidence(d.get('evidence'),{records[rid]['source_id']})
            errors.extend(rid+': '+x for x in bad)
        if title=='exclude' or (title=='include' and full=='exclude'):
            if len(errors)>start_errors or frequency[rid]!=1 or records[rid].get('source_resolved') is False:
                stage='title' if title=='exclude' else 'fulltext'
                key='title_abstract' if stage=='title' else 'fulltext'
                counts[stage+'_excluded']-=1
                counts[stage+'_pending']+=1
                d['submitted_'+key]='exclude'
                d[key]='pending'
                d['review_issues']=errors[start_errors:] or ['ambiguous or unresolved record']
                errors.append('exclusion pending review: '+rid)
        if title=='include' and full=='include':
            if len(errors)>start_errors or frequency[rid]!=1 or records[rid].get("source_resolved") is False:
                d["submitted_fulltext"]="include"
                d["fulltext"]="pending"
                d["review_issues"]=errors[start_errors:] or ["ambiguous or unresolved record"]
                counts["fulltext_pending"]+=1
                errors.append("inclusion pending review: "+rid)
            else:
                counts["included_records"]+=1
                included.add(records[rid]["source_id"])
                included_rids.add(rid)
    for rid in records.keys()-decided.keys():errors.append('record not screened: '+rid)
    # Order-independent duplicate parent validation.
    for rid,d in decided.items():
        if d.get('title_abstract')=='duplicate':
            primary=decided.get(d.get('duplicate_of'),{})
            if primary.get('title_abstract')=='duplicate':errors.append('duplicate chain/cycle: '+rid)
            if not primary:errors.append('duplicate primary has no decision: '+rid)
            parent = records.get(d.get('duplicate_of'), {})
            original = records[rid]
            source = sources.get(original.get('source_id'), {})
            parent_source = sources.get(parent.get('source_id'), {})
            same_source = original.get('source_id') == parent.get('source_id')
            same_bytes = source.get('sha256') and source.get('sha256') == parent_source.get('sha256')
            if not (same_source or same_bytes):
                errors.append('duplicate identity not established by actual source mapping/hash: '+rid)
    counts.setdefault('included_records',0)
    counts['included_reports']=len({sources[s]['sha256'] if s in sources else s for s in included})
    # Separate independent studies from reports only when the record table actually carries a mapping.
    study_ids=[records[rid].get('study_id') for rid in included_rids]
    provided=[s.strip() for s in study_ids if isinstance(s,str) and s.strip()]
    study_mapping=None;included_studies=None;study_groups={}
    if provided:
        if len(provided)==len(study_ids)==len(included_rids):
            study_mapping='record.study_id';included_studies=len(set(provided))
            for rid in sorted(included_rids):
                study_groups.setdefault(records[rid]['study_id'].strip(),[]).append(rid)
        else:
            study_mapping='incomplete'
            warnings.append({'study_mapping':'some included records have no study_id; '
                                              'independent study count not computed'})
    pending=sum(counts[k] for k in ('title_pending','fulltext_pending','fulltext_unretrieved'))
    if pending:warnings.append({'pending_records':pending})
    sections=work.get('sections',[])
    if not isinstance(sections,list) or not sections:errors.append('readable synthesis sections missing')
    body=['# '+str(work.get('title') or '证据综述'),'',str(protocol['question']),'','## 协议与检索',
          '',f"- 冻结协议版本: {protocol.get('version','未标注')}",
          f"- protocol_sha256: {snapshot['protocol_sha256'][:16]}…",
          f"- case_id: {protocol.get('case_id')}"]
    for cid,value in protocol['criteria'].items():body.append(f'- {cid}: {criterion_text(value)}')
    search=protocol.get('search') or protocol.get('search_strategy')
    if search:
        body+=['','检索策略与范围:',*format_search(search)]
    matrix=[];accepted_sections=[];rejected=[]
    for section in sections:
        if not isinstance(section,dict) or not section.get('heading') or not isinstance(section.get('claims'),list) or not section['claims']:
            errors.append('empty synthesis section');continue
        accepted_claims=[]
        section_body=[]
        for claim in section['claims']:
            if not isinstance(claim,dict) or not isinstance(claim.get('text'),str) or not claim['text'].strip():
                errors.append('empty substantive claim');continue
            bad=evidence(claim.get('evidence'),included)
            bad.extend(claim_semantics(claim))
            evidence_sources={norm_rel(e.get('source_id','')) for e in claim.get('evidence') or [] if isinstance(e,dict)}
            claim_study_ids=sorted({records[rid]['study_id'].strip() for rid in included_rids
                                    if records[rid].get('source_id') in evidence_sources and records[rid].get('study_id')})
            asserted_studies=claim.get('asserted_study_count')
            if asserted_studies is not None:
                if isinstance(asserted_studies,bool) or not isinstance(asserted_studies,int) or asserted_studies<0:
                    bad.append('asserted_study_count must be a nonnegative integer')
                elif study_mapping!='record.study_id':
                    bad.append('study count claim requires complete study_id mapping for included records')
                elif asserted_studies!=len(claim_study_ids):
                    bad.append('asserted study count %d does not match %d distinct study_id values'%(asserted_studies,len(claim_study_ids)))
            asserted_reports=claim.get('asserted_report_count')
            actual_report_hashes={sources.get(s,{}).get('sha256') for s in evidence_sources}-{None}
            if asserted_reports is not None and (isinstance(asserted_reports,bool) or not isinstance(asserted_reports,int) or asserted_reports!=len(actual_report_hashes)):
                bad.append('asserted report count does not match distinct included source contents')
            if claim.get('kind') not in {'finding','comparison','inference','conflict'}:
                bad.append('claim kind missing/invalid')
            if claim.get('kind') in {'comparison','conflict'}:
                ids={norm_rel(e.get('source_id','')) for e in (claim['evidence'] if isinstance(claim.get('evidence'),list) else []) if isinstance(e,dict) and isinstance(e.get('source_id'),str)}
                identities={sources.get(s,{}).get('sha256') for s in ids}
                if len(identities-{None})<2:bad.append('cross-source comparison needs at least two distinct report contents')
            if bad:
                errors.extend(bad)
                rejected.append({'item':claim,'errors':bad})
                continue
            accepted_claims.append(claim)
            refs=[]
            for e in claim.get('evidence',[]):
                if not isinstance(e,dict):continue
                refs.append(f"[{norm_rel(e.get('source_id',''))} — {e.get('locator')}]")
                matrix.append({'claim':claim['text'],'kind':claim.get('kind'),'evidence':e,
                               'study_ids':claim_study_ids if study_mapping=='record.study_id' else None})
            section_body+=['',claim['text']+' '+ ' '.join(refs)]
        if accepted_claims:
            accepted_sections.append({'heading':section['heading'],'claims':accepted_claims})
            body+=['','## '+section['heading'],*section_body]
    if not included:
        warnings.append('no included source; only a bounded empty-evidence review is possible')
    body+=['','## 研究空白与限制']
    accepted_gaps=[]
    for gap in work.get('gaps',[]):
        if not isinstance(gap,dict) or not gap.get('text') or gap.get('basis_type') not in {'author_stated','corpus_bounded_inference'}:
            errors.append('gap needs explicit scope and basis');continue
        bad=evidence(gap.get('evidence'),included)
        if bad:
            errors.extend(bad);rejected.append({'item':gap,'errors':bad})
            continue
        accepted_gaps.append(gap)
        label='作者指出' if gap['basis_type']=='author_stated' else '仅限当前资料的推断'
        refs=' '.join(f"[{e['source_id']} — {e['locator']}]" for e in gap['evidence'])
        body+=['',f"{label} · {gap['text']} {refs}"]
    for limit in work.get('limitations',[]):body+=['','- '+str(limit)]

    flow={'records_identified':len(records),**dict(counts)}
    if study_mapping:
        flow['study_mapping']=study_mapping
        if included_studies is not None:
            flow['included_studies']=included_studies
            flow['study_report_groups']=[{'study_id':sid,'record_ids':rids} for sid,rids in sorted(study_groups.items())]
    flow['closed']=len(records)==sum(counts[k] for k in ('duplicates','title_excluded','title_pending','fulltext_requested')) and counts['fulltext_requested']==sum(
        counts[k] for k in ('included_records','fulltext_excluded','fulltext_unretrieved','fulltext_pending'))
    if not flow['closed']:errors.append('screening flow does not close')
    body+=screening_report(flow,decided,included_rids)

    errors=dedupe(errors);warnings=dedupe(warnings)
    status='partial' if errors or warnings else 'success'
    case_id=work.get('case_id') or protocol.get('case_id')
    result={'case_id':case_id,'status':status,'title':work.get('title'),'sections':accepted_sections,
            'rejected':rejected,'gaps':accepted_gaps,'manifest_sha256':snapshot.get('manifest_sha256'),'screening':decisions,'flow':flow,'evidence_matrix':matrix,
            'sources':snapshot['files'],'uncertainty':warnings,'errors':errors,
            'protocol':{'case_id':protocol.get('case_id'),'version':protocol.get('version'),
                        'question':protocol.get('question'),'criteria':protocol['criteria'],
                        'search':protocol.get('search') or protocol.get('search_strategy'),
                        'protocol_sha256':snapshot['protocol_sha256']},
            'protocol_sha256':snapshot['protocol_sha256'],
            'deliverables':['review.md','evidence-matrix.json','flow.json','validation.json'],
            'change_log':['Screened each supplied record, checked source-bound evidence, rendered authored synthesis']}
    (a.out/'review.md').write_text('\n'.join(body)+'\n',encoding='utf-8')
    if getattr(a,'case',None):
        case,case_enc=load_json(a.case,'case description')
        if not isinstance(case,dict):raise ValueError('case description must be a JSON object')
        case_id_case=case.get('case_id') or case.get('caseId') or case.get('id')
        if case_id_case and protocol.get('case_id') and case_id_case!=protocol['case_id']:
            warnings.append({'case_id_mismatch':{'case':case_id_case,'protocol':protocol['case_id']}})
        info=apply_contract(result,case,a.out)
        if info is not None:
            result['contract_fields']={'source':a.case.name,'encoding':case_enc,
                                       'filled_aliases':info['filled'],'unmapped':info['unmapped']}
            if info['unmapped']:warnings.append({'unmapped_contract_fields':info['unmapped']})
    result['status']='partial' if errors or warnings else 'success'
    save(a.out/'result.json',result)
    save(a.out/'validation.json',{'passed':not errors,'errors':errors,'warnings':warnings})
    save(a.out/'flow.json',flow);save(a.out/'evidence-matrix.json',matrix)
    return {'status':result['status'],'validation_passed':not errors,'flow':flow,'errors':errors,
            'unmapped_contract_fields':(result.get('contract_fields') or {}).get('unmapped',[])}

def main():
    parser=argparse.ArgumentParser()
    sub=parser.add_subparsers(dest='mode',required=True)
    p=sub.add_parser('prepare');p.add_argument('--input',type=Path,required=True);p.add_argument('--protocol',type=Path,required=True);p.add_argument('--records',type=Path)
    p=sub.add_parser('assemble');p.add_argument('--sources',type=Path,required=True);p.add_argument('--work',type=Path,required=True);p.add_argument('--systematic',action='store_true')
    p.add_argument('--case',type=Path,help='optional /input/case.json: complete every output_contract field')
    for p in sub.choices.values():p.add_argument('--out',type=Path,required=True)
    a=parser.parse_args()
    if a.mode=='prepare' and (a.out.resolve()==a.input.resolve() or a.input.resolve() in a.out.resolve().parents):
        print(json.dumps({'status':'failed','error':'work output must be outside source input'},ensure_ascii=False));return 1
    if a.mode=='assemble':
        try:
            raw,_=load_json(a.sources,'frozen sources manifest')
            roots=[Path(raw['input_root']).resolve()] if raw.get('input_root') else [
                Path(f['path']).resolve().parent for f in raw.get('files',[])]
            if any(a.out.resolve()==root or root in a.out.resolve().parents for root in roots):
                print(json.dumps({'status':'failed','error':'assembly output must be outside original source tree'},ensure_ascii=False))
                return 1
        except ValueError as exc:
            print(json.dumps({'status':'failed','error':str(exc)},ensure_ascii=False));return 1
        except Exception:
            pass
    a.out.mkdir(parents=True,exist_ok=True)
    if a.mode=='assemble':
        # A failed rerun must not leave an earlier accepted matrix or flow behind.
        save(a.out/'flow.json',{'closed':False})
        save(a.out/'evidence-matrix.json',[])
        save(a.out/'result.json',{'status':'partial','uncertainty':['assembling current source-bound synthesis']})
        save(a.out/'validation.json',{'passed':False,'errors':['assembly in progress']})
        (a.out/'review.md').write_text('# 本轮综述处理中\n')
    try:r=prepare(a) if a.mode=='prepare' else assemble(a)
    except Exception as exc:
        r={'status':'failed','error':f'{type(exc).__name__}: {exc}'}
        if a.mode=='assemble':
            save(a.out/'result.json',r);save(a.out/'validation.json',{'passed':False,'errors':[r['error']]})
            (a.out/'review.md').write_text('# 本轮综述失败\n\n'+r['error'])
        else:
            save(a.out/'sources.json',{'input_root':str(a.input.resolve()),'protocol':{},
                                       'files':[],'paragraphs':[],'records':[],'failures':[r['error']]})
    print(json.dumps(r,ensure_ascii=False))
    return 0 if r.get('status')!='failed' else 1

if __name__=='__main__':sys.exit(main())
