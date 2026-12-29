#!/usr/bin/env python3
"""examples/selftest.py —— 真实调用入口脚本的端到端自测。

覆盖：
  P1 正例（2 张图，风格从"各画各的"统一到同一套 token）
  N1 必需对象缺配色        -> 必须 blocked / palette_incomplete
  N2 绑定引用未声明素材    -> 必须 blocked / binding_unknown_asset
  N3 图稿是位图 PNG        -> 必须 blocked / figure_not_vector
  I1 注入缺陷（把一张图改回调色板外颜色）-> eval/metrics.py 必须判 fail
  R1 复用已确认 profile 再跑一次 -> profile_id 稳定、产物逐字节一致

自测既断言"正例过"，也断言"负例被拒"，任何一条不满足即退出码 1。
"""
from __future__ import annotations

import base64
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
CHECKS = [0]


def check(label, condition, detail=""):
    CHECKS[0] += 1
    if condition:
        print("  ok   %s" % label)
    else:
        print("  FAIL %s %s" % (label, detail))
        FAILURES.append("%s %s" % (label, detail))


def run(cmd):
    proc = subprocess.run(cmd, capture_output=True, text=True)
    return proc.returncode, proc.stdout.strip(), proc.stderr.strip()


def load_json(path):
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def case_payload(only_ids=None, **override):
    with open(os.path.join(POSITIVE, "case.json"), "r", encoding="utf-8") as handle:
        payload = json.load(handle)
    payload["figures"] = [dict(fig, file=os.path.join(POSITIVE, fig["file"]))
                          for fig in payload["figures"]]
    if only_ids is not None:
        payload["figures"] = [f for f in payload["figures"] if f["id"] in only_ids]
    payload.update(override)
    return payload


def main() -> int:
    tmp = tempfile.mkdtemp(prefix="g01-selftest-")
    try:
        # ---------------- P1 正例 ---------------- #
        print("[P1] 正例：两张系列图统一风格")
        out1 = os.path.join(tmp, "out_positive")
        code, stdout, stderr = run([sys.executable, MAIN, "--case", POSITIVE, "--out", out1])
        print("     exit=%d %s" % (code, stdout.splitlines()[0] if stdout else stderr[:200]))
        check("P1 退出码为 0", code == 0, "实际 %d, stderr=%s" % (code, stderr[:300]))
        result1 = load_json(os.path.join(out1, "result.json"))
        check("P1 status=success", result1["status"] == "success", result1["status"])
        check("P1 全部机检项通过",
              all(item["pass"] for item in result1["checks"]),
              str([item["id"] for item in result1["checks"] if not item["pass"]]))
        for rel in ("figures/fig1.svg", "figures/fig2.svg", "previews/fig1.png",
                    "previews/fig2.png", "style_profile.json", "asset_map.json",
                    "change_report.json", "run.log", "journal.jsonl"):
            check("P1 产物存在 %s" % rel, os.path.isfile(os.path.join(out1, rel)))
        check("P1 每张图都有实际属性改动",
              all(item["attribute_changes"] > 0 for item in
                  load_json(os.path.join(out1, "change_report.json"))["figures"]))
        profile1 = load_json(os.path.join(out1, "style_profile.json"))
        check("P1 profile 含 color token",
              all("color.%s" % role in profile1["tokens"] for role in
                  profile1["palette"]))

        code, stdout, _ = run([sys.executable, METRICS, "--case", POSITIVE, "--out", out1])
        print("     metrics exit=%d" % code)
        check("P1 metrics 复算通过", code == 0, stdout[-400:])

        # ---------------- N1 / N2 / N3 负例 ---------------- #
        negative_expectations = [
            ("N1 必需对象缺配色", "negative_palette_incomplete", "palette_incomplete"),
            ("N2 绑定引用未声明素材", "negative_unknown_asset", "binding_unknown_asset"),
            ("N3 图稿是位图", "negative_bitmap_figure", "figure_not_vector"),
        ]
        for label, folder, expected in negative_expectations:
            print("[%s] 负例：%s" % (label.split()[0], folder))
            out_dir = os.path.join(tmp, "out_%s" % folder)
            case_dir = os.path.join(ROOT, "examples", folder)
            if folder == "negative_bitmap_figure":
                staged = os.path.join(tmp, folder)
                os.makedirs(staged, exist_ok=True)
                shutil.copyfile(os.path.join(case_dir, "case.json"), os.path.join(staged, "case.json"))
                with open(os.path.join(case_dir, "figure_a.base64.txt"), "rb") as encoded:
                    bitmap = base64.b64decode(encoded.read())
                with open(os.path.join(staged, "figure_a.png"), "wb") as image:
                    image.write(bitmap)
                case_dir = staged

            code, stdout, stderr = run([sys.executable, MAIN, "--case", case_dir, "--out", out_dir])
            check("%s 被拒绝（退出码 2）" % label, code == 2, "实际 %d" % code)
            result = load_json(os.path.join(out_dir, "result.json"))
            reason = result.get("reason") or {}
            check("%s status=blocked" % label, result["status"] == "blocked", result["status"])
            check("%s reason.code=%s" % (label, expected), reason.get("code") == expected,
                  str(reason))
            check("%s outputs 为空" % label, result["outputs"] == [])

        # ---------------- I1 注入缺陷 ---------------- #
        print("[I1] 注入缺陷：把 fig1 的一个对象改成调色板外颜色")
        out_bad = os.path.join(tmp, "out_injected")
        shutil.copytree(out1, out_bad)
        svg_path = os.path.join(out_bad, "figures", "fig1.svg")
        with open(svg_path, "r", encoding="utf-8") as handle:
            text = handle.read()
        text = text.replace('fill="#2F6DB5"', 'fill="#FF00FF"')
        with open(svg_path, "w", encoding="utf-8") as handle:
            handle.write(text)
        code, stdout, _ = run([sys.executable, METRICS, "--case", POSITIVE, "--out", out_bad])
        check("I1 metrics 判 fail（退出码 1）", code == 1, "实际 %d" % code)
        check("I1 明确指出 palette_consistency 未过", "palette_consistency" in stdout, stdout[-300:])

        # ---------------- R1 复用 profile ---------------- #
        print("[R1] 复用已确认的 style_profile.json 重跑")
        out_reuse = os.path.join(tmp, "out_reuse")
        code, stdout, stderr = run([sys.executable, MAIN, "--case", POSITIVE, "--out", out_reuse,
                                   "--profile", os.path.join(out1, "style_profile.json")])
        check("R1 退出码为 0", code == 0, "实际 %d %s" % (code, stderr[:200]))
        profile2 = load_json(os.path.join(out_reuse, "style_profile.json"))
        check("R1 profile_id 稳定", profile1["profile_id"] == profile2["profile_id"],
              "%s != %s" % (profile1["profile_id"], profile2["profile_id"]))
        same = True
        for name in ("fig1.svg", "fig2.svg"):
            with open(os.path.join(out1, "figures", name), "r", encoding="utf-8") as handle:
                a = handle.read()
            with open(os.path.join(out_reuse, "figures", name), "r", encoding="utf-8") as handle:
                b = handle.read()
            same = same and a == b
        check("R1 复用后产物逐字节一致", same)

        # ---------------- 资源上限 ---------------- #
        print("[L1] 包资源上限")
        text_files, total = 0, 0
        too_big = []
        binary = 0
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

    print("\n%d 项断言，%d 项失败" % (CHECKS[0], len(FAILURES)))
    if FAILURES:
        for item in FAILURES:
            print("  - %s" % item)
        return 1
    print("SELFTEST PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
