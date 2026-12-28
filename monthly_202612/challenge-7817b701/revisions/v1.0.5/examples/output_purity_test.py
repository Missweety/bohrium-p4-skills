#!/usr/bin/env python3
"""零污染交付闸（audit_output）与文件名剥离防误触发探针。"""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(os.environ.get("SKILL_ROOT", Path(__file__).resolve().parents[1])).resolve()
sys.path.insert(0, str(ROOT / "scripts"))
import audit_output  # noqa: E402
spec = importlib.util.spec_from_file_location("check_revision", ROOT / "scripts/check_revision.py")
check_revision = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_revision)
checks = []


def check(name, cond, detail=""):
    checks.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name, detail)


def run_audit(output, source="", action="", scope="full", request=""):
    return audit_output.audit_output(request, output, source, action, scope)


SRC = "The model reaches a ROUGE-L score of 38.4 on the test set. It is compact."
r = run_audit("好的，以下是译文：\n" + SRC, SRC, "faithful_translate")
check("开场包装被拦截", any(v["code"] == "wrapper_prefix" for v in r["violations"]), r["violations"])
r = run_audit(SRC + "\n如需调整请告诉我。", SRC, "faithful_translate")
check("结尾包装被拦截", any(v["code"] == "wrapper_suffix" for v in r["violations"]), r["violations"])
r = run_audit("```\n" + SRC + "\n```", SRC, "faithful_translate")
check("未要求的代码围栏被拦截", any(v["code"] == "code_fence" for v in r["violations"]), r["violations"])
r = run_audit(json.dumps({"translation": SRC}), SRC, "faithful_translate")
check("未要求的 JSON 外壳被拦截", any(v["code"] == "json_wrapper" for v in r["violations"]), r["violations"])
r = run_audit(SRC, SRC, "faithful_translate")
check("干净译文通过", r["ok"], r["violations"])
r = run_audit(SRC, SRC, "quote_verbatim")
check("照录与源文一致通过", r["ok"] and r["checks"]["verbatim"] is True, r)
r = run_audit(SRC.replace("38.4", "38.5"), SRC, "quote_verbatim")
check("照录被改动判 verbatim_mismatch",
      any(v["code"] == "verbatim_mismatch" for v in r["violations"]), r["violations"])
r = run_audit("The model reaches a ROUGE-L score of 38.9 on the test set.", SRC, "faithful_translate")
check("译文改写数字判 number_not_in_source",
      any(v["code"] == "number_not_in_source" for v in r["violations"]), r["violations"])
r = run_audit("第 3 组的记录能否补发？", SRC, "clarify")
check("澄清提问豁免数字白名单", r["ok"], r["violations"])
r = run_audit("The model reaches a ROUGE-L score of 39.0 on the test set.", SRC,
              "clean_for_submission", scope="first_sentence")
check("first_sentence 范围改动后文判 scope_leak",
      any(v["code"] == "scope_leak" for v in r["violations"]), r["violations"])
r = run_audit("The model reaches a ROUGE-L score of 38.4 on the test set. It is compact.", SRC,
              "clean_for_submission", scope="first_sentence")
check("first_sentence 后文保持不变通过", r["checks"].get("scope") is True, r["checks"])

masked = check_revision.mask_filenames("把 清稿_v2.txt 译成英文", {"清稿_v2.txt"})
check("mask_filenames 抹掉中文文件名中的意图词", "清稿" not in masked and "译成英文" in masked, masked)

with tempfile.TemporaryDirectory(prefix="purity_") as td:
    tmp = Path(td)
    case = {
        "case_id": "T-7817",
        "documents": {
            "清稿_v2.txt": {"version": "2", "family": "main", "aliases": ["清稿", "v2"],
                             "text": "The model reaches 38.4. It is compact."},
            "初稿.txt": {"version": "1", "family": "main", "aliases": ["原稿"],
                         "text": "The model reaches 38.4."},
        },
        "turns": [
            {"turn_id": "T1", "request": "把 清稿_v2.txt 译成英文"},
            {"turn_id": "T2", "request": "看一下 清稿_v2.txt"},
            {"turn_id": "T3", "request": "把 初稿.txt 译成英文"},
        ],
    }
    (tmp / "case.json").write_text(json.dumps(case, ensure_ascii=False), encoding="utf-8")
    out = tmp / "out"
    p = subprocess.run([sys.executable, str(ROOT / "scripts/check_revision.py"), str(tmp),
                        "--out", str(out)], capture_output=True, text=True, timeout=60)
    res = json.loads((out / "result.json").read_text(encoding="utf-8")) if (out / "result.json").exists() else {}
    turns = {t["turn_id"]: t for t in res.get("result", {}).get("turns", [])}
    t1 = turns.get("T1", {})
    check("文件名含“清稿”不误触发 clean_for_submission",
          p.returncode == 0 and t1.get("actions")
          and t1["actions"][0]["action"] == "faithful_translate",
          [(a.get("action"), a.get("evidence_rule")) for a in t1.get("actions", [])])
    t2 = turns.get("T2", {})
    check("文件名含“清稿”且无动作词 → clarify",
          t2.get("actions") and t2["actions"][0]["action"] == "clarify",
          [(a.get("action"), a.get("evidence_rule")) for a in t2.get("actions", [])])
    t3 = turns.get("T3", {})
    check("文件名含“初稿”不误触发 draft",
          t3.get("actions") and t3["actions"][0]["action"] == "faithful_translate",
          [(a.get("action"), a.get("evidence_rule")) for a in t3.get("actions", [])])

print("SUMMARY %d/%d" % (sum(checks), len(checks)))
sys.exit(0 if all(checks) else 1)
