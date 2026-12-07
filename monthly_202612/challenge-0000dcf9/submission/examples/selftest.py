#!/usr/bin/env python3
"""examples/selftest.py —— 真实调用入口的端到端自测（G03）。

覆盖：
  P1 正例两轮连续修改：第 2 轮基于第 1 轮结果，改囊泡材质、保住图例与细胞核红
  N1 第 2 轮仍挂 v1（会丢改动）      -> blocked / stale_base_version
  N2 修改区域越界                    -> blocked / region_invalid
  N3 渐变材质（未实现）              -> blocked / unsupported_change
  I1 注入缺陷：把保护区涂白            -> eval/metrics.py 必须判 fail
  D1 确定性：同一输入跑两次，结果 PNG 逐字节一致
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
    tmp = tempfile.mkdtemp(prefix="g03-selftest-")
    try:
        print("[P1] 正例：两轮连续局部修改")
        out1 = os.path.join(tmp, "out_positive")
        code, stdout, stderr = run([sys.executable, MAIN, "--case", POSITIVE, "--out", out1])
        print("     exit=%d %s" % (code, stdout.splitlines()[0] if stdout else stderr[:200]))
        check("P1 退出码为 0", code == 0, "实际 %d stderr=%s" % (code, stderr[:300]))
        result = load(os.path.join(out1, "result.json"))
        check("P1 status=success", result["status"] == "success", result["status"])
        check("P1 6 项机检全过", all(item["pass"] for item in result["checks"]),
              str([item["id"] for item in result["checks"] if not item["pass"]]))
        for rel in ("versions/r1.png", "versions/r2.png", "before_after/r1.png",
                    "before_after/r2.png", "diff/r1.png", "edit_log.json",
                    "version_chain.json", "run.log", "journal.jsonl"):
            check("P1 产物存在 %s" % rel, os.path.isfile(os.path.join(out1, rel)))

        chain = load(os.path.join(out1, "version_chain.json"))
        check("P1 版本链为 v1 -> r1 -> r2",
              [node["version"] for node in chain["nodes"]] == ["v1", "r1", "r2"],
              str([node["version"] for node in chain["nodes"]]))
        check("P1 链上父节点闭合",
              chain["nodes"][1]["parent"] == "v1" and chain["nodes"][2]["parent"] == "r1")

        log = load(os.path.join(out1, "edit_log.json"))
        check("P1 修改记录 2 轮", len(log["rounds"]) == 2, str(len(log["rounds"])))
        check("P1 第 2 轮记录了保护区",
              len(log["rounds"][1]["protected"]) == 1)

        code, stdout, _ = run([sys.executable, METRICS, "--case", POSITIVE, "--out", out1])
        print("     metrics exit=%d" % code)
        check("P1 metrics 复算通过", code == 0, stdout[-400:])

        print("[N1..N3] 负例必须被拒绝")
        expectations = [
            ("N1 第 2 轮仍挂旧底图", "negative_stale_base", "stale_base_version"),
            ("N2 修改区域越界", "negative_region_out_of_bounds", "region_invalid"),
            ("N3 未实现的修改类型", "negative_unsupported_change", "unsupported_change"),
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
            check("%s 未交付任何版本图" % label, payload["outputs"] == [])

        print("[I1] 注入缺陷：把第 2 轮结果里的保护区涂白")
        out_bad = os.path.join(tmp, "out_injected")
        shutil.copytree(out1, out_bad)
        from PIL import Image, ImageDraw
        bad_png = os.path.join(out_bad, "versions", "r2.png")
        with Image.open(bad_png) as image:
            canvas = image.convert("RGB")
        ImageDraw.Draw(canvas).rectangle([20, 18, 216, 78], fill=(255, 255, 255))
        canvas.save(bad_png, "PNG")
        code, stdout, _ = run([sys.executable, METRICS, "--case", POSITIVE, "--out", out_bad])
        check("I1 metrics 判 fail", code == 1, "实际 %d" % code)
        check("I1 指出 protected_intact 未过", "protected_intact" in stdout, stdout[-300:])

        print("[D1] 确定性：同一输入重复运行")
        out_rep = os.path.join(tmp, "out_repeat")
        run([sys.executable, MAIN, "--case", POSITIVE, "--out", out_rep])
        same = True
        for name in ("r1.png", "r2.png"):
            with open(os.path.join(out1, "versions", name), "rb") as handle:
                a = handle.read()
            with open(os.path.join(out_rep, "versions", name), "rb") as handle:
                b = handle.read()
            same = same and a == b
        check("D1 两次结果 PNG 逐字节一致", same)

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
