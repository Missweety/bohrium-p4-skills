import os,sys,csv,tempfile,copy
from pathlib import Path
root=Path(os.getenv('SKILL_ROOT',Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(root/'scripts'))
import run_cases as m
ok=[]
with tempfile.TemporaryDirectory() as tmp:
 d=Path(tmp)
 result=m.run(root/'cases/C03/input.json',root/'records/curator-proposals.json',d)
 terms=m.read(d/'terms.json')
 idx=m.read(d/'lookup.json') if (d/'lookup.json').exists() else {}
 rows=list(csv.reader((d/'glossary.csv').open(encoding='utf-8-sig'))) if (d/'glossary.csv').exists() else []
 ok.extend([len(terms)==7,len(rows)==8,all(t['term_en'].casefold() in idx and t['term_zh'] in idx for t in terms),
  '参数化量子电路' in idx, 'pqc' not in idx,any('zh-pqc-alias' in row[7] for row in rows),
  any('https://' in row[7] for row in rows)])
 cards=m.indexed(m.read(root/'resources/cards.json'),'id')
 sources=m.indexed(m.read(root/'resources/sources.json'),'id')
 if hasattr(m,'export_lookup'):
  a=copy.deepcopy(terms[0]);b=copy.deepcopy(a);b.update(term_id='DIFFERENT',topic='other',term_en=a['term_en'].upper(),definition='=1+1')
  m.export_lookup(d,[a,b],cards,sources)
  item=m.read(d/'lookup.json')[a['term_en'].lower()]
  ok.extend([item['requires_review'],len(item['matches'])==2,"'=1+1" in (d/'glossary.csv').read_text()])
 else:ok.extend([False]*3)
 t=m.read(root/'records/curator-proposals.json')[0]
 sources[cards[t['evidence_ids'][0]]['source_id']]['work_id']='  '
 ok.append(bool(m.verify_candidate(t,cards,sources)))
print(sum(ok),len(ok),[i for i,v in enumerate(ok) if not v]);sys.exit(not all(ok))
