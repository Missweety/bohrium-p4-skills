#!/usr/bin/env python3
"""Build a verifiable local library, copy files, and retrieve source passages."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unicodedata
import xml.etree.ElementTree as ET
import zipfile

def save(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile('w',encoding='utf-8',dir=path.parent,delete=False) as stream:
        json.dump(data,stream,ensure_ascii=False,indent=2)
        stream.write('\n')
        temp=stream.name
    os.replace(temp,path)

def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):
            h.update(chunk)
    return h.hexdigest()

def pages(path):
    ext=path.suffix.lower()
    if ext=='.pdf':
        if not shutil.which('pdftotext'):
            raise ValueError('PDF extraction unavailable; use available rendering/OCR')
        p=subprocess.run(['pdftotext','-layout',str(path),'-'],capture_output=True,timeout=60)
        if p.returncode:raise ValueError('PDF extraction failed')
        return [(f'p.{i}',t) for i,t in enumerate(p.stdout.decode('utf-8','replace').split('\f'),1)]
    if ext in {'.docx','.pptx','.xlsx'}:
        with zipfile.ZipFile(path) as z:
            if ext=='.docx':
                root=ET.fromstring(z.read('word/document.xml'))
                ns={'w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
                return [('document','\n\n'.join(''.join(x.itertext()) for x in root.findall('.//w:p',ns)))]
            if ext=='.pptx':
                names=sorted([n for n in z.namelist() if re.fullmatch(r'ppt/slides/slide\d+\.xml',n)],
                             key=lambda n:int(re.search(r'slide(\d+)',n)[1]))
                return [(Path(n).stem,'\n'.join(ET.fromstring(z.read(n)).itertext())) for n in names]
            raise ValueError('Use spreadsheet tools to export sheet/cell-addressed text; XLSX not silently decoded')
    if ext not in {'.txt','.md','.tex','.csv','.tsv','.json','.bib','.ris','.xml','.yaml','.yml'}:
        raise ValueError('binary/unsupported text format; catalogued with hash')
    text=path.read_text(encoding='utf-8')
    return [('text',text)]

def index(root,out,metadata_path=None):
    root=root.resolve();out=out.resolve()
    if not root.is_dir():raise ValueError('source directory missing')
    if out==root or root in out.parents:raise ValueError('output must be outside source tree')
    metadata=json.loads(metadata_path.read_text()) if metadata_path else {}
    if not isinstance(metadata,dict):raise ValueError('metadata must map relative paths to field dictionaries')
    failures=[];records=[];paragraphs=[]
    def error(exc):failures.append({'path':str(exc.filename),'error':str(exc)})
    for base,dirs,names in os.walk(root,followlinks=False,onerror=error):
        for name in list(dirs):
            path=Path(base)/name
            if path.is_symlink():
                failures.append({'path':str(path.relative_to(root)),'error':'directory_symlink_skipped'})
                dirs.remove(name)
        for name in sorted(names):
            path=Path(base)/name;rel=str(path.relative_to(root))
            if path.is_symlink():
                failures.append({'path':rel,'error':'file_symlink_skipped'});continue
            if name.lower() in {'case.json','task.md','resources.yaml'} or (metadata_path and path.resolve()==metadata_path.resolve()):
                continue
            try:
                st=path.stat()
                if not stat.S_ISREG(st.st_mode):raise ValueError('nonregular file')
                before=digest(path)
                fields=metadata.get(rel,{})
                if not isinstance(fields,dict):raise ValueError('metadata fields must be a dictionary')
                record={'path':rel,'source_path':str(path),'sha256':before,'bytes':st.st_size,
                        'mtime_ns':st.st_mtime_ns,'mode':oct(stat.S_IMODE(st.st_mode)),
                        'metadata':fields,'metadata_provenance':str(metadata_path) if fields else None,
                        'type':path.suffix.lower(),'text_status':'unreadable'}
                records.append(record)
                try:
                    extracted=pages(path);number=0
                    for label,text in extracted:
                        section=None
                        for start,part in enumerate(re.split(r'\n\s*\n',text),1):
                            if not part.strip():continue
                            heading=re.match(r'^\s*#{1,6}\s+(.+)',part)
                            if heading:section=heading[1].splitlines()[0]
                            paragraphs.append({'path':rel,'sha256':before,'locator':f'{label}/para.{start}',
                                               'section':section,'quote':part.strip()})
                            number+=1
                    if not number:raise ValueError('no readable text')
                    if digest(path)!=before:raise ValueError('source changed while indexing')
                    record['text_status']='extracted';record['paragraphs']=number
                except Exception as exc:
                    # Hash-based filing remains possible for unreadable text.
                    record['text_error']=f'{type(exc).__name__}: {exc}'
                    failures.append({'path':rel,'scope':'text','error':record['text_error']})
            except Exception as exc:
                failures.append({'path':rel,'scope':'inventory','error':f'{type(exc).__name__}: {exc}'})
    groups=defaultdict(list)
    for r in records:groups[r['sha256']].append(r['path'])
    versions=[]
    by_path={r['path']:r for r in records}
    for r in records:
        prior=r['metadata'].get('replaces')
        if prior is not None:
            valid=isinstance(prior,str) and prior in by_path and prior!=r['path']
            versions.append({'new':r['path'],'old':prior,
                             'relation':'same_content_alias' if valid and by_path[prior]['sha256']==r['sha256'] else 'declared_revision' if valid else 'unresolved_reference',
                             'basis':'explicit companion metadata; not inferred from filename or mtime'})
    result={'status':'partial' if failures else 'success','root':str(root),'files':records,
            'duplicates':[{'sha256':h,'paths':p} for h,p in groups.items() if len(p)>1],
            'versions':versions,'failures':failures,'paragraphs':paragraphs}
    save(out/'catalog.json',result)
    lines=['# 科研资料清单','','|路径|字节|SHA-256|文本状态|','|---|---:|---|---|']
    for r in records:lines.append('|'+r['path'].replace('|','\\|')+'|'+str(r['bytes'])+'|'+r['sha256']+'|'+r['text_status']+'|')
    (out/'catalog.md').write_text('\n'.join(lines)+'\n')
    return result

def destination(root,relative):
    p=Path(relative)
    if p.is_absolute() or '..' in p.parts:raise ValueError('unsafe destination path')
    target=root/p
    for parent in [target,*target.parents]:
        if parent==root.parent:break
        if parent.is_symlink():raise ValueError('destination symlink rejected')
    return target

def archive(catalog,out,placement):
    data=json.loads(catalog.read_text())
    entries=[];failures=[]
    root=Path(data['root']).resolve()
    if out.resolve()==root or root in out.resolve().parents:
        raise ValueError('archive destination must be outside input library')
    rules=json.loads(placement.read_text()) if placement else {}
    if not isinstance(rules,dict):raise ValueError('placement must map source relative paths to destination relative paths')
    for item in data['files']:
        temporary=None
        try:
            source=Path(item['source_path'])
            if source.is_symlink() or not source.is_file() or digest(source)!=item['sha256']:
                raise ValueError('source no longer matches snapshot')
            target=destination(out/'files',rules.get(item['path'],item['path']))
            target.parent.mkdir(parents=True,exist_ok=True)
            if target.exists() and digest(target)!=item['sha256']:
                target=target.with_name(target.stem+'-'+item['sha256'][:12]+target.suffix)
            if target.exists():
                if digest(target)!=item['sha256']:raise ValueError('unresolved destination conflict')
                action='verified_existing'
            else:
                with tempfile.NamedTemporaryFile(dir=target.parent,delete=False) as f:
                    temporary=Path(f.name)
                    with source.open('rb') as inp:shutil.copyfileobj(inp,f)
                if digest(temporary)!=item['sha256']:raise ValueError('copy checksum mismatch')
                # Publish exclusively; concurrent writers cannot overwrite another version.
                os.link(temporary,target);temporary.unlink();temporary=None
                action='copied'
            entries.append({'source':item['path'],'destination':str(target),'sha256':item['sha256'],
                            'action':action,'verified':digest(target)==item['sha256']})
        except Exception as exc:
            failures.append({'source':item['path'],'error':str(exc)})
        finally:
            if temporary is not None:temporary.unlink(missing_ok=True)
    report={'status':'partial' if failures or data['failures'] else 'success','files':entries,'failures':failures,
            'duplicates':data['duplicates'],'versions':data['versions'],
            'uncertainty':data['failures'],'change_log':entries,
            'recovery':'Original sources are retained. Rebuild destination from catalog and verify hashes; investigate failed rows individually.'}
    save(out/'archive-result.json',report)
    save(out/'manifest.json',{'files':entries,'original_catalog':str(catalog.resolve()),
                              'metadata':[{k:r[k] for k in ('path','sha256','metadata','metadata_provenance','mode')} for r in data['files']]})
    (out/'archive-report.md').write_text('# 入库报告\n\n状态 '+report['status']+
        '\n\n'+json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return report

def tokenize(text):
    text=unicodedata.normalize('NFKC',text).lower()
    words=re.findall(r'[a-z0-9]+(?:[-_.][a-z0-9]+)*',text)
    for run in re.findall(r'[\u3400-\u9fff]+',text):
        words.extend(run[i:i+2] for i in range(len(run)-1))
        if len(run)==1:words.append(run)
    return Counter(words)

def search(catalog,query_path,out):
    data=json.loads(catalog.read_text());request=json.loads(query_path.read_text())
    if not isinstance(request,dict) or not isinstance(request.get('query'),str):
        raise ValueError('query JSON must contain a query string')
    filters=request.get('filters',{});synonyms=request.get('synonyms',{})
    if not isinstance(filters,dict) or not isinstance(synonyms,dict):
        raise ValueError('filters and synonyms must be objects')
    q=tokenize(request['query']);expansions=[]
    for phrase,values in synonyms.items():
        if phrase.lower() in request['query'].lower():
            if not isinstance(values,list) or not all(isinstance(v,str) for v in values):
                raise ValueError('synonyms values must be string arrays')
            for value in values:q.update(tokenize(value));expansions.append(value)
    top=request.get('top_k',10)
    if not isinstance(top,int) or isinstance(top,bool) or not 1<=top<=100:
        raise ValueError('top_k must be an integer between 1 and 100')
    files={r['path']:r for r in data['files']};eligible=set();excluded=[];failures=[]
    for path,r in files.items():
        rejected=[k for k,v in filters.items() if (r.get(k) if k in {'path','type','sha256'} else r['metadata'].get(k))!=v]
        if rejected:excluded.append({'path':path,'filters_not_matched':rejected});continue
        src=Path(r['source_path'])
        if not src.is_file() or src.is_symlink() or digest(src)!=r['sha256']:
            failures.append({'path':path,'error':'stale_or_missing_source'});continue
        eligible.add(path)
    passages=[p for p in data['paragraphs'] if p['path'] in eligible]
    term_counts=[tokenize(p['quote']) for p in passages]
    freq=Counter(t for count in term_counts for t in count);n=max(len(passages),1)
    scores=[]
    for passage,terms in zip(passages,term_counts):
        common=sorted(q.keys()&terms.keys())
        score=sum((1+math.log(terms[t]))*math.log(1+n/(1+freq[t])) for t in common)
        if score>0:scores.append(dict(passage,score=round(score,6),matched_terms=common))
    scores.sort(key=lambda x:(-x['score'],x['path'],x['locator']))
    hits=[];seen=set()
    for row in scores:
        key=(row['sha256'],row['locator'])
        if key in seen:continue
        seen.add(key)
        row['source_path']=files[row['path']]['source_path']
        row['metadata']=files[row['path']]['metadata']
        hits.append(row)
        if len(hits)>=top:break
    result={'status':'partial' if failures or data['failures'] else 'success','query':request,
            'query_expansions':expansions,'hits':hits,'excluded':excluded,'failures':failures,
            'uncertainty':data['failures'],'no_match':not bool(hits),
            'boundary':'Ranked lexical/concept-alias candidates. Agent must assess whether a passage answers the question; hard filters were not relaxed.'}
    save(out/'search-result.json',result)
    lines=['# 科研文件检索报告','',request['query'],'',f'命中 {len(hits)} 个可回查段落']
    for hit in hits:
        lines+=['',f"## {hit['path']} — {hit['locator']}",'',
                'SHA-256 '+hit['sha256'],'',hit['quote']]
    if not hits:lines+=['','当前约束下没有命中，核对未索引/未授权文件和概念别名。']
    (out/'search-report.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    return result

def main():
    p=argparse.ArgumentParser()
    sub=p.add_subparsers(dest='mode',required=True)
    x=sub.add_parser('index');x.add_argument('--input',type=Path,required=True);x.add_argument('--metadata',type=Path)
    x=sub.add_parser('archive');x.add_argument('--catalog',type=Path,required=True);x.add_argument('--placement',type=Path)
    x=sub.add_parser('search');x.add_argument('--catalog',type=Path,required=True);x.add_argument('--query',type=Path,required=True)
    for x in sub.choices.values():x.add_argument('--out',type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    try:
        if a.mode=='index':r=index(a.input,a.out,a.metadata)
        elif a.mode=='archive':r=archive(a.catalog,a.out,a.placement)
        else:r=search(a.catalog,a.query,a.out)
    except Exception as exc:
        r={'status':'failed','error':f'{type(exc).__name__}: {exc}'}
        name={'index':'catalog.json','archive':'archive-result.json','search':'search-result.json'}[a.mode]
        save(a.out/name,r)
        (a.out/({'index':'catalog.md','archive':'archive-report.md','search':'search-report.md'}[a.mode])).write_text(
            '# 运行失败\n\n'+r['error']+'\n',encoding='utf-8')
    print(json.dumps({'status':r['status'],'files':len(r.get('files',[])),
                      'hits':len(r.get('hits',[])),'failures':len(r.get('failures',[])),
                      'error':r.get('error')},ensure_ascii=False))

if __name__=='__main__':
    main()
