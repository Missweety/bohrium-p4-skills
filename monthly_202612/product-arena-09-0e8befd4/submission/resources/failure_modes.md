# 失败模式与降级规则

原则：**宁可少给，不可编造**。任何失败都要写进 `result.json` 的 `status` / `status_reason` /
`limits` / `uncertainty`，并且进程退出码为 0。

| # | 触发条件 | 可观察现象 | 脚本处置 | 最终 status |
|---|---|---|---|---|
| F1 | `/input` 为空或只有 `case.json` | `nanopublications` 为 0 | `run_case.py` 直接写失败结果，不调用抽取 | `failed` |
| F2 | 只有图片/扫描版 PDF（无文本层） | PDF 抽取字母数 < 400 | 报“OCR 不可用”，不猜内容 | `failed` |
| F3 | 没有 `pdftotext`（poppler 缺失） | `extraction_report.pdf_engine_used=stdlib` | 改用纯标准库 zlib+内容流解析，标 “best effort” | `success`/`partial` |
| F4 | 双栏排版、跨栏句子或断词（`schizo- phrenia`） | 句子出现换行拼接 | 先按栏切分再拼句；`canon()` 去连字符；校验按块回退 | `success`（并在 `provenance` 记录 col） |
| F5 | 句子匹配不到受控谓词 | `candidate.draft_status=not_extracted` | 写入 `candidates.json` 与 `external_evidence.unmapped_candidates`，**不生成断言** | `success`/`partial` |
| F6 | 谓词被人工改成词表外的 URI | 校验报 `predicate_not_in_vocab` | 该条判 fail，不进入 validated 集合 | `partial` |
| F7 | 实体歧义（代词、this/these 指代） | `review.flags` 含 `anaphora_subject_or_object` | 保留条目但降置信度，标记需人工复核 | `success`（带 flags） |
| F8 | 表格/脚注导致行序错乱 | `has_gap` 块 | 该块整段跳过，不计入分子/分母 | `partial` |
| F9 | 句子过长（> 45 词）或同句多事实 | `possible_compound_operand` / `long_object` | 保留一条 + 标记，避免过度切分造成曲解 | `success`（带 flags） |
| F10 | 材料格式不支持（仅 csv/图片） | 字母数不足 | 明确原因，不生成断言 | `failed`/`partial` |

## 负向用例（证明校验器不是“永远通过”）

在 demo 产物上删掉第 1 条的 `provenance.quote` 与 `provenance.location`，再跑校验：

```bash
python3 - <<'PY'
import json
d = json.load(open("outputs/demo/nanopubs.json"))
d["nanopublications"][0]["provenance"].pop("quote", None)
d["nanopublications"][0]["provenance"].pop("location", None)
json.dump(d, open("/tmp/neg/nanopubs.json", "w"), ensure_ascii=False, indent=2)
PY

python3 $SKILL_DIR/scripts/validate_nanopubs.py \
  --nanopubs /tmp/neg/nanopubs.json --text outputs/demo/paper.txt \
  --outdir /tmp/neg --paper outputs/demo/paper.json --case-id neg-missing-provenance
```

实际观测：该条 `status=fail`，errors 含 `missing_provenance_field`、`four_elements_missing`
（assertion/provenance 元素），`validation.json.summary.failed=1`；其余 22 条仍 pass/warn。

```bash
python3 $SKILL_DIR/scripts/selfcheck.py --result /tmp/neg/result.json --expect-fail   # 期望 0
python3 $SKILL_DIR/scripts/selfcheck.py --result /tmp/neg/result.json                # 期望 1
```

## 空输入

```bash
mkdir -p /tmp/empty_in
python3 $SKILL_DIR/scripts/run_case.py --input /tmp/empty_in --out /tmp/empty_out --work /tmp/empty_work
# -> {"status": "failed", "reason": "no paper-like material found in input directory"}，exit 0
```

## 不该做的降级

- 不要为凑数把同一句话拆成多条断言，或把标题/作者行当断言。
- 不要把 `has_property` 用在“某研究很重要/很常见”这类评价句上（校验会标 `target_too_broad`）。
- 不要在 `quote` 里改写原文（哪怕只是补全缩写）；校验按逐字比较。
- 不要把 `unmapped` 候选偷偷映射到最接近的谓词。
