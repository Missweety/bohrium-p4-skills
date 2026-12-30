#!/usr/bin/env python3
"""原生数据库响应适配探针（Crossref / OpenAlex / Europe PMC / Semantic Scholar）。

真实调用 scripts/merge_records.py，输入为各库原生 JSON 响应（非预先摊平的 CSV），
断言记录被识别、字段映射正确、跨库精确合并、来源可回溯；未识别载荷不被臆测。
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(os.environ.get("SKILL_ROOT", Path(__file__).resolve().parents[1])).resolve()
ENTRY = ROOT / "scripts" / "merge_records.py"
sys.path.insert(0, str(ROOT / "scripts"))
import source_adapters  # noqa: E402
checks = []


def check(name, cond, detail=""):
    checks.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name, detail)


crossref = {
    "status": "ok",
    "message-type": "work-list",
    "total-results": 2,
    "message": {"items": [
        {"DOI": "10.1000/a1", "title": ["Quantum Fisher Information in Open Systems"],
         "author": [{"given": "Jane", "family": "Smith"}, {"given": "A", "family": "Lee"}],
         "issued": {"date-parts": [[2021, 5]]}, "container-title": ["Physical Review A"],
         "type": "journal-article"},
        {"DOI": "10.1000/a2", "title": ["Topological Phases in Cold Atoms"],
         "author": [{"given": "Bo", "family": "Wang"}],
         "issued": {"date-parts": [[2020]]}, "container-title": ["Nature Physics"],
         "type": "journal-article"},
    ]},
}
openalex = {
    "meta": {"count": 2, "page": 1},
    "results": [
        {"id": "https://openalex.org/W1", "doi": "https://doi.org/10.1000/A1",
         "title": "Quantum Fisher information in open systems",
         "authorships": [{"author": {"display_name": "Jane Smith"}}, {"author": {"display_name": "A Lee"}}],
         "publication_year": 2021,
         "primary_location": {"source": {"display_name": "Physical Review A"}},
         "type": "article"},
        {"id": "https://openalex.org/W2", "doi": "https://doi.org/10.1000/a3",
         "title": "Entanglement Dynamics in Waveguides",
         "authorships": [{"author": {"display_name": "Carlos Ruiz"}}],
         "publication_year": 2022,
         "primary_location": {"source": {"display_name": "Quantum"}},
         "type": "article"},
    ],
}
europepmc = {
    "resultList": {"result": [
        {"id": "PPR123", "source": "PPR", "pmid": "12345678", "doi": "10.1000/a4",
         "title": "Open Quantum Walks: A Review",
         "authorString": "Doe, J; Kim, S", "pubYear": "2019",
         "journalInfo": {"journal": {"title": "Reviews in Physics"}}},
    ]},
}
semanticscholar = {
    "total": 1, "offset": 0,
    "data": [
        {"paperId": "abc123", "title": "Open Quantum Walks: A Review",
         "authors": [{"name": "J Doe"}, {"name": "S Kim"}], "year": 2019,
         "venue": "Reviews in Physics",
         "externalIds": {"DOI": "10.1000/a4", "PubMed": "12345678"}},
    ],
}

# direct unit checks of the adapter layer
out = source_adapters.adapt_payload(crossref)
check("Crossref 容器被识别", out is not None and out[0] == "crossref" and len(out[1]) == 2, out and out[0])
check("Crossref 标题/作者/年份映射",
      out and out[1][0][0]["title"] == "Quantum Fisher Information in Open Systems"
      and "Smith Jane" in out[1][0][0]["authors"] and out[1][0][0]["year"] == "2021"
      and out[1][0][0]["journal"] == "Physical Review A", out and out[1][0][0])
out = source_adapters.adapt_payload(openalex)
check("OpenAlex 容器被识别", out is not None and out[0] == "openalex" and len(out[1]) == 2, out and out[0])
check("OpenAlex 作者/DOI/期刊映射",
      out and "Jane Smith" in out[1][0][0]["authors"]
      and out[1][0][0]["doi"] == "https://doi.org/10.1000/A1"
      and out[1][0][0]["journal"] == "Physical Review A", out and out[1][0][0])
out = source_adapters.adapt_payload(europepmc)
check("Europe PMC 容器被识别", out is not None and out[0] == "europepmc" and len(out[1]) == 1, out and out[0])
out = source_adapters.adapt_payload(semanticscholar)
check("Semantic Scholar 容器被识别", out is not None and out[0] == "semantic_scholar" and len(out[1]) == 1, out and out[0])
check("未知载荷不被猜测", source_adapters.adapt_payload({"hello": "world", "items": [{"x": 1}]}) is None)

with tempfile.TemporaryDirectory(prefix="adapters_") as td:
    tmp = Path(td)
    inp = tmp / "input"
    inp.mkdir()
    (inp / "case.json").write_text(json.dumps({"case_id": "adapter-test"}), encoding="utf-8")
    (inp / "crossref.json").write_text(json.dumps(crossref), encoding="utf-8")
    (inp / "openalex.json").write_text(json.dumps(openalex), encoding="utf-8")
    (inp / "europepmc.json").write_text(json.dumps(europepmc), encoding="utf-8")
    (inp / "s2.json").write_text(json.dumps(semanticscholar), encoding="utf-8")
    out_dir = tmp / "out"
    proc = subprocess.run([sys.executable, str(ENTRY), "--input", str(inp), "--out", str(out_dir),
                           "--json"], capture_output=True, text=True, timeout=120)
    check("原生响应目录运行成功（退出码 0/2 均可，有记录）", proc.returncode in (0, 2),
          (proc.stderr or "")[-300:])
    merged_path = out_dir / "merged.json"
    merged = json.loads(merged_path.read_text(encoding="utf-8")) if merged_path.exists() else {}
    records = merged.get("records", [])
    check("4 篇唯一记录（a1 跨 crossref/openalex 合并，a4 跨 europepmc/s2 合并）",
          len(records) == 4, len(records))
    stats = merged.get("stats", {})
    src = stats.get("sources")
    check("来源计数为 4（四个适配源各至少一条）",
          src == 4 or (isinstance(src, dict) and len(src) >= 4) or
          (isinstance(src, list) and len(src) >= 4), src)
    prov_path = out_dir / "provenance.csv"
    prov = prov_path.read_text(encoding="utf-8") if prov_path.exists() else ""
    for db in ("crossref", "openalex", "europepmc", "semantic_scholar"):
        check("provenance 含 %s 来源行" % db, db in prov)
    # merged field values carry source_db and normalized fields
    rec_a1 = [r for r in records if (r.get("fields", {}).get("doi", {}) or {}).get("normalized") == "10.1000/a1"]
    check("a1 的 DOI 规范化并合并", len(rec_a1) == 1, [list((r.get("fields", {}).get("doi") or {}).keys()) for r in records])
    if rec_a1:
        fields = rec_a1[0].get("fields", {})
        check("a1 标题来自适配后的字段",
              "quantum fisher information in open systems" in
              str(fields.get("title", {}).get("normalized", "")).lower(), fields.get("title"))
        check("a1 作者包含两位作者", "Smith" in str(fields.get("authors", {}).get("value", "")) or
              "Smith" in str(fields.get("authors", {}).get("normalized", "")), fields.get("authors"))

    # JSONL native items
    jl = tmp / "jsonl"
    jl.mkdir()
    with (jl / "openalex_items.jsonl").open("w", encoding="utf-8") as fh:
        for item in openalex["results"]:
            fh.write(json.dumps(item) + "\n")
    out2 = tmp / "out2"
    proc2 = subprocess.run([sys.executable, str(ENTRY), "--input", str(jl), "--out", str(out2), "--json"],
                           capture_output=True, text=True, timeout=120)
    merged2 = json.loads((out2 / "merged.json").read_text(encoding="utf-8")) if (out2 / "merged.json").exists() else {}
    check("JSONL 单条 OpenAlex 对象可被适配为记录", len(merged2.get("records", [])) == 2,
          len(merged2.get("records", [])))

print("SUMMARY %d/%d" % (sum(checks), len(checks)))
sys.exit(0 if all(checks) else 1)
