#!/usr/bin/env python3
"""examples/selftest.py —— 真实调用入口的端到端自测（G02）。

覆盖：
  P1 正例竖版：7 节点 / 7 关系 / 1 条回边，9 项机检全过
  P2 同一用例改横版：--orientation horizontal 后仍全过（横竖版都支持）
  N1 关系引用不存在的节点        -> blocked / unknown_node_ref
  N2 关系清单为空                -> blocked / empty_relations
  N3 画布放不下 7 层节点         -> blocked / canvas_too_small
  I1 注入缺陷：删掉一条关系的箭头 -> eval/metrics.py 必须判 fail
  D1 确定性：同一输入跑两次，SVG 逐字节一致
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAIN = os.path.join(ROOT, "scripts", "main.py")
METRICS = os.path.join(ROOT, "eval", "metrics.py")
POSITIVE = os.path.join(ROOT, "examples", "positive")
sys.path.insert(0, os.path.join(ROOT, "scripts"))

FAILURES = []
COUNT = [0]


def check(label, condition, detail=""):
    COUNT[0] += 1
    if condition:
        print("  ok   %s" % label)
    else:
        print("  FAIL %s %s" % (label, detail))
        FAILURES.append("%s %s" % (label, detail))


def run(cmd):
    proc = subprocess.run(cmd, capture_output=True, text=True)
    return proc.returncode, proc.stdout.strip(), proc.stderr.strip()


def load(path):
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def main() -> int:
    tmp = tempfile.mkdtemp(prefix="g02-selftest-")
    try:
        print("[P1] 正例：竖版重排 7 节点 / 7 关系")
        out1 = os.path.join(tmp, "out_vertical")
        code, stdout, stderr = run([sys.executable, MAIN, "--case", POSITIVE, "--out", out1])
        print("     exit=%d %s" % (code, stdout.splitlines()[0] if stdout else stderr[:200]))
        check("P1 退出码为 0", code == 0, "实际 %d stderr=%s" % (code, stderr[:300]))
        result = load(os.path.join(out1, "result.json"))
        check("P1 status=success", result["status"] == "success", result["status"])
        check("P1 9 项机检全过", all(item["pass"] for item in result["checks"]),
              str([item["id"] for item in result["checks"] if not item["pass"]]))
        for rel in ("relation_graph.svg", "relation_graph.png", "relation_audit.json",
                    "revision_log.json", "run.log", "journal.jsonl"):
            check("P1 产物存在 %s" % rel, os.path.isfile(os.path.join(out1, rel)))
        audit = load(os.path.join(out1, "relation_audit.json"))
        check("P1 审计覆盖 7 条关系", len(audit["relations"]) == 7, str(len(audit["relations"])))
        check("P1 每条关系 tip 都落在目标节点内",
              all(item["tip_inside_target"] and item["tail_inside"] for item in audit["relations"]))
        back = [item for item in audit["relations"] if item["routed_as_back_edge"]]
        check("P1 抑制回边被识别并绕行", len(back) == 1, str(len(back)))

        code, stdout, _ = run([sys.executable, METRICS, "--case", POSITIVE, "--out", out1])
        print("     metrics exit=%d" % code)
        check("P1 metrics 复算通过", code == 0, stdout[-400:])

        print("[P2] 同一用例改横版")
        out2 = os.path.join(tmp, "out_horizontal")
        code, stdout, stderr = run([sys.executable, MAIN, "--case", POSITIVE, "--out", out2,
                                    "--orientation", "horizontal"])
        check("P2 退出码为 0", code == 0, "实际 %d %s" % (code, stderr[:200]))
        result2 = load(os.path.join(out2, "result.json"))
        check("P2 status=success", result2["status"] == "success", result2["status"])
        check("P2 版面方向记录为 horizontal",
              load(os.path.join(out2, "revision_log.json"))["target_orientation"] == "horizontal")

        print("[N1..N3] 负例必须被拒绝")
        expectations = [
            ("N1 关系引用不存在的节点", "negative_unknown_node", "unknown_node_ref"),
            ("N2 关系清单为空", "negative_empty_relations", "empty_relations"),
            ("N3 画布放不下", "negative_canvas_too_small", "canvas_too_small"),
        ]
        for label, folder, expected in expectations:
            out_dir = os.path.join(tmp, "out_%s" % folder)
            code, _, _ = run([sys.executable, MAIN, "--case", os.path.join(ROOT, "examples", folder),
                              "--out", out_dir])
            check("%s 退出码 2" % label, code == 2, "实际 %d" % code)
            payload = load(os.path.join(out_dir, "result.json"))
            check("%s status=blocked" % label, payload["status"] == "blocked", payload["status"])
            check("%s reason.code=%s" % (label, expected),
                  (payload.get("reason") or {}).get("code") == expected, str(payload.get("reason")))
            check("%s 未生成图稿" % label, payload["outputs"] == [])

        print("[I1] 注入缺陷：删掉 r5 的箭头多边形")
        out_bad = os.path.join(tmp, "out_injected")
        shutil.copytree(out1, out_bad)
        import svgcore as S
        svg_path = os.path.join(out_bad, "relation_graph.svg")
        tree = S.load(svg_path)
        removed = 0
        for parent in tree.getroot().iter():
            for child in list(parent):
                if (S.local(child.tag) == "polygon"
                        and child.get("data-arrow-for") == "r5"
                        and child.get("data-arrow-end") == "target"):
                    parent.remove(child)
                    removed += 1
        S.save(tree, svg_path)
        check("I1 确实删掉了 1 个箭头", removed == 1, str(removed))
        code, stdout, _ = run([sys.executable, METRICS, "--case", POSITIVE, "--out", out_bad])
        check("I1 metrics 判 fail", code == 1, "实际 %d" % code)
        check("I1 指出 arrow_direction 未过", "arrow_direction" in stdout, stdout[-300:])

        print("[D1] 确定性：同一输入重复运行")
        with open(os.path.join(out1, "relation_graph.svg"), "r", encoding="utf-8") as handle:
            first = handle.read()
        out3 = os.path.join(tmp, "out_repeat")
        run([sys.executable, MAIN, "--case", POSITIVE, "--out", out3])
        with open(os.path.join(out3, "relation_graph.svg"), "r", encoding="utf-8") as handle:
            second = handle.read()
        check("D1 两次输出逐字节一致", first == second)

        print("[L1] 包资源上限")
        text_files, total, binary, too_big = 0, 0, 0, []
        for dirpath, _, filenames in os.walk(ROOT):
            if any(part in dirpath for part in (".git", "__pycache__")):
                continue
            for name in filenames:
                path = os.path.join(dirpath, name)
                size = os.path.getsize(path)
                total += size
                try:
                    with open(path, "r", encoding="utf-8") as handle:
                        handle.read(4096)
                    text_files += 1
                except (UnicodeDecodeError, OSError):
                    binary += 1
                if size > 500 * 1024:
                    too_big.append(os.path.relpath(path, ROOT))
        check("L1 文本文件数 <= 50（实际 %d，二进制 %d）" % (text_files, binary), text_files <= 50)
        check("L1 单文件 <= 500KB", not too_big, str(too_big))
        check("L1 包体 <= 2MB（实际 %.0f KB）" % (total / 1024.0), total <= 2 * 1024 * 1024)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print("\n%d 项断言，%d 项失败" % (COUNT[0], len(FAILURES)))
    if FAILURES:
        for item in FAILURES:
            print("  - %s" % item)
        return 1
    print("SELFTEST PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
