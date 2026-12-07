---
name: experiment-plan-designer
description: 依据给定研究目标、材料与资源/预算/排期约束，生成并优化可执行的实验方案：可检验假设、变量操作定义、对照组合、设备与耗材、参数区间及依据、样本量依据、时间与成本算术、风险判据与备选路径，给出 3 个可比候选方案并推荐，用脚本核对六类要素齐备、参数依据与取值可回溯、预算/工时算术与冲突，输出方案正文、依据表、风险预案与待确认项。适用于有目标与约束的实验规划与方案评审。
version: 2.0.0
---

# 实验方案生成与优化

## 触发场景

满足任一即触发：

- 用户给出研究目标、体系/材料、可用设备与预算排期，要求"设计实验方案 / 优化实验设计 / 比较几套方案"；
- 要求补对照、估算样本量与成本、做风险预案、评审一份实验计划；
- 题面带 `output_contract`、资源清单、价格表、设备排期，或给了多版既有方案要求按真实合同修订。

不触发：要求代写论文、做统计分析建模、写文献综述；要求替代伦理/安全审查或签字；
要求编造设备报价、供应商货期或"已验证可行"的结论；纯试剂采购清单（无研究问题）。

## 输入

| 输入 | 是否必需 | 说明 |
|---|---|---|
| `case.json` | 必需 | `case_id`、`output_contract`、研究目标、预算上限与币种、时间窗、版本数要求 |
| `task.md` | 可选 | 题面原文，用于确认交付格式与判读终点 |
| 材料（`materials`/`files`/`inputs`） | 必需 | 研究背景、设备清单（型号/量程/可用时段）、价格表、排期表、已有数据 |
| 执行契约件（`execution-contract*`、`interface-example*`） | 可选 | 优先级高于 `output_contract`；冲突时以题面/执行契约为准并写进 `changes` |
| 既有方案多版 | 可选 | 必须逐版保留修订轨迹，按实际合同修订，不能凭空重建 |

**先打开真实文件**：设备量程、耗材规格、单价与可用时段都以文件为准。缺字段时的行为：

- 缺 `case.json` → `blocked`，写明尝试过的路径，退 1；
- 缺目标或判读终点 → `blocked`，指出缺哪个可测终点，不硬凑方案；
- 缺设备参数/价格/排期 → 该参数标 `assumed` + 敏感性区间，`uncertainty` 列缺哪份材料，不编型号与报价；
- 两份材料价格冲突 → 两值都保留、标 `conflict`，按较高值做预算并注明。

## 输出

| 产物 | 是否必需 | 字段 | 生成条件 |
|---|---|---|---|
| `result.json` | 必需 | `case_id`、`status`、契约字段、`plan`、`plan_versions`、`recommendation`、`parameter_basis`、`resource_arithmetic`、`risks`、`confirmations`、`self_check`、`uncertainty`、`limits` | 任何运行路径都写 |
| `plan.md` | 必需 | 目标/假设/变量/对照/步骤/参数依据/样本量/资源/三版/风险/待确认 | 成稿时 |
| `plan.json` | 必需 | 机器可读方案（校验脚本的输入） | 成稿时 |
| `checklist.md` + `checklist.json` | 必需 | 要素齐备、依据回溯、算术、版本差异、措辞校验结果 | `design_checklist.py` 运行后 |
| `basis_table.csv` | 必需 | `name,value,unit,range,basis,source,action` | 成稿时 |
| `failure_chain.md` + `.json` | 建议 | 每步失败对后续的阻塞面、信号、判据、止损、备选、P0/P1/P2 | 运行 `failure_chain.py` 后 |
| `work/evidence.json` / `corpus.txt` | 可选 | 材料索引与正文拼接，供取值回溯 | `kernel index` 后 |

"哪个字段给谁看"：`result.json` 给评测方；`plan.md` 给执行的人；`basis_table.csv` 给复核参数出处的人；
`checklist.md` 给评审看哪条不合规；`failure_chain.md` 给执行现场判断"什么时候停"。

## 一条命令

```bash
python3 scripts/kernel.py init --case /input/case.json --out work \
  && python3 scripts/kernel.py index --materials /input --out work \
  && python3 scripts/design_checklist.py --plan work/plan.json --corpus work/corpus.txt \
       --plan-md work/plan.md --out work \
  && python3 scripts/kernel.py emit --draft work/draft.json --contract-dir work --out /app/output \
  && python3 scripts/kernel.py check --out /app/output --contract-dir work
```

