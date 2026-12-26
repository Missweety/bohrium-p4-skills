import os,sys,json,tempfile
from pathlib import Path
root=Path(os.getenv("SKILL_ROOT",Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(root/"scripts"))
import rank, records_io
work={"title":["Test"],"DOI":"10.1234/a","published-online":{"date-parts":[[2021,1,1]]}}
with tempfile.TemporaryDirectory() as folder:
    f=Path(folder)
    (f/"a.json").write_text(json.dumps({"message-type":"work","message":work}))
    (f/"b.json").write_text(json.dumps({"results":[{"title":"Test","doi":"https://doi.org/10.1234/A"}]}))
    rows,_,_=rank.load_records(folder)
    print("sources",len(rows))
    assert len(rows)==2 and rows[0]["year"]=="2021" and len(rank.dedupe(rows)[0])==1
    assert not records_io.norm_doi("10.1234/a;10.1234/b")
    (f/"c.jsonl").write_text("null\n"+json.dumps(work))
    (f/"d.json").write_text("null")
    rows,_,issues=rank.load_records(folder)
    assert len(rows)==3 and issues["partial_files"] and issues["dropped_rows"]
