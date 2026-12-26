# Worklog

## Round 4 — 补验证层与契约入口（v2.0.0）

目标：不动 `kernel.py` / `evidence_rank.py` / `quote_check.py` / `report_audit.py`，
把"每条结论都能落到证据、每个缺口都能落到检索记录"变成可机检。

### 改了什么

1. `SKILL.md`：版本统一 2.0.0；补「触发场景 / 输入 / 输出 / 一条命令 / 失败态 / 能力边界 / 自检」七段。
2. 新增 `examples/selftest.py`：合成一对冲突证据 + 一个未覆盖子问题，真实驱动八步；
   2 个负例（无 `case.json`、冲突段缺反证）。
3. 新增 `eval/metrics.py` + `eval/rubric.json`：13 项独立复算。
4. 新增 `references/blocked-reasons.md`：16 个码，其中 13 个对应脚本真实错误原文。
5. 新增 `templates/checklist.json`、`scripts/pack.py`、`README.md`、`WORKLOG.md`。
6. `references/output-contract.md`：补「产物清单」与「以下字段未经官方样例确认」两节。

### 为什么

- 本包最容易失分的不是"写不出综述"，而是"写出无法回查的综述"。所以正例把
  `quote_check`、`report_audit --strict`、`kernel.py verify` 三道门都设成硬断言。
- 正例里刻意保留一个未覆盖子问题（Q2）：验证"检索零命中 → 写进研究空白段"这条链路真的通。

### 实测结果

- `python3 examples/selftest.py` → 20 项断言，0 失败（审计 8/8 段、awk errors=0、check=PASS）。
- `python3 eval/metrics.py` → 13/13 通过。
- 负例 N1：无 `case.json` → `contract.json:{status:blocked, missing:"case.json not found"}`，退出 1。
- 负例 N2：冲突段删掉反证 → `refuting evidence E02 missing from conflict/counter section` + `conflict subquestion Q1 has no evidence`，退出 1。

### 未解决

见 README「未验证」八条；核心是缺真实论文语料与官方 `result.json` 样例。

## Round 3 — v1.2.0（既有）

`quote_check` 按文件分块核对来源（新增 `wrong_source`）；`kernel.py check` 升级为全量门禁
（契约字段非空、evidence 定位齐全、`status=ok` 不得缺 quote、`partial/blocked` 必写 `limits`）。

## Round 2 / Round 1（既有）

子问题拆解与检索计划、证据分级 A–X/D、冲突与反证、检索缺口与待验证清单、八段式报告。
