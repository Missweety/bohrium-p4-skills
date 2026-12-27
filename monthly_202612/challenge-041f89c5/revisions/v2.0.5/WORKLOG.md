# Worklog

## Round 3 — 补验证层与契约入口（v2.0.0）

目标：不动 `core.py` / `run_case.py`，把"每个决定有理由码、每行矩阵有定位、创新判定不越界"变成可机检。

### 改了什么

1. `SKILL.md`：补 frontmatter `version: 2.0.0`；补「触发场景 / 输入 / 输出 / 一条命令 / 失败态 / 能力边界 / 自检」七段。
2. 新增 `examples/selftest.py`：合成三篇材料（2 命中 + 1 转人工确认），真实跑 `run_case.py`；
   2 个负例（`--materials` 指向单个文件、`case.json` 是 JSON 数组）。
3. 新增 `eval/metrics.py` + `eval/rubric.json`：20 项独立复算。
4. 新增 `references/blocked-reasons.md`：15 个码，其中 11 个是脚本真实输出（`reason_codes` 字典 + `limits` 原文）。
5. 新增 `templates/checklist.json`、`scripts/pack.py`、`README.md`、`WORKLOG.md`。
6. `references/output-contract.md`：补「产物清单」与「以下字段未经官方样例确认」两节。

### 为什么

- 本包最容易失分的是"编造"：编造缺失字段、编造全局首创、编造可行性前提。
  因此自测把 `not_reported` 标记、`novelty.scope`、`feasibility=unknown` 都设成硬断言。
- 入口退出码恒为 0（设计如此），所以负例只能断言 `status=blocked` 与 `limits` 原文，
  这一点已在 `references/blocked-reasons.md` 与 README 里写明。

### 实测结果

- `python3 examples/selftest.py` → 24 项断言，0 失败（2 include + 1 maybe，九项机检全 pass）。
- `python3 eval/metrics.py` → 20/20 通过。
- 负例 N1：`--materials` 指向 `case.json` 文件 → `status=blocked`，`limits[0]="没有可读来源，无法产出评估结论。"`，矩阵 0 行。
- 负例 N2：`case.json` 为 `[1,2,3]` → `status=blocked`，`summary="运行异常，未产出评估结论"`，`feasibility=unknown`。

### 未解决

见 README「未验证」八条；核心是缺真实题录材料与官方 `result.json` 样例。

## Round 2 — v1.1.0（既有）

筛选理由码字典化；`not_reported` 标记；创新判定加 `scope`；可行性改为前提驱动（缺前提一律 `unknown`）；
新增九项机检与 csv 出件。

## Round 1 — v1.0.0（既有）

问题要素抽取、筛选、证据矩阵、冲突登记、创新与可行性评估。

## 本轮可复核迭代（2.0.2）

否定短语中的 improve/effective 被重复计为正向线索，两个否定结论可能被伪报为冲突。

已新增 1 个确定性探针，并保留原始回归。测试均为本地合成输入对照，不是官方评分或名次预测。

复现命令：

```bash
SKILL_ROOT=../../baselines/challenge-041f89c5 python3 examples/negative_polarity_test.py
python3 examples/negative_polarity_test.py
python3 examples/selftest.py
```

