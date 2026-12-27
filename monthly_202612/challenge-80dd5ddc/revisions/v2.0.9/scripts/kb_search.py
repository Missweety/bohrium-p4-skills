#!/usr/bin/env python3
"""kb_search.py - 在 kb_map.py 生成的段落索引上检索，返回带文件+行号区间的命中。

  python scripts/kb_search.py --index work/kb/chunks.json --query "pH 去除率" --out work/kb/hits.json

排序为词项 IDF 加权（中文按二元字组、英文按词），并在命中中保留 snippet 供逐字引用；
只返回索引中真实存在的段落，不生成摘要或推测内容。
"""
import argparse
import json
import re
import sys

WORD_RE = re.compile(r"[a-z0-9][a-z0-9\-_.]{1,}")


def tokenize(s):
    low = s.lower()
    cjk = [c for c in low if "\u4e00" <= c <= "\u9fff"]
    return set(WORD_RE.findall(low)) | {cjk[i] + cjk[i + 1] for i in range(len(cjk) - 1)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--index", default="work/kb/chunks.json")
    ap.add_argument("--query", required=True)
    ap.add_argument("--out", default="work/kb/hits.json")
    ap.add_argument("--topk", type=int, default=8)
    a = ap.parse_args()

    chunks = json.load(open(a.index, encoding="utf-8"))
    qt = tokenize(a.query)
    toks = [tokenize(c["text"] + " " + c["file"]) for c in chunks]
    df = {}
    for t in toks:
        for k in t:
            df[k] = df.get(k, 0) + 1
    scored = []
    for c, t in zip(chunks, toks):
        hit = qt & t
        if hit:
            score = sum((len(chunks) / (1 + df[k])) ** 0.5 for k in hit) / (len(t) ** 0.5 + 1)
            scored.append((round(score + 0.4 * len(hit & tokenize(c["file"])), 4), c))
    scored.sort(key=lambda x: -x[0])
    hits = [{"rank": i + 1, "score": s, "cite": c["cid"], "file": c["file"],
             "locator": "L%d-%d" % (c["start_line"], c["end_line"]),
             "approx_lines": c["approx_lines"], "snippet": c["text"][:240]}
            for i, (s, c) in enumerate(scored[:a.topk])]
    json.dump({"query": a.query, "terms": sorted(qt), "matches": len(scored), "hits": hits},
              open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("query=%r hits=%d/%d" % (a.query, len(hits), len(scored)))
    for h in hits:
        print("  %s %s %s" % (h["cite"], h["locator"], h["file"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
