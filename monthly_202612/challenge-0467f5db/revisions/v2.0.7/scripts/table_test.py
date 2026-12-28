from pathlib import Path
import tempfile,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from coverage_audit import read_table
bad=[]
for name,src,valid in [('good','id,doi\na,"abc,def"',True),('dup','id,doi,doi\na,b,c',False),('normalized','Record ID,record_id\na,b',False),('empty','id,,doi\na,b,c',False),('extra','id,doi\na,b,c',False),('tab','id\tdoi\na\tb',True)]:
 with tempfile.TemporaryDirectory() as tmp:
    f=Path(tmp)/('x.tsv' if name=='tab' else 'x.csv');f.write_text(src)
    try:ok=len(read_table(str(f)))==1
    except ValueError:ok=False
    if ok!=valid:bad.append(name)
print(6-len(bad),'/ 6',bad)
sys.exit(int(bool(bad)))
