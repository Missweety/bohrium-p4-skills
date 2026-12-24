---
name: experiment-feasibility-auditor
description: 依据实验方案与设备/材料/排期/样本/伦理/安全/预算/人员清单，逐条对表给出可行性结论：可行/有条件可行/不可行/证据不足，列出阻塞项、放行条件、风险与异常处置、复核步骤，并把每条结论回指到方案行号与资源清单行号。适用于送审前自查、方案评审与资源可行性检查；不替代伦理/安全审查签字，不伪造设备规格、货期或预实验结论。
version: 2.0.4
---

# 实验方案可行性评估

## 触发场景

满足任一即触发：

- 用户给出实验方案/计划，以及设备、材料、排期、样本、预算、伦理或安全清单，
  要求"评估可行性 / 送审前自查 / 看能不能按期开工 / 找出缺什么 / 给放行条件"；
- 题面带 `output_contract` 与资源类材料，要求机器可读的逐条核查结果；
- 已有一版结论，需要按"方案要求 × 资源证据"重新对表并复核。

不触发：要求代写方案正文、做统计分析、写文献综述；要求替代伦理/安全审批签字；
要求编造设备型号、货期、报价或"已验证可行"的结论。

## 输入

| 输入 | 是否必需 | 说明 |
|---|---|---|
| `case.json` | 必需 | `case_id`、`output_contract`、`materials`、任务要求 |
| `task.md` | 可选 | 题面原文，用于确认判定口径 |
| 方案文件 | 必需 | `.md/.txt/.docx/.pdf`，章节与行号需可回指 |
| 资源清单 | 必需 | `.csv/.tsv/.xlsx/.json`：设备型号与量程、耗材规格与库存、排期、样本、伦理/安全批件 |
| 材料目录 | 必需 | `--materials` 指定的目录，内部文件按扩展名与文件名分流 |

支持 txt/md/csv/tsv/json/docx/xlsx/pdf（PDF 需 `pdftotext` 或 `pypdf`）。**先打开真实文件**：
型号、量程、单价、货期、批件编号都以文件为准。

缺字段时的行为：缺 `case.json` → `status=blocked`、`summary="case.json 缺失或不可读"`；
材料目录只有 `case.json`/`task.md` → `status=blocked`、`summary="材料目录为空或不可读"`；
文件不可读 → 记入 `limits`，相关条目按 `missing` 处理，不得当作满足；
单位不一致 → 不做隐式换算，标 `uncertainty` 并要求人工统一单位后复跑。

## 输出

| 产物 | 是否必需 | 字段 | 生成条件 |
|---|---|---|---|
| `result.json` | 必需 | `case_id`、`status`、`verdict`、`summary`、`findings`、`conditions`、`blockers`、`risks`、`confirmations`、`evidence_map`、`uncertainty`、`limits`、`changes` | 任何运行路径都写 |
| `findings.csv` | 必需 | 类目/要求/状态/严重度/方案文件/方案行/资源证据/动作 | 审查脚本产出 draft 后 |
| `feasibility_report.md` | 必需 | 结论、阻塞项、放行条件、逐条核查表、风险、复核步骤、限制 | 同上 |
| `work/evidence.json` / `corpus.txt` | 可选 | 材料索引（相对路径 + 行数）与正文拼接 | `kernel index` 后 |
| `work/contract.json` / `draft.json` | 可选 | 契约归一化结果与审查草稿 | init / audit 后 |
| `work/run_log.txt` | 可选 | 四步子进程输出，供复核 | 每次一键运行 |

"哪个字段给谁看"：`result.json` 给评测方；`findings.csv` 进评审表；`feasibility_report.md`
给评审人读结论与放行条件；`evidence_map` 给抽查"这句话出自方案第几行"。

## 一条命令

```bash
python3 scripts/run_case.py --case /input/case.json --materials /input \
    --work /app/work --out /app/output
```

自动完成：契约归一化 → 材料索引（带文件/行号定位）→ 方案与资源分流 → 类目逐条对表 →
量值越界检查 → 结论与放行条件 → `result.json` + `findings.csv` + `feasibility_report.md`。
最后一步 `kernel.check` 打印 `PASS` 表示契约字段与两个工件齐备。

## 失败态

`status` 取 `ok` / `partial` / `blocked`；`verdict` 取 `feasible` / `conditionally_feasible` /
`not_feasible` / `insufficient_evidence`。