`work/plan.json` 与 `work/plan.md` 需先按「执行流程」写出来；`design_checklist.py` 退出码 0
才继续 emit。完整带 failure_chain 与工件复制的流程见「执行流程」第 12–14 步。

## 失败态

`status` 取 `ok` / `partial` / `blocked` / `refused`。

| 情形 | status | 必须写明 |
|-|-|-|
| 缺 `case.json`、目标不可检验 | `blocked` | 缺哪个文件/哪个可测终点；`contract.json` 写 `{"status":"blocked","missing":…}` |
| 参数缺依据只能 `assumed`、缺价格/排期 | `partial` | `limits` 列出哪几个参数是 assumed、缺哪份材料 |
| 算术算不平、对照不足、版本同质 | 不允许交付 | 先改方案，不改数字；`design_checklist.py` 退 1 并逐条给 error |
| 要求编造数据/替代伦理审查 | `refused` | 拒绝的具体对象，不产出该内容 |

26 个拒绝码（`hypothesis_unfalsifiable`、`parameter_value_untraceable`、`arithmetic_mismatch`、
`budget_overrun`、`risks_incomplete`、`versions_insufficient`、`pilot_claim_fabricated` 等）
与每条 detail 必须包含的内容见 `references/blocked-reasons.md`。

## 能力边界

- 不伪造设备型号、量程、供应商报价、货期、排期余量或耗材规格。
- 不声称做过预实验/试跑/已获伦理或安全批准；`basis` 中不得出现预实验。
- 不把 `assumed` 参数写成有依据；算术算不平不交付（先改方案，不改数字）。
- 不删阴性/阳性对照来"省预算"而不说明牺牲了什么。
- 不跳过安全、伦理、设备可用性确认项；涉及人/动物样本必须列伦理确认。
- 不把方案写成步骤目录：每步必须绑定参数、资源与判读。
- `design_checklist.py` 是历史辅助工具，含固定步数/对照数量等规则；与真实执行契约冲突时
  记"不适用"并人工复核，不以脚本 PASS 代替科学评估。`scenario_audit.py` 只校验录入值的
  算术与约束，不核实录入值与来源一致，也无法证明实际可行性。
- 功效计算依赖 statsmodels；缺库时手算或如实标未验证，不套用不满足前提的检验。
- 不提交预制答案；所有数值与建议必须由本次读取的材料与约束推导。

## 六类要素的判定口径

| 要素 | 合格标准 | 反例 |
|-|-|-|
| 假设与变量 | 假设可证伪；变量有操作定义、单位、测量方式 | "考察不同条件的影响"（无条件、无水平） |
| 对照组 | ≥2 类，且每条说明排除哪类混杂 | 只有空白组，无阳性对照 |
| 设备材料 | 型号/量程/规格/数量落到可采购单位；标不可替代项 | "用离心机离心" |
| 时间成本 | 单次时长 × 批次 ≤ 时间窗；小计 = Σ 数量×单价 ≤ 预算 | 只写"约一天"、无币种 |
| 参数范围 | 值 + 单位 + 允许区间 + 越界处置 + 依据来源 | "温度 80 度左右"（无量程依据） |
| 风险与异常 | 失败模式 + 早期指标 + 判据 + 止损 + 备选 | "注意安全，严格操作" |

## 执行流程

1. **契约**：`python3 scripts/kernel.py init --case /input/case.json --out work` → `work/contract.json`。
   先读组织方契约件（`execution-contract*`、`interface-example*`），逐条记录字段名、必交工件、单位与币种。
2. **材料索引**：`python3 scripts/kernel.py index --materials /input --out work` → `evidence.json` + `corpus.txt`；
   设备手册/价格表/排期表是否真读到要如实记录。
3. **目标 → 假设**：写 `work/plan.json` 的 `hypothesis`：`statement`（可检验）、`direction`、
   `falsify_if`（什么结果算否定）、`endpoint`。写不出 `falsify_if` 说明还没想清。
4. **变量操作化**：`variables.independent`（水平、如何设置）、`variables.dependent`（仪器、单位、采样）、
   `variables.confounders`（混杂 + 控制手段）。每个变量给操作定义，不是只给名字。
