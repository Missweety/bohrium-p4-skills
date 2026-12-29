#!/usr/bin/env python3
"""db_extract.py — 只读 SQLite 查询/导出为 CSV（纯标准库 sqlite3）。

用法:
  python3 scripts/db_extract.py --db file.sqlite --list-tables
  python3 scripts/db_extract.py --db file.sqlite --table iris --out iris.csv [--limit 100]
  python3 scripts/db_extract.py --db file.sqlite --sql "SELECT * FROM iris WHERE ..." --out out.csv

规则：
- 数据库以 URI mode=ro 只读打开，永不写入；
- 只接受单条 SELECT / WITH 查询，拒绝写操作、PRAGMA、ATTACH 与多语句；
- 缺表时列出实际存在的表名；空结果报 empty_result 且不生成空壳 CSV；
- stdout 输出 JSON 统计（db/csv 的 sha256、行数、列名、各列 NULL 计数）。

退出码: 0 成功; 1 查询/表错误; 2 用法或 IO 错误。
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import sqlite3
import sys

FORBIDDEN = re.compile(
    r"\b(insert|update|delete|drop|alter|create|replace|attach|detach|pragma|vacuum|reindex|trigger)\b",
    re.I)


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _connect_ro(path):
    uri = "file:%s?mode=ro" % os.path.abspath(path).replace("?", "%3f").replace("#", "%23")
    conn = sqlite3.connect(uri, uri=True)
    conn.execute("PRAGMA query_only = ON")
    return conn


def _validate_sql(sql):
    text = (sql or "").strip()
    if not text:
        return "empty_query"
    body = text.rstrip(";").strip()
    if ";" in body:
        return "multi_statement"
    if FORBIDDEN.search(body):
        return "non_select_query"
    if not re.match(r"^(select|with)\b", body, re.I):
        return "non_select_query"
    return ""


def _tables(conn):
    rows = conn.execute(
        "SELECT name, type FROM sqlite_master WHERE type IN ('table','view') "
        "AND name NOT LIKE 'sqlite_%' ORDER BY name").fetchall()
    return [{"name": r[0], "type": r[1]} for r in rows]


def _dump_csv(path, columns, rows):
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(columns)
        for r in rows:
            w.writerow(["" if v is None else v for v in r])


def main(argv=None):
    ap = argparse.ArgumentParser(description="只读 SQLite → CSV")
    ap.add_argument("--db", required=True)
    ap.add_argument("--list-tables", action="store_true")
    ap.add_argument("--table", default="")
    ap.add_argument("--sql", default="")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--out", default="")
    a = ap.parse_args(argv)
    if not os.path.isfile(a.db):
        print(json.dumps({"ok": False, "error": "db_not_found", "path": a.db}, ensure_ascii=False))
        return 2
    try:
        db_sha_before = _sha256(a.db)
        conn = _connect_ro(a.db)
    except (OSError, sqlite3.Error) as exc:
        print(json.dumps({"ok": False, "error": "db_unreadable", "detail": str(exc)}, ensure_ascii=False))
        return 2
    try:
        if a.list_tables:
            print(json.dumps({"ok": True, "db": a.db, "db_sha256": db_sha_before,
                              "tables": _tables(conn)}, ensure_ascii=False))
            return 0
        if not a.out:
            print(json.dumps({"ok": False, "error": "missing_out"}, ensure_ascii=False))
            return 2
        tables = [t["name"] for t in _tables(conn)]
        if a.table and not a.sql:
            if a.table not in tables:
                print(json.dumps({"ok": False, "error": "table_not_found", "table": a.table,
                                  "available_tables": tables}, ensure_ascii=False))
                return 1
            q_table = '"' + a.table.replace('"', '""') + '"'
            sql = "SELECT * FROM %s" % q_table
            if a.limit and a.limit > 0:
                sql += " LIMIT %d" % a.limit
        else:
            sql = a.sql.strip() if a.sql else ""
            why = _validate_sql(sql)
            if why:
                print(json.dumps({"ok": False, "error": why, "sql": sql}, ensure_ascii=False))
                return 1
            if a.limit and a.limit > 0 and not re.search(r"\blimit\b", sql, re.I):
                sql = sql.rstrip(";").rstrip() + " LIMIT %d" % a.limit
        try:
            cur = conn.execute(sql)
            columns = [d[0] for d in (cur.description or [])]
            rows = cur.fetchall()
        except sqlite3.Error as exc:
            print(json.dumps({"ok": False, "error": "query_failed", "detail": str(exc),
                              "sql": sql}, ensure_ascii=False))
            return 1
        if not columns:
            print(json.dumps({"ok": False, "error": "no_result_columns", "sql": sql}, ensure_ascii=False))
            return 1
        if len(rows) == 0:
            print(json.dumps({"ok": False, "error": "empty_result", "sql": sql,
                              "columns": columns}, ensure_ascii=False))
            return 1
        _dump_csv(a.out, columns, rows)
        null_counts = {c: sum(1 for r in rows if r[i] is None) for i, c in enumerate(columns)}
        db_sha_after = _sha256(a.db)
        print(json.dumps({
            "ok": True, "db": os.path.abspath(a.db), "db_sha256": db_sha_after,
            "readonly_unchanged": db_sha_after == db_sha_before,
            "csv": os.path.abspath(a.out), "csv_sha256": _sha256(a.out),
            "sql": sql, "rows": len(rows), "columns": columns, "null_counts": null_counts,
        }, ensure_ascii=False))
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
