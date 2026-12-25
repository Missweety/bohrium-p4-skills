from pathlib import Path
import sys,os,itertools
sys.path.insert(0,str(Path(os.getenv('SKILL_ROOT',Path(__file__).resolve().parents[1]))/'scripts'))
from coverage_audit import match_reference
def row(k,doi):
 return dict(title="Stable title",year="2024",authors="John Smith",doi=doi,record_id=k)
a,b,c=row("A","10.1234/a"),row("B","10.1234/b"),row("C","")
checks=[]
for hits in itertools.permutations([a,b,c]):
 x=match_reference(c,hits)
 checks.append(x["status"]=="uncertain" and x["doi_conflict"] and not x["matched_record_ids"] and all(q in x["match_reason"] for q in ["10.1234/a","10.1234/b"]))
for hits in ([b,c],[c,b]):
 x=match_reference(a,hits)
 checks.append(x["status"]=="uncertain" and x["doi_conflict"])
checks.extend([match_reference(a,[b,c,a])["matched_record_ids"]==["A"],match_reference(c,[a,dict(a,record_id="D")])["status"]=="hit",match_reference(c,[c])["status"]=="hit",match_reference(a,[])["status"]=="miss"])
print(sum(checks),len(checks),checks);sys.exit(not all(checks))
