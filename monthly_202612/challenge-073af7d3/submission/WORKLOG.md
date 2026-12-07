# Worklog

## Round 3 — 补验证层与契约入口（v2.0.0）

目标：不动 `kernel.py` / `engine.py` / `run_case.py`，把"筛选闭合、逐篇可回查、中止不编结论"变成可机检。

### 改了什么

1. `SKILL.md`：版本 1.1.1 → 2.0.0；补「触发场景 / 输入 / 输出 / 一条命令 / 失败态 / 能力边界 / 自检」七段。
2. 新增 `examples/selftest.py`：合成两篇带年份/DOI/期刊的材料，真实跑 `run_case.py --mode review`；
   2 个负例（缺 `case.json`、空材料目录）。
3. 新增 `eval/metrics.py` + `eval/rubric.json`：17 项独立复算。
4. 新增 `references/blocked-reasons.md`：12 个码，标注哪些是脚本原文。
5. 新增 `templates/checklist.json`、`scripts/pack.py`、`README.md`、`WORKLOG.md`。
6. `references/output-contract.md`：补「产物清单」与「以下字段未经官方样例确认」两节。

### 为什么

- 本包的失败模式是"看起来跑完了但矩阵与筛选不闭合"，所以自测把
  `counts.included == screening.included == len(matrix)` 设成硬断言。
- 中止路径最容易编造结论，因此负例断言 `status=blocked`、矩阵为空、`failures[].step` 记录了中止步骤。

### 实测结果

- `python3 examples/selftest.py` → 24 项断言，0 失败（末行 `PASS`，`checks.metrics` 全 true）。
- `python3 eval/metrics.py` → 17/17 通过。
- 负例 N1：`case.json` 缺失 → `work/contract.json:{status:blocked, missing:"case.json not found"}`，退出 1，矩阵 0 行。
- 负例 N2：空材料目录 → `engine.py index exited 2`，`limits` 写明中止步骤，退出 1。

### 未解决

见 README「未验证」八条；`--mode trends` 与真实 PDF 语料尚未跑过。

## Round 2 — v1.1.1（既有）

契约别名容错；`kernel.py check` 增加 `checks.metrics` 与出件存在性；中止时写部分结果而非空文件。

## Round 1 — v1.0.0（既有）

筛选去重、逐篇证据矩阵、共词主题、年度与阶段、代表作选择、两类空白。
