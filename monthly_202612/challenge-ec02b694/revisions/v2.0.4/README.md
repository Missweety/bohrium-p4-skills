# README

实验参数优化建议 skill 的交付包。一条命令 `scripts/run_case.py` 完成
契约归一化 → 材料索引 → 可行域抽取 → 候选核算与裁剪 → 成本复算 → `result.json` + 两个工件。

## 复用

- 契约归一化与落盘：`scripts/kernel.py` 的 init / index / emit / check（含契约字段与工件核对）。
- 参数域与候选核算：`scripts/param_opt.py` 的 `a–b 单位`、`≤/上限`、`≥/下限`、`步进` 解析，
  "方案 A/B/C、Plan 1/2/3"块识别，越界裁剪与推荐，成本/时长复算与五项校验。
- 规则文档：`references/param-rules.md`（参数域写法、否定词表、成本口径）。
- 示例接口：`references/example.md`（合成示例，非正式答案）。

## 新写

- `scripts/kernel.py` 的 `cmd_index` 改为记录**相对材料根目录**的路径：`evidence.json` 的 `path`
  与 `result.json` 的 `sources` 不再是本机绝对路径（合成夹具实测：修复前 `sources` 有 4 条
  本机绝对路径，修复后为 `['case.json','domains.csv','plans.md','price.md']`）。
- `scripts/kernel.py` 的 `case_path` / `draft` 不再写 `abspath`，新增 `_display_path`：
  不在当前目录下时退化为文件名。
- `examples/selftest.py`：1 正例（合成参数域 + 三版候选，A 越界 + 价格说明）+ 2 负例
  （缺 `case.json`、材料目录为空），29 项断言。
- `eval/rubric.json`（15 条）与 `eval/metrics.py`（只读 result.json 与交付目录，不 import 被测脚本）。
- `references/blocked-reasons.md`（15 个拒绝码）、`templates/checklist.json`（14 项）、
  `scripts/pack.py`、`GITHUB_URL.txt`、本 README、`WORKLOG.md`。
- `references/output-contract.md` 末尾补 10 条「未经官方样例确认」。

## 未验证

以下事项**没有**在真实平台/官方样例上验证，只在包内合成夹具上跑过：

1. 平台真实 `case.json` 的 `output_contract` 形态（只实测字段名数组）。
2. 真实参数域文件的写法（`20–60 ℃`、`2000-10000 rpm`、`step 500`）与步进解析命中率。
3. 真实候选方案文本的块识别（中文"方案"、英文 `Plan`、`variant`），未在真实文档上评估。
4. 价格合同的计价方式：阶梯价、押金、税费、按批次计价均未覆盖（本包只做"次数×单价 + 时长×机时费"）。
5. `.xlsx` / `.pdf` / `.yaml` 材料路径（依赖 `openpyxl` / `pdftotext` / `pyyaml`），本轮自测只用 csv/md。
6. 响应指标口径：材料给响应模型或历史数据时的预测路径未实现（本包只给搜索与测量方案）。
7. `recommendation.plan_id` 在平台侧是否接受 `start_point`（无候选时）。
8. 大材料（>50 文件）下的抽取与成本复算耗时。

未运行过的检查一律不写"已验证"；未在官方评测中提交过，也不声称任何评测结论。

## 本地候选版的复测范围

同名参数按上下限及各自的步进起点求交集。优先比较参数完整、单位相合且每个值均可取的方案。无匹配方案时只给对齐网格的探索起点。约束无交集、步进非正或单次成本超预算时，清空推荐并暂停排程。对照、重复与重试须计入总次数上限。参数表附原文件行号。

运行 python3 examples/boundary_test.py 可复测 18 个合成输入。旧自测的两个备选温度 45 ℃ 和 55 ℃ 都不符合步进，新自测保留 45 ℃ 作反例，将另一个改为可用的 54 ℃，并要求明确选中 C。只处理明确写出的常见参数域与线性单次报价。复杂计费、组合约束与实际预约仍需人工核对。

GITHUB_URL.txt 标明本版本对应的源码路径。

## 本轮可复核迭代（2.0.2）

优化目标、预算与可行计划选择之间缺少确定性一致性检查。

预算与目标测试支持通过 `--skill-dir` 指定待测版本，保留原始回归。测试均为本地合成输入对照，不是官方评分或名次预测。

复现命令：

```bash
python3 examples/budget_objective_test.py --skill-dir ../../baselines/challenge-ec02b694 --label baseline --artifacts ../../bohrium/probe_artifacts/challenge-ec02b694/budget_objective_test/baseline
python3 examples/budget_objective_test.py
python3 examples/selftest.py
```



## v2.0.3 复核说明

时长统一换算到小时，万元折算到元，保留原报价行。混合计费基准需要复核。优化前核对指标与方向，区分 purity 与 impurity；遇到否定指令、相反方向和多个目标，不自动选优。复杂约束与其他币种不自动折算。

旧版边界用例将单次成本恰好等于总预算误判为可排一轮。单次 420 元，预算 420 元时保留参数建议、暂停排程并返回 partial。预算 1680 元才可安排最小一轮（含对照和两次重复），对应 4 次运行。


## v2.0.4 单位与交付核对

建议先查参数表中的 evidence（边界来源）和 assignment_evidence（候选赋值来源）。同名文件保留材料目录下的相对路径。仅由范围推导的起点没有候选赋值来源。报告中同时列出单次费用和全程费用上限。

对表格和常见文本中的单位逐字核对，区分 M 与 mM、mg 与 mg/mL。微符号与摄氏度的常见等价写法可归一，其他倍率不做换算。范围、步进和单位列冲突时暂停排程。候选与范围单位不一致时剔除该候选。未标单位的数值仍沿用参数域单位，需人工确认。复杂组合单位、非标准表头与多行合并单元格请先人工整理。运行 `python3 examples/unit_trace_test.py` 可复测合成案例。
