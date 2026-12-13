#!/usr/bin/env python3
"""examples/selftest.py —— 真实调用入口的端到端自测（G04）。

覆盖：
  P1 正例双语：3 个标签（含拼写错误、µm 单位、长标签），8 项机检全过
  P2 --mode en / P3 --mode zh 两个语言版本同样全过
  N1 缺英文文本        -> blocked / label_text_missing
  N2 框太窄排不下      -> blocked / label_overflow
  N3 原文定位不到      -> blocked / label_not_found
  I1 注入缺陷：把 µ 换成 u -> eval/metrics.py 必须判 fail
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
    tmp = tempfile.mkdtemp(prefix="g04-selftest-")
    try:
        staged=os.path.join(tmp,"examples")
        shutil.copytree(os.path.join(ROOT,"examples"),staged,ignore=shutil.ignore_patterns("_out","__pycache__"))
        POSITIVE=os.path.join(staged,"positive")
        os.rename(os.path.join(POSITIVE,"figure.svg.txt"),os.path.join(POSITIVE,"figure.svg"))
        print("[P1] 正例：中英双语")
        out1 = os.path.join(tmp, "out_bilingual")
        code, stdout, stderr = run([sys.executable, MAIN, "--case", POSITIVE, "--out", out1])
        print("     exit=%d %s" % (code, stdout.splitlines()[0] if stdout else stderr[:200]))
        check("P1 退出码为 0", code == 0, "实际 %d stderr=%s" % (code, stderr[:300]))
        result = load(os.path.join(out1, "result.json"))
        check("P1 status=success", result["status"] == "success", result["status"])
        check("P1 8 项机检全过", all(item["pass"] for item in result["checks"]),
              str([item["id"] for item in result["checks"] if not item["pass"]]))
        for rel in ("figure.svg", "preview.png", "label_audit.json", "run.log", "journal.jsonl"):
            check("P1 产物存在 %s" % rel, os.path.isfile(os.path.join(out1, rel)))
        audit = load(os.path.join(out1, "label_audit.json"))
        by_id = {item["id"]: item for item in audit["labels"]}
        check("P1 L1 渲染为 细胞核 / Nucleus",
              by_id["L1"]["rendered_lines"] == ["细胞核", "Nucleus"],
              str(by_id["L1"]["rendered_lines"]))
        check("P1 L2 渲染为 ATP 合成 / ATP synthesis",
              by_id["L2"]["rendered_lines"] == ["ATP 合成", "ATP synthesis"],
              str(by_id["L2"]["rendered_lines"]))
        check("P1 L3 修正为 5 µm 单行",
              by_id["L3"]["rendered_lines"] == ["5 µm"], str(by_id["L3"]["rendered_lines"]))
        check("P1 全部标签都在声明框内",
              all(item["within_declared_box"] for item in audit["labels"]))

        code, stdout, _ = run([sys.executable, METRICS, "--case", POSITIVE, "--out", out1])
        print("     metrics exit=%d" % code)
        check("P1 metrics 复算通过", code == 0, stdout[-400:])

        for mode, expect in (("en", ["Nucleus", "ATP synthesis", "5 µm"]),
                             ("zh", ["细胞核", "ATP 合成", "5 µm"])):
            print("[P2/P3] --mode %s" % mode)
            out_dir = os.path.join(tmp, "out_%s" % mode)
            code, stdout, _ = run([sys.executable, MAIN, "--case", POSITIVE, "--out", out_dir,
                                   "--mode", mode])
            check("%s 退出码 0" % mode, code == 0, "实际 %d" % code)
            got = [item["rendered_lines"] for item in load(os.path.join(out_dir, "label_audit.json"))["labels"]]
            check("%s 版本文字正确" % mode, [g[0] for g in got] == expect, str(got))
            check("%s 版本每标签单行" % mode, all(len(g) == 1 for g in got), str(got))

        print("[N1..N3] 负例必须被拒绝")
        expectations = [
            ("N1 缺英文文本", "negative_missing_en", "label_text_missing"),
            ("N2 框太窄排不下", "negative_overflow", "label_overflow"),
            ("N3 原文定位不到", "negative_label_not_found", "label_not_found"),
        ]
        for label, folder, expected in expectations:
            out_dir = os.path.join(tmp, "out_%s" % folder)
            code, _, _ = run([sys.executable, MAIN, "--case", os.path.join(staged,folder),
                              "--out", out_dir])
            check("%s 退出码 2" % label, code == 2, "实际 %d" % code)
            payload = load(os.path.join(out_dir, "result.json"))
            check("%s status=blocked" % label, payload["status"] == "blocked", payload["status"])
            check("%s reason.code=%s" % (label, expected),
                  (payload.get("reason") or {}).get("code") == expected, str(payload.get("reason")))
            check("%s 未生成图稿" % label, payload["outputs"] == [])

        print("[I1] 注入缺陷：把输出里的 µ 换成 u")
        out_bad = os.path.join(tmp, "out_injected")
        shutil.copytree(out1, out_bad)
        svg_path = os.path.join(out_bad, "figure.svg")
        with open(svg_path, "r", encoding="utf-8") as handle:
            text = handle.read()
        replaced = text.replace("5 µm", "5 um")
        with open(svg_path, "w", encoding="utf-8") as handle:
            handle.write(replaced)
        check("I1 确实改坏了符号", replaced != text)
        code, stdout, _ = run([sys.executable, METRICS, "--case", POSITIVE, "--out", out_bad])
        check("I1 metrics 判 fail", code == 1, "实际 %d" % code)
        check("I1 指出 text_accuracy 未过", "text_accuracy" in stdout, stdout[-300:])

        print("[D1] 确定性：同一输入重复运行")
        out_rep = os.path.join(tmp, "out_repeat")
        run([sys.executable, MAIN, "--case", POSITIVE, "--out", out_rep])
        with open(os.path.join(out1, "figure.svg"), "r", encoding="utf-8") as handle:
            a = handle.read()
        with open(os.path.join(out_rep, "figure.svg"), "r", encoding="utf-8") as handle:
            b = handle.read()
        check("D1 两次输出 SVG 逐字节一致", a == b)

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
