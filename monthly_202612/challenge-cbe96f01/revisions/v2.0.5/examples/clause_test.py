import os,sys
from pathlib import Path
sys.path.insert(0,str(Path(os.getenv('SKILL_ROOT',Path(__file__).resolve().parents[1]))/'scripts'))
from audit import numeric_candidates
cases=[('A was significant. B was not significant (p=0.21).',0),('A显著。B不显著（p=0.2）。',0),('A显著；B未见显著差异（p=0.12）。',0),('Non-significant (p=0.19).',0),('结果没有显著差异，p=0.7。',0),('Significant (p=0.9e-3)',0),('Significant (p=9e-2)',1),('差异显著，p=1。',1),('Significant (p=0.2)',1),('Significant (p<0.01)',0),('差异显著（p=0.13）。',1),('p=0.3. No effect.',0)]
bad=[]
for text,n in cases:
 r={'source_id':'S','locator':'p.1/para.1','quote':text,'sha256':'example'}
 leads=numeric_candidates([r])
 if len(leads)!=n or any(f['evidence'][0]['quote']!=text for f in leads):bad.append(text)
print(len(cases)-len(bad),'/',len(cases),bad);sys.exit(bool(bad))
