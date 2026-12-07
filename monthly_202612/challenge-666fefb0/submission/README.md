# README

题目：文献与资料自动分类（`challenge-666fefb0`）。
包内不含预制结果：`library/`、`relations.json`、`result.json` 都由脚本在运行时对真实材料生成。

## 怎么跑

```bash
L=submission/scripts/library.py
python3 $L inventory     --source <材料目录> --out <work>/inventory.json
# 读 inventory.json 后写 plan.json（字段见 SKILL.md 第 4 节）
python3 $L validate-plan --source <材料目录> --out <out>/library --plan <work>/plan.json
python3 $L apply         --source <材料目录> --out <out>/library --plan <work>/plan.json
python3 $L dupes         --out <out>/library
python3 $L search        --out <out>/library --queries-file <work>/queries.txt
python3 $L report        --out <out>/library --case <case.json> --result <out>/result.json
python3 $L check         --out <out>/library --case <case.json> --result <out>/result.json --require-relations

python3 examples/selftest.py      # 1 正例 + 2 负例
python3 eval/metrics.py           # 独立复算
python3 scripts/pack.py           # zip + sha256 + 上限核对
```

依赖：Python 3 标准库；`pdftotext`/`pdfinfo` 存在时增强 PDF，缺失不崩。

## 复用

沿用本包既有的单入口多子命令实现，逻辑未改写：

| 子命令 | 作用 |
|---|---|
| `inventory` | 按魔数嗅探类型、sha256、编码探测（UTF-8-SIG→UTF-8→GB18030→Big5→Latin-1）、PDF 状态 |
| `validate-plan` | 落地前校验 `plan.json`，给出 `errors[].code`（`source_missing` 等） |
| `apply` | 排他创建 + 哈希复核复制；严格模式失败即不写；`--allow-partial` 逐项跳过 |
| `dupes` | `byte_identical` / `same_doi_different_content` / 版本关系 / 别名，全部 `auto_delete:false` |
| `search` | 元数据 + 正文短语/词项检索，命中带 `target + locator` |
| `report` | 按 `output_contract` 组装 `result.json`，未映射字段写 `null` + `field_notes` |
| `check` | 契约 ↔ 磁盘一致性门禁 |
| `rollback` | 只删本工具创建且未改动的副本 |

## 新写

本轮新增验证层，不改落库逻辑：

- `examples/selftest.py`：合成 3 文件文献库（含一对字节重复），驱动七个阶段真实执行；
  正例 20 项断言 + 2 负例各 3 项；正例目录另写 `run.log` / `journal.jsonl` / `result_snapshot.sha`。
- `eval/metrics.py`：13 项独立复算（重算哈希、目录集合比对、relations/operations/queries 结构核对）。
- `eval/rubric.json`、`references/blocked-reasons.md`、`templates/checklist.json`、
  `scripts/pack.py`、`README.md`、`WORKLOG.md`。

## 未验证

1. **真实案例的 `output_contract` 未见过**：`report` 支持 7 种契约形态，但只在合成契约上跑过；`coverage` 这类字段实测无法映射（写 `null` 且 `status=partial`）。
2. **只在纯文本材料上跑过**：PDF/DOCX/XLSX、扫描件、加密 PDF 的实际表现未验证（代码有 `pdf_status` 分支但未在真实 PDF 上复核）。
3. **GB18030/Big5 回退解码未实测**：只按代码路径推断，`encoding_fallback` 标记未在真实文件上确认。
4. **版本关系只在"字节相同 + 显式 DOI 文本"上验证过**：preprint/published 判定未在真实论文对上验证。
5. **`result.json` 字段未与官方样例对齐**：字段名与类型由本包自定，平台真实契约未知。
6. **未验证符号链接与权限拒绝**：`source_symlink`/`source_unreadable` 分支只有代码，没有夹具。
7. **检索是词面匹配**：语义改写、同义词覆盖不足，`unanswered` 可能偏多。
