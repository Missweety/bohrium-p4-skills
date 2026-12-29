#!/usr/bin/env python3
"""在真实 SVG 产物注入 transform 几何篡改，复算内容保真检查。"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(os.environ.get("SKILL_ROOT", Path(__file__).resolve().parents[1])).resolve()
checks = []

def check(name, condition, detail=""):
    checks.append(bool(condition))
    print(("PASS " if condition else "FAIL ") + name, detail)

with tempfile.TemporaryDirectory(prefix="svg-count-") as tmp:
    out = Path(tmp) / "out"
    proc = subprocess.run([sys.executable, str(ROOT / "scripts/main.py"),
                           "--case", str(ROOT / "examples/positive"), "--out", str(out)],
                          capture_output=True, text=True, timeout=120)
    check("未注入前真实入口成功", proc.returncode == 0, proc.stdout + proc.stderr)
    svg = out / "figures/fig1.svg"
    text = svg.read_text(encoding="utf-8")
    # transform 会旋转/平移科学图形，但不改变文字、原始坐标或元素计数。
    svg.write_text(text.replace('data-role="membrane"',
                                'data-role="membrane" transform="rotate(180 170 150)"', 1),
                   encoding="utf-8")
    metric = subprocess.run([sys.executable, str(ROOT / "eval/metrics.py"),
                             "--case", str(ROOT / "examples/positive"), "--out", str(out)],
                            capture_output=True, text=True, timeout=120)
    check("新增 transform 几何篡改必须使 content_preserved 失败",
          metric.returncode == 1 and "content_preserved" in metric.stdout,
          {"rc": metric.returncode, "stdout": metric.stdout[-500:], "stderr": metric.stderr[-200:]})
print("SUMMARY %d/%d" % (sum(checks), len(checks)))
sys.exit(0 if all(checks) else 1)
