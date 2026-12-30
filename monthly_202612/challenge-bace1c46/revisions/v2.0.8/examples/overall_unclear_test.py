#!/usr/bin/env python3
"""unclear 域不得被其余 low 域覆盖的总体判断探针。"""
import importlib.util
import os
from pathlib import Path
import sys
import tempfile

ROOT = Path(os.environ.get("SKILL_ROOT", Path(__file__).resolve().parents[1])).resolve()
spec = importlib.util.spec_from_file_location("quality_under_test", ROOT / "scripts/quality_appraise.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
checks = []

def check(name, condition, detail=""):
    checks.append(bool(condition))
    print(("PASS " if condition else "FAIL ") + name, detail)

with tempfile.TemporaryDirectory(prefix="quality-overall-") as tmp:
    source = Path(tmp) / "source.txt"
    lines = ["Random sequence evidence line one.", "Allocation concealment evidence line two.",
             "Blinding and deviation evidence line three.", "Outcome measurement evidence line four.",
             "Complete outcome reporting evidence line five."]
    source.write_text("\n".join(lines), encoding="utf-8")
    inventory = {"source.txt": [str(source)]}
    domains = list(mod.DESIGN_DOMAINS["rct"])

    def run(last):
        rows = []
        for index, domain in enumerate(domains):
            judgement = last if index == 4 else "low"
            row = {"study_id": "S1", "design": "rct", "domain": domain,
                   "judgement": judgement, "note": "Not reported in source" if judgement == "unclear" else "",
                   "_source": "rows.json", "_row": index + 1}
            if judgement != "unclear":
                row.update(evidence_file="source.txt", evidence_locator="line:%d" % (index + 1),
                           quote=lines[index])
            rows.append(mod._normalise_row(row))
            rows[-1]["_source"] = "rows.json"
            rows[-1]["_row"] = index + 1
        return mod.appraise(rows, {}, inventory)[1][0]

    out = run("unclear")
    check("一个 unclear 域阻止 overall=low", out["overall"] == "unclear"
          and out["overall_source"] == "unresolved_domain", out)
    out = run("low")
    check("全部 low 时 overall 保持 low", out["overall"] == "low", out["overall"])
    out = run("high")
    check("high 域仍优先于其他 low 域", out["overall"] == "high", out["overall"])
print("SUMMARY %d/%d" % (sum(checks), len(checks)))
sys.exit(0 if all(checks) else 1)
