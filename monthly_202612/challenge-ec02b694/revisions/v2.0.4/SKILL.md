---
name: bounded-param-optimizer
description: 在设备量程、材料耐温、安全阈值、预算与档期等显式约束下，把有限参数域、候选方案与资源/价格/档期合同转成一份可开机执行的参数方案：给出关键参数的建议值、允许区间、步进、响应指标口径、两阶段搜索与停止判据、成本与时长算式，并逐条回指材料文件与行号。适用于实验参数优化、送审前参数自查、机时与耗材预算受限下的方案取舍。
version: 2.0.4
---

# 实验参数优化建议

## 触发场景

满足任一即触发：

- 用户给出研究目标、设备/材料/预算/档期约束，要求"给一组可执行参数 / 优化实验条件 /
  在预算内做搜索 / 判断某组参数是否可执行"；
- 题面带 `output_contract` 与参数域、候选方案、价格合同；
- 已有候选方案需要按材料写明的可行域逐项裁剪并复算成本。

不触发：只要求写方案综述、文献翻译、统计分析；要求替代安全/伦理审批；
要求编造设备量程、供应商报价、货期或"已验证"的响应数值。

## 输入

| 输入 | 是否必需 | 说明 |
|---|---|---|
| `case.json` | 必需 | `case_id`、`output_contract`、`materials`、任务要求 |
| `task.md` | 可选 | 题面原文，用于确认响应口径与预算 |
| 参数域文件 | 必需 | `.csv/.md/.txt/.json/.yaml`：参数名、上下限、步进、单位 |
| 候选方案文件 | 可选 | "方案 A/B/C、Plan 1/2/3、variant/version"块，含各版取值 |
| 价格/档期合同 | 必需（算成本时） | 单价、机时/时长、预算、可预约时段；币种与计价单位 |

支持 txt/md/csv/tsv/json/yaml/docx/xlsx/pdf（PDF 需 `pdftotext` 或 `pypdf`）。**先打开真实文件**：
量程、步进、单价、档期都以文件为准。

缺字段时的行为：缺 `case.json` → `status=blocked`、`summary="case.json 缺失或不可读"`；
材料目录只有 `case.json`/`task.md` → `blocked`、`summary="材料目录为空或不可读"`；
材料缺参数域 → `blocked`，暂停推荐和排程；
单价/时长缺失 → `cost_model` 对应项留 `null`，保留公式，不填假定价格；
单位不一致 → 不做隐式换算，标 `uncertainty` 并要求统一单位后重跑。

## 输出

| 产物 | 是否必需 | 字段 | 生成条件 |
|---|---|---|---|
| `result.json` | 必需 | `case_id`、`status`、`recommendation`、`parameter_plan`、`feasible_domain`、`response_metrics`、`search_plan`、`cost_model`、`validation`、`evidence_map`、`risks`、`exceptions`、`confirmations`、`uncertainty`、`limits`、`changes` | 任何运行路径都写 |
| `parameter_plan.csv` | 必需 | 参数/建议值/最小/最大/步进/单位/原请求值/是否在域内/理由/证据定位 | 优化脚本产出 draft 后 |
| `optimization_report.md` | 必需 | 结论、参数表、可行域来源、搜索策略、成本算式、校验、风险与限制 | 同上 |
| `work/evidence.json` / `corpus.txt` | 可选 | 材料索引（相对路径）与正文拼接 | `kernel index` 后 |
| `work/contract.json` / `draft.json` | 可选 | 契约归一化与优化草稿 | init / param_opt 后 |

"哪个字段给谁看"：`result.json` 给评测方；`parameter_plan.csv` 给开机的人逐行照做；
`optimization_report.md` 给评审看"为什么是这个值、成本怎么算的"；`evidence_map` 给抽查出处。

## 一条命令

```bash
python3 scripts/run_case.py --case /input/case.json --materials /input \
    --work /app/work --out /app/output
```

自动完成：契约归一化 → 材料索引 → 可行域抽取 → 候选方案核算 → 越界修正与推荐 →
成本/时长复算 → `result.json` + `parameter_plan.csv` + `optimization_report.md`。
最后一步 `kernel.check` 打印 `PASS` 表示契约字段与两个工件齐备。

## 失败态

`status` 取 `ok` / `partial` / `blocked`。

| 情形 | status | 必须写明 |
|-|-|-|
| 缺 `case.json` | `blocked` | `summary="case.json 缺失或不可读"`，`parameter_plan=[]` |
| 材料目录为空或不可读 | `blocked` | `summary="材料目录为空或不可读"`，`limits` 写原因 |
| 缺参数域 | `blocked` | 同时说明限制和缺失信息，暂停推荐与排程 |
| 无可行解（边界互斥） | `blocked` | 列出冲突参数对与来源，建议放宽/换设备，不输出越界值 |
| 单价/时长缺失 | `partial` | `cost_model` 对应项 `null`，保留公式 |
| 单次成本超预算 | `blocked` + 暂停排程 | 校验给"单次成本是否在预算内"结论，并在 `risks` 写明 |

拒绝证据是 `result.json` 的 `status`/`summary`/`limits`/`validation`（入口按约定恒退出 0）。
15 个拒绝码与每条 detail 必须包含的内容见 `references/blocked-reasons.md`。

