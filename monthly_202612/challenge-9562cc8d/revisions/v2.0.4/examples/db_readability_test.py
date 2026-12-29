#!/usr/bin/env python3
"""SQLite 只读导出（db_extract）与图件可读性（readability_check）探针。"""
import json
import os
from pathlib import Path
import sqlite3
import struct
import subprocess
import sys
import tempfile
import zlib

ROOT = Path(os.environ.get("SKILL_ROOT", Path(__file__).resolve().parents[1])).resolve()
DBX = ROOT / "scripts" / "db_extract.py"
RDC = ROOT / "scripts" / "readability_check.py"
PROF = ROOT / "scripts" / "data_profile.py"
checks = []


def check(name, cond, detail=""):
    checks.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name, detail)


def run(script, args):
    return subprocess.run([sys.executable, str(script)] + args, capture_output=True, text=True, timeout=60)


def make_png(path, w=1004, h=709, dpi=300):
    sig = b"\x89PNG\r\n\x1a\n"

    def chunk(ctype, data):
        return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", zlib.crc32(ctype + data) & 0xffffffff)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    ppm = int(round(dpi / 0.0254))
    phys = struct.pack(">IIB", ppm, ppm, 1)
    raw = b"".join(b"\x00" + b"\xff\xff\xff" * w for _ in range(min(h, 2)))
    idat = zlib.compress(raw)
    with open(path, "wb") as fh:
        fh.write(sig + chunk(b"IHDR", ihdr) + chunk(b"pHYs", phys) + chunk(b"IDAT", idat) + chunk(b"IEND", b""))


SVG_OK = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 340 240">'
          '<title>Mean capacity by material</title><desc>Bar chart of capacity (mAh/g).</desc>'
          '<text x="10" y="20" font-size="8">Capacity</text></svg>')

