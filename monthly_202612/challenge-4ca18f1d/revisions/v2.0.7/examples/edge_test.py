import os,sys,copy
from pathlib import Path
root=Path(os.environ.get('SKILL_ROOT',Path(__file__).resolve().parents[1])).resolve()
sys.path.insert(0,str(root/'scripts'))
import run_cases as m
cards=m.indexed(m.read(root/'resources/cards.json'),'id')
sources=m.indexed(m.read(root/'resources/sources.json'),'id')
terms=m.read(root/'records/curator-proposals.json')
ok=[]
for aliases,good in [(['QCNN'],True),(['QCNN','qcnn'],False),(['QCNN','ＱＣＮＮ'],False),(['量子卷积神经网络'],False),(['Quantum  convolutional neural network'],False),(['A B','a  b'],False),(['A','B'],True)]:
    t=copy.deepcopy(terms[0]);t['aliases']=aliases;t['alias_evidence_ids']={}
    ok.append((m.verify_candidate(t,cards,sources) is None)==good)
t=terms[2]
ok.append(m.verify_candidate(t,cards,sources) is None)
cid=next(iter(t['alias_evidence_ids'].values()))
cards[cid]=dict(cards[cid],source_id='bad')
sources['bad']=dict(next(iter(sources.values())),language='unknown',state='read')
ok.append(bool(m.verify_candidate(t,cards,sources)))
print(sum(ok),len(ok),[i for i,x in enumerate(ok) if not x]);assert all(ok)
