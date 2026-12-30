import os,sys
from pathlib import Path
sys.path.insert(0,str(Path(os.getenv("SKILL_ROOT",Path(__file__).resolve().parents[1]))/'scripts'))
import source_adapters as a,merge_records as m
checks=[]
for raw,expected in [('https://pubmed.ncbi.nlm.nih.gov/12345/?ref=2026','12345'),('PMCID:12345',''),('123;456',''),('https://example.org/9876',''),('0',''),('PMID: 123','123'),('123','123')]:
    record=a.adapt_openalex_item({'authorships':[], 'ids':{'pmid':raw}})
    checks.append(m.norm_pmid(record['pmid'])==expected)
record=a.adapt_openalex_item({'authorships':[{'author':{'display_name':None}}],'ids':{'doi':'10.1000/test'}})
checks.extend([record['doi']=='10.1000/test',not record['authors']])
for src,expected in [('MED','123'),('PPR','')]:
    r=a.adapt_europepmc_item({'source':src,'id':'123','title':'x','authorString':'A'})
    checks.append(r is not None and r['pmid']==expected)
print(sum(checks),len(checks),checks)
sys.exit(not all(checks))