## 能力边界

- 参数名依赖中英文术语与"名称+数值"模式匹配；未收录的专有代号可能漏检，需人工复核。
- 响应不做数值预测：材料未给响应模型/历史数据时，只给搜索与测量方案，不给"预期提升"数字。
- 单位不同一律不换算；互斥关系只识别材料显式写出的"不可同时/互斥"。
- 不判断科学假设是否成立，也不替代安全、伦理、设备主管部门的审批签字。
- 成本只按"次数 × 单价 + 时长 × 机时费"复算；阶梯价、押金、税费不推算。
- 不把"材料没写"当成"没有"：缺失项进 `uncertainty`/`confirmations`，不填假定值。
- 不提交预制答案；建议值必须由本次读取的可行域与候选方案推导。

## 判定规则

- **可行域**：`a–b 单位`、`≤/不超过/上限`、`≥/不少于/下限`、`步进/step`；同名参数取最严边界。
- **候选方案**：识别"方案 A/B/C、Plan 1/2/3、variant/version"块，抽取 `参数: 值 单位`。
- **资源合同**：单价、机时/时长、预算、可预约时段；否定词（缺货/停机/已满…）进入冲突项。
- **核算**：逐参数与边界比较；越界给出裁剪后的建议值并保留原请求值；
  成本 = 次数 × 单价（+ 时长 × 机时费），公式写进 `cost_model.arithmetic`。
- **推荐**：优先沿用可行候选方案中成本最低者；全部越界时按可行域中点/边界生成起始点并标注。
- `validation.checks` 复算：参数是否在域内、成本/时长是否可复算、候选方案覆盖数、
  每条建议是否带来源定位、单次成本是否在预算内。

## 文件说明

- `scripts/run_case.py`：一键四步（init → index → param_opt → emit/check）。
- `scripts/kernel.py`：契约别名归一、材料索引（相对路径）、emit 与 check。
- `scripts/param_opt.py`：可行域抽取、候选方案核算、越界裁剪、成本复算与校验。
- `scripts/pack.py`：打包 + sha256 + 资源上限核对。
- `references/param-rules.md`：参数域写法、否定词表与成本口径。
- `references/output-contract.md`：字段定义与 10 条未确认项。
- `references/blocked-reasons.md`：15 个拒绝码与 detail 要求。
- `references/example.md`：示意输入/输出（合成示例，非正式案例答案）。

## 自检

```bash
python3 examples/selftest.py     # 1 正例 + 2 负例，打印「N 项断言，M 项失败」
python3 eval/metrics.py          # 按 eval/rubric.json 独立复算 15 项，全过退出 0
python3 scripts/pack.py          # 打包 + sha256 + 文件数/单文件/总量核对
```

`selftest.py` 在 `examples/_out/` 下现场生成**合成**参数域（温度 20–60、转速 2000–10000）、
三版候选（A 越界，B 不符合步进，C 可用）与价格说明（120 元/次、1.5 h、200 元/小时、预算 3000），
真实跑一键入口并断言推荐 C、参数全部在域内、可行域逐项回指行号、
单次成本 420 元可复算；两个负例分别是缺 `case.json` 与材料目录为空。
`templates/checklist.json` 是 14 项交付前清单，未勾选项不得写成"已完成"。

## 本地候选版的复测范围

同名参数按上下限及各自的步进起点求交集。优先比较参数完整、单位相合且每个值均可取的方案。无匹配方案时只给对齐网格的探索起点。约束无交集、步进非正或单次成本超预算时，清空推荐并暂停排程。对照、重复与重试须计入总次数上限。参数表附原文件行号。

运行 python3 examples/boundary_test.py 可复测 18 个合成输入。旧自测的两个备选温度 45 ℃ 和 55 ℃ 都不符合步进，新自测保留 45 ℃ 作反例，将另一个改为可用的 54 ℃，并要求明确选中 C。只处理明确写出的常见参数域与线性单次报价。复杂计费、组合约束与实际预约仍需人工核对。

GITHUB_URL.txt 标明本版本对应的源码路径。


## v2.0.3 复核说明

时长统一换算到小时，万元折算到元，保留原报价行。混合计费基准需要复核。优化前核对指标与方向，区分 purity 与 impurity；遇到否定指令、相反方向和多个目标，不自动选优。复杂约束与其他币种不自动折算。


## v2.0.4 单位与交付核对

建议先查参数表中的 evidence（边界来源）和 assignment_evidence（候选赋值来源）。同名文件保留材料目录下的相对路径。仅由范围推导的起点没有候选赋值来源。报告中同时列出单次费用和全程费用上限。

对表格和常见文本中的单位逐字核对，区分 M 与 mM、mg 与 mg/mL。微符号与摄氏度的常见等价写法可归一，其他倍率不做换算。范围、步进和单位列冲突时暂停排程。候选与范围单位不一致时剔除该候选。未标单位的数值仍沿用参数域单位，需人工确认。复杂组合单位、非标准表头与多行合并单元格请先人工整理。运行 `python3 examples/unit_trace_test.py` 可复测合成案例。