with tempfile.TemporaryDirectory(prefix="viz_tools_") as td:
    tmp = Path(td)
    db = tmp / "lab.sqlite"
    conn = sqlite3.connect(db)
    conn.execute("CREATE TABLE iris (sepal_len REAL, sepal_wid REAL, species TEXT)")
    conn.executemany("INSERT INTO iris VALUES (?,?,?)",
                     [(5.1, 3.5, "setosa"), (7.0, None, "versicolor"), (6.3, 3.3, "setosa")])
    conn.commit()
    conn.close()
    sha_before = __import__("hashlib").sha256(db.read_bytes()).hexdigest()

    r = run(DBX, ["--db", str(db), "--list-tables"])
    lt = json.loads(r.stdout) if r.stdout.strip() else {}
    check("db_extract --list-tables 列出表", r.returncode == 0
          and [t["name"] for t in lt.get("tables", [])] == ["iris"], lt)

    out_csv = tmp / "iris.csv"
    r = run(DBX, ["--db", str(db), "--table", "iris", "--out", str(out_csv)])
    st = json.loads(r.stdout) if r.stdout.strip() else {}
    check("db_extract --table 导出 CSV 与统计", r.returncode == 0 and st.get("ok") is True
          and st.get("rows") == 3 and st.get("columns") == ["sepal_len", "sepal_wid", "species"]
          and st.get("null_counts", {}).get("sepal_wid") == 1, st)
    check("db_extract 只读不改库", st.get("readonly_unchanged") is True
          and __import__("hashlib").sha256(db.read_bytes()).hexdigest() == sha_before)

    r2 = run(PROF, ["--input", str(out_csv), "--out", str(tmp / "prof")])
    check("导出的 CSV 可被 data_profile 读取", r2.returncode == 0, (r2.stderr or "")[-200:])

    out_sql = tmp / "agg.csv"
    r3 = run(DBX, ["--db", str(db), "--sql", "SELECT species, COUNT(*) AS n FROM iris GROUP BY species", "--out", str(out_sql)])
    s3 = json.loads(r3.stdout) if r3.stdout.strip() else {}
    check("db_extract --sql 聚合查询", r3.returncode == 0 and s3.get("rows") == 2, s3)

    r4 = run(DBX, ["--db", str(db), "--sql", "DROP TABLE iris", "--out", str(tmp / "x.csv")])
    check("拒绝写操作", r4.returncode == 1 and json.loads(r4.stdout).get("error") == "non_select_query", r4.stdout)
    r5 = run(DBX, ["--db", str(db), "--sql", "SELECT 1; SELECT 2", "--out", str(tmp / "x.csv")])
    check("拒绝多语句", r5.returncode == 1 and json.loads(r5.stdout).get("error") == "multi_statement", r5.stdout)
    r6 = run(DBX, ["--db", str(db), "--table", "nope", "--out", str(tmp / "x.csv")])
    d6 = json.loads(r6.stdout) if r6.stdout.strip() else {}
    check("缺表时列出实际表名", r6.returncode == 1 and d6.get("error") == "table_not_found"
          and "iris" in d6.get("available_tables", []), d6)
    r7 = run(DBX, ["--db", str(db), "--sql", "SELECT * FROM nope", "--out", str(tmp / "x.csv")])
    check("坏 SQL 报 query_failed", r7.returncode == 1 and json.loads(r7.stdout).get("error") == "query_failed", r7.stdout)
    empty_csv = tmp / "empty.csv"
    r8 = run(DBX, ["--db", str(db), "--sql", "SELECT * FROM iris WHERE 0", "--out", str(empty_csv)])
    check("空结果不生成空壳 CSV", r8.returncode == 1 and json.loads(r8.stdout).get("error") == "empty_result"
          and not empty_csv.exists(), r8.stdout)

    # ---- readability_check ----
    png = tmp / "fig.png"
    make_png(png)
    svg = tmp / "fig.svg"
    svg.write_text(SVG_OK, encoding="utf-8")
    r = run(RDC, ["--png", str(png), "--svg", str(svg), "--palette", "#1f77b4,#ff7f0e,#2ca02c",
                  "--font-pt", "8", "--categories", "3", "--width-mm", "85", "--second-encoding", "shape",
                  "--json", str(tmp / "rd.json")])
    rd = json.loads((tmp / "rd.json").read_text(encoding="utf-8")) if (tmp / "rd.json").exists() else {}
    check("合规图件通过可读性检查", r.returncode == 0 and rd.get("ok") is True
          and rd.get("metrics", {}).get("dpi") == 300.0, rd.get("errors"))

    png72 = tmp / "fig72.png"
    make_png(png72, dpi=72)
    r = run(RDC, ["--png", str(png72), "--json", str(tmp / "rd2.json")])
    rd2 = json.loads((tmp / "rd2.json").read_text(encoding="utf-8"))
    check("低 DPI 报 dpi_below_min", r.returncode == 1
          and any(e["code"] == "dpi_below_min" for e in rd2["errors"]), rd2["errors"])

    r = run(RDC, ["--png", str(png), "--width-mm", "180", "--json", str(tmp / "rd3.json")])
    rd3 = json.loads((tmp / "rd3.json").read_text(encoding="utf-8"))
    check("栏宽不符报 width_mm_mismatch", any(e["code"] == "width_mm_mismatch" for e in rd3["errors"]),
          rd3["errors"])

    svg_bad = tmp / "bad.svg"
    svg_bad.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10">'
                       '<text font-size="5">tiny</text></svg>', encoding="utf-8")
    r = run(RDC, ["--svg", str(svg_bad), "--json", str(tmp / "rd4.json")])
    rd4 = json.loads((tmp / "rd4.json").read_text(encoding="utf-8"))
    codes4 = [e["code"] for e in rd4["errors"]]
    check("SVG 缺 title 与字号过小均报错", "svg_title_missing" in codes4 and "font_too_small" in codes4, codes4)

    r = run(RDC, ["--palette", "#1f77b4,#2077b4", "--json", str(tmp / "rd5.json")])
    rd5 = json.loads((tmp / "rd5.json").read_text(encoding="utf-8"))
    check("近似色冲突报 color_conflict", any(e["code"] == "color_conflict" for e in rd5["errors"]),
          rd5["errors"])
    r = run(RDC, ["--palette", "#ff0000,#008080", "--json", str(tmp / "rd6.json")])
    rd6 = json.loads((tmp / "rd6.json").read_text(encoding="utf-8"))
    check("灰度亮度冲突报 grayscale_conflict",
          any(e["code"] == "grayscale_conflict" for e in rd6["errors"]), rd6["errors"])

    r = run(RDC, ["--palette", "#1f77b4,#ff7f0e", "--categories", "9", "--json", str(tmp / "rd7.json")])
    rd7 = json.loads((tmp / "rd7.json").read_text(encoding="utf-8"))
    check("类别 >8 与无第二重编码给出警告",
          any(w["code"] == "too_many_categories" for w in rd7["warnings"])
          and any(w["code"] == "no_second_encoding" for w in rd7["warnings"])
          and r.returncode == 0, rd7["warnings"])

print("SUMMARY %d/%d" % (sum(checks), len(checks)))
sys.exit(0 if all(checks) else 1)
