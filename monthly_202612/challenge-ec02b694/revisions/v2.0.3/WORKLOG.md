# WORKLOG — v2.0.0（2026-12-04）

本轮目标：把"有限参数域下的可执行参数建议"补成可独立复算的交付——七段契约入口、
可枚举的失败态、不复用被测脚本的验收。全部验证在 `examples/_out/` 的**合成**夹具上完成
（参数域 温度 20–60 / 转速 2000–10000、三版候选其中 A 越界、价格 120 元/次、1.5 h、
200 元/小时、预算 3000；2 个负例），不是官方样例。

## 改了什么

1. `SKILL.md` 从 v1.0.0 升到 v2.0.0：正文重排为
   触发场景 / 输入 / 输出 / 一条命令 / 失败态 / 能力边界 / 自检七段；
   保留「判定规则」与「文件说明」作为附录；把原"限制"与"异常处理"并进能力边界与失败态。
2. **修真实缺陷（绝对路径泄漏）**：`kernel.py:cmd_index` 把材料绝对路径写进 `evidence.json`，
   再进入 `result.json:sources`。改为记录相对材料根目录的路径；`case_path`/`draft` 改用
   `_display_path`，运行产物里不再出现本机绝对路径（复跑后绝对路径计数为 0）。
3. 新增 `examples/selftest.py`：正例真实跑 `run_case.py`（内部四步），29 项断言，
   其中关键断言包括"推荐不是越界的方案 A""参数表两条且全部在域内""可行域逐项回指文件与行号"
   "单次成本 120 + 1.5×200 = 420"；负例 1 缺 `case.json`（`blocked` 且不给候选推荐），
   负例 2 材料目录为空（`blocked`）。
4. 新增 `eval/rubric.json`（15 条）与 `eval/metrics.py`：独立复算成本算式、校验结论一致性、
   参数是否在域内、证据是否带行号、`sources` 是否相对路径；15/15 通过。
5. 新增 `references/blocked-reasons.md`（15 个拒绝码）、`templates/checklist.json`（14 项）、
   `scripts/pack.py`、`GITHUB_URL.txt`、本 README、本文件。
6. `references/output-contract.md` 末尾补 10 条「未经官方样例确认」。

## 为什么改

- 旧包把材料绝对路径写进 `sources`，既违反"不写本机绝对路径"的红线，也让交付换机后无法复核。
- 旧包没有自测与负例，`validation.checks` 的 PASS/FAIL 由被测脚本自己给出，无法自证；
  `eval/metrics.py` 独立复算成本算式与"参数是否在域内"，才算第二双眼睛。
- 旧包对 `blocked` 时的行为没有明确约束（是否允许给参数建议）；本次在 SKILL 与 selftest 里
  同时固定为"blocked 时 `parameter_plan=[]`，`recommendation.choice` 不得是 `candidate_plan`"。

## 实测记录（合成夹具）

- 正例：`status=ok`、`recommendation.plan_id=B`（A 因 80 ℃/12000 rpm 越界被排除）、
  `parameter_plan=2`（温度 45、转速 6000，全部 `in_domain=true`）、
  `feasible_domain=2`（来源 `domains.csv` 行号）、`cost_model.estimated_cost_per_run=420.0`、
  `estimated_total_hours=1.5`、`budget=3000.0`、`validation.checks` 五项全 PASS、
  `arithmetic_recomputed=true`、`search_plan.method` 为两阶段、`evidence_map=7`（全部带行号）、
  `sources=['case.json','domains.csv','plans.md','price.md']`、
  `parameter_plan.csv` 与 `optimization_report.md` 存在、末步打印 `PASS`。
- 负例 1（缺 `case.json`）：`status=blocked`、`summary` 含 `case.json`、`parameter_plan=[]`。
- 负例 2（材料目录为空）：`status=blocked`、`summary="材料目录为空或不可读"`。
- `eval/metrics.py`：15/15。`scripts/pack.py`：见 `dist/*.manifest.json`。

## 没做的事

- 没有提交、没有打分，不声称任何官方评测结论。
- 没有用真实参数域/价格合同/候选方案文档跑过；这些列在 README 的「未验证」里。
- 没有实现"材料给了响应模型 → 预测最优值"的路径（本轮只给搜索与测量方案），如实写在能力边界。

## 本轮可复核迭代（2.0.2）

优化目标、预算与可行计划选择之间缺少确定性一致性检查。

已新增 1 个确定性探针，并保留原始回归。`docset_review_test.py` 为 candidate-only；其余测试通过 `--skill-dir` 对同一输入运行 baseline 与候选。测试均为本地合成输入对照，不是官方评分或名次预测。

复现命令：

```bash
python3 examples/budget_objective_test.py --skill-dir ../../baselines/challenge-ec02b694 --label baseline --artifacts ../../bohrium/probe_artifacts/challenge-ec02b694/budget_objective_test/baseline
python3 examples/budget_objective_test.py
python3 examples/selftest.py
```