5. **对照**：按现场任务选择适用对照，每类写 `excludes`（排除哪类混杂）：阴性/空白、阳性、
   载体/溶剂、剂量梯度。对照不足时具体解释哪些混杂无法排除，不把数量当普遍规则。
6. **参数与依据**：`parameters` 逐项写 `name/value/unit/range/basis/source/action`；
   `basis` ∈ `equipment_spec` / `organizer_contract` / `literature_in_material` / `assumed`；
   `assumed` 必须写依据假设 + 敏感性。
7. **可执行步骤**：`steps` 数量依真实任务确定（不少于 5），每步 `{id, action, params[], resources[],
   readout, duration_h}`；每步必须绑定参数名、具体资源与一个判读动作。
8. **样本量与功效**：`sample_size` 给 `n_per_group/groups/basis`；`basis=power` 时必须列
   `alpha/power/effect_size/sd` 与效应量来源，否则降级 `assumed` 并给区间。
9. **资源与算术**：耗材小计 = Σ(数量×单价)，`total ≤ cap`，设备占用 ≤ 窗口，总工时 ≤ 时间窗。
10. **风险与备选**：每条写 `mode → indicator → threshold → stop_loss → fallback`；
    跑 `python scripts/failure_chain.py --plan work/plan.json --out work`，按无备选且阻塞后续标 `P0`、
    有备选标 `P1`、仅影响本步标 `P2`，比对"P0/P1 各重试一次"的时长与 `window_hours`。
11. **三版候选与择优**：A（基线）/B（预算约束版）/C（功效优先版），每版 `n_per_group/cost/hours/changes`，
    `changes` 要说清改了哪个设计量；`recommendation` 写 `id`/`rationale`/`sacrifice`。
12. **机器校验**：`python3 scripts/design_checklist.py --plan work/plan.json --corpus work/corpus.txt
    --plan-md work/plan.md --out work`，退出码非 0 时逐项改方案（不是改脚本）。
13. **成稿与产出**：写 `work/plan.md` 与 `work/draft.json`，emit 出 `result.json`；
    `plan.md`、`plan.json`、`checklist.md`、`checklist.json`、`basis_table.csv`、`failure_chain.md`
    一并放 `/app/output/`。
14. **收尾**：`python3 scripts/kernel.py check --out /app/output --contract-dir work` 必须 PASS
    （逐项核对契约字段与必交工件）；回读预算与工时，确认与材料中的价格/排期一致。

## 文件说明

- `scripts/kernel.py`：init / index / verify / emit / check，仅标准库，无网络。
- `scripts/design_checklist.py`：六类要素、依据标注、取值回溯、预算/工时算术、版本与措辞校验。
- `scripts/failure_chain.py`：把 `steps` 与 `risks` 编成失败链表，算阻塞面与止损优先级。
- `scripts/scenario_audit.py`：有限域/逐版价格/设备独占预约的算术复核。
- `scripts/section_audit.py`：核对方案正文的章节完整性与数字绑定（审自己的成稿用）。
- `scripts/pack.py`：打包 + sha256 + 资源上限核对。
- `references/design-controls.md`：对照设计矩阵、参数依据分级、风险预案写法与反例。
- `references/output-contract.md`：默认输出字段、`plan` 结构、一致性约束与 10 条未确认项。
- `references/scenario-audit.md`：场景审计输入格式。
- `references/blocked-reasons.md`：26 个拒绝码与 detail 要求。
- `references/example.md`：示意输入/输出（合成示例，非正式案例答案）。

## 自检

```bash
python3 examples/selftest.py     # 1 正例 + 2 负例，打印「N 项断言，M 项失败」
python3 eval/metrics.py          # 按 eval/rubric.json 独立复算 12 项，全过退出 0
python3 scripts/pack.py          # 打包 + sha256 + 文件数/单文件/总量核对
```

`selftest.py` 在 `examples/_out/` 下现场生成**合成**设备表、价格表、背景说明与 5 步方案
（非官方样例），真实跑 init/index/design_checklist/failure_chain/emit/check，断言六类要素、
算术、三版差异与四个必交工件；两个负例分别是缺 `case.json` 与只有一版候选且风险不足。
`templates/checklist.json` 是 14 项交付前清单，未勾选项不得写成"已完成"。
