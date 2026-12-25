from pathlib import Path
import os,sys
sys.path.insert(0,str(Path(os.getenv('SKILL_ROOT',Path(__file__).resolve().parents[1]))/'scripts'))
from audit import numeric_candidates
cases=[('Significant (alpha=.10, p=.08)',0),('Significant (α=.01, p=.03)',1),('显著性水平=0.05，p=.20',0),('结果显著，显著性水平=1%，p=.03',1),('Significant p>.05',1),('Significant p=.05',0),('A significant p=.01 whereas B not significant p=.7',0),('A显著p=.01，但B不显著p=.30',0),('A显著p=.2',1),('占60%。占50%。占30%。',0),('三组占60%、50%、30%。',1),('Not significant (p=.4)',0)]
cases.extend([('X significant p=.01, Y was not significant p=.3',0),('Significant (α=0.10, p=0.08) but not significant p=.7',0),('Significant p=.08 and not significant p=.3',0),('差异显著，p=.12，另一组不显著，p=.7',1)])
bad=[]
for text,n in cases:
 leads=numeric_candidates([dict(source_id='test',locator='line:1',quote=text,sha256='example')])
 if len(leads)!=n or any(x['evidence'][0]['quote']!=text for x in leads):bad.append(text)
print(len(cases)-len(bad),len(cases),bad);sys.exit(bool(bad))
