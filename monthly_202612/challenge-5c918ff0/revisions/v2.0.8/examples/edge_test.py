from pathlib import Path
import os,sys
sys.path.insert(0,str(Path(os.getenv('SKILL_ROOT',Path(__file__).resolve().parents[1])).resolve()/'scripts'))
import source_adapters as s,merge_records as m
checks=[]
for value,want in [('120231',''),('2023-04-15','2023'),('2022/2023',''),('2022 2022','2022'),(2022.5,''),(2021,'2021'),(False,'')]:
    checks.append(s._year(value)==want and m.norm_year(value)==(int(want) if want else None))
for k in ['created','deposited','issued','published']:
    checks.append(s._crossref_year({k:{'date-parts':[[2024]]}})==('' if k in ('created','deposited') else '2024'))
checks.append(s._crossref_year({'issued':{'date-parts':[[None]]},'published':{'date-parts':[[2021]]}})=='2021')
r=s.adapt_crossref_item({'DOI':'10.1234/a','title':[None,'A'],'author':[{'family':None,'given':'Li'}]})
checks.append(r['title']=='A' and r['authors']=='Li')
print(sum(checks),len(checks),[i for i,v in enumerate(checks) if not v]);assert all(checks)
