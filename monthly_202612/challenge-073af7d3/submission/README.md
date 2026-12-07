# README

题目：研究前沿与趋势分析（`challenge-073af7d3`）。
包内不含预制结论：`records.json`、`screening.json`、`matrix.csv`、`report.md`、`result.json`
都在运行时对真实材料生成。

## 怎么跑

```bash
python3 scripts/run_case.py --case <case.json> --work <work> --out <out> --mode review
python3 scripts/run_case.py --case <case.json> --work <work> --out <out> --mode trends

python3 examples/selftest.py   # 1 正例 + 2 负例
python3 eval/metrics.py        # 独立复算
python3 scripts/pack.py        # zip + sha256 + 上限核对
```

`--case` 必须是绝对路径或从 `--work` 可达的路径（管线各步 cwd 为 `--work`）。
依赖：Python 3 标准库；不联网。

## 复用

沿用本包既有实现，逻辑未改写：

| 脚本 | 作用 |
|---|---|
| `scripts/kernel.py` | `init`（契约别名容错）/ `check`（契约字段、矩阵非空、`checks.metrics`、出件存在） |
| `scripts/engine.py` | `index`（抽取题录/年份/DOI/期刊/摘要、文件哈希）/ `screen`（条件记录、去重、排除理由）/ `matrix`（逐篇证据强度与标记）/ `themes`（共词连通分量）/ `trends`（年度与阶段）/ `synthesize`（出件）/ `verify`（引文与计数核对）/ `emit`（契约回填） |
| `scripts/run_case.py` | 一条命令串起全链；失败时写"部分结果"（只写运行状态，不给趋势结论） |

## 新写

本轮只补验证层：

- `examples/selftest.py`：合成两篇带年份/DOI/期刊的材料，真实跑 `run_case.py --mode review`；
  正例 21 项断言 + 2 负例（缺 `case.json`、空材料目录）；正例目录另写
  `run.log` / `journal.jsonl` / `result_snapshot.sha`。
- `eval/metrics.py`：17 项独立复算（计数闭合、矩阵可定位、引文逐字、review 模式不得有趋势）。
- `eval/rubric.json`、`references/blocked-reasons.md`、`templates/checklist.json`、
  `scripts/pack.py`、`README.md`、`WORKLOG.md`。

## 未验证

1. **真实 `case.json` 与 `output_contract` 未见过**：`evidence` 字段实测无法从结果映射，会被置 `null` 并写进 `limits`。
2. **只在两篇 Markdown 材料上跑过**：PDF/DOCX/BIB/RIS、表格与大体量语料未验证。
3. **`--mode trends` 的年度与阶段分析未在正例中运行**：自测只覆盖 `review`（`trends` 依赖年份密度，样本 2 篇不足）。
4. **`counts.years` 实测为 0**（材料有年份但年度统计未计入）：与 `report.md` 年度表的口径是否一致未核对。
5. **引文抽取在合成材料上为空**（`quotes=[]`，抽取式）：`quotes_verbatim` 与 `citations_resolve` 未在有引文的结果上验证。
6. **共词主题（`themes`）只在 2 篇材料上跑过**：连通分量与主题命名在真实语料上的质量未评估。
7. **`run_case.py` 各步骤 cwd 为 `--work`**：`--case` 传相对路径会失败（自测用绝对路径规避），文档已注明但未改脚本。
8. **`status=partial` 的触发组合**（缺摘要 + 纳入过少 + 契约未映射）未单独拆分验证。