| 情形 | status / verdict | 必须写明 |
|-|-|-|
| 缺 `case.json` | `blocked` / `insufficient_evidence` | `summary="case.json 缺失或不可读"`，`findings=[]` |
| 材料目录为空或不可读 | `blocked` / `insufficient_evidence` | `summary="材料目录为空或不可读"`，`limits` 写原因 |
| 有阻塞项（缺件/越界/批件未到） | `ok` / `not_feasible` | 每条 blocker 要有类目、方案行号、资源证据、下一步动作 |
| 只有待补项（major） | `ok` / `conditionally_feasible` | 逐条写进 `conditions`，不得写成已落实 |
| 材料不可读导致部分条目未知 | `partial` / `insufficient_evidence` | `limits` 写哪份文件不可读，对应条目按 `missing` |

拒绝证据是 `result.json` 的 `status`/`verdict`/`summary`/`limits`（入口按约定恒退出 0，
否则 Harness 会因脚本崩溃而拿不到结果）。15 个拒绝码与每条 detail 必须包含的内容见
`references/blocked-reasons.md`。

## 能力边界

- 不判断科学假设是否成立，只判断"方案要求是否有资源与授权支撑"。
- 不替代伦理/安全委员会审查；批件有效性以人工核验为准，脚本只标"缺失/未见"。
- 量值冲突只比较同单位、且资源行含"上限/量程/不超过/最高"的情形，不做跨单位换算。
- 术语表覆盖常见设备/材料；未收录的专有型号依赖拉丁词与数字模式匹配，可能漏检，需复核。
- 一个资源命中 4 条即停止会漏判，因此实现先扫描全部行、否定证据优先再截断；但**多源冲突**
  仍可能只保留最严的一条，需人工确认。
- 不把"方案没写"当成"已经具备"，也不把"资源没写"当成"没有"——两者分别进 `missing`
  与 `confirmations`。
- 不提交预制答案；结论必须由本次读取的方案与资源清单推导。

## 判定规则

- 每条"方案要求"取包含类目词且带要求语气/量值的行；
- 在非方案文件中找同一术语的证据行；命中否定词（缺货/停机/未到/过期/未批…）→ `conflict`；
- 找不到 → `missing`；找到但无数量/时段/有效期 → `found` 并在复核步骤中要求核对；
- 方案量值与资源"上限/量程/不超过"比较，越界 → `conflict/blocker`；
- `blockers` 非空 → `not_feasible`；仅有 `major` → `conditionally_feasible` 且逐条写 `conditions`；
  无阻塞且无待补 → `feasible`；材料不可读/无方案 → `insufficient_evidence`。
- 类目：设备、材料、样本、伦理、安全、时间、预算、参数、人员（规则见 `references/feasibility-rules.md`）。

## 文件说明

- `scripts/run_case.py`：一键四步（init → index → audit → emit/check）。
- `scripts/kernel.py`：契约归一化、材料索引（相对路径）、emit 与 check。
- `scripts/feasibility_audit.py`：逐条对表、量值越界、结论汇总，产出 draft 与 findings.csv。
- `scripts/pack.py`：打包 + sha256 + 资源上限核对。
- `references/feasibility-rules.md`：类目词表、否定词表与判定口径。
- `references/output-contract.md`：字段定义与 10 条未确认项。
- `references/blocked-reasons.md`：15 个拒绝码与 detail 要求。
- `references/example.md`：示意输入/输出（合成示例，非正式案例答案）。

## 自检

```bash
python3 examples/selftest.py     # 1 正例 + 2 负例，打印「N 项断言，M 项失败」
python3 eval/metrics.py          # 按 eval/rubric.json 独立复算 15 项，全过退出 0
python3 scripts/pack.py          # 打包 + sha256 + 文件数/单文件/总量核对
```

`selftest.py` 在 `examples/_out/` 下现场生成**合成**方案（含 12000 rpm、患者样本、零库存耗材）
与资源清单（上限 10000 rpm），真实跑一键入口并断言 `verdict=not_feasible`、每条结论回指行号、
阻塞项有动作、`sources` 是相对文件名；两个负例分别是缺 `case.json` 与材料目录为空。
`templates/checklist.json` 是 14 项交付前清单，未勾选项不得写成"已完成"。


## v2.0.4 使用说明

预算与工期先统一到元和秒再比较，保留原始需求、资源行和两侧行号。按单价或速率给出的数值不能直接当作总额。未识别的单位、跨项目共享预算及并行排期须另行核对。
