# 拒绝码与必须写明的理由

`status` 取值：`ok` = 六类要素齐备、算术自洽、依据可回溯；`partial` = 缺设备/价格/排期
导致部分参数只能 `assumed`（必须在 `limits` 列出）；`blocked` = 目标或约束缺失无法成案；
`refused` = 要求编造数据或替代伦理审查。

`design_checklist.py` 在存在硬错误时**退出码 1**，`kernel.py check` 在契约字段或必交工件
缺失时**退出码 1**。每条拒绝都必须写明**缺哪个字段、哪条算术、哪个参数取值在材料里找不到**；
只写"校验未通过"不算完成。

| code | 触发条件 | detail 必须包含什么 |
|-|-|-|
| `case_json_missing` | `--case`、`./case.json`、`/app/input/case.json` 都找不到 | 尝试过的路径；`contract.json` 写 `{"status":"blocked","missing":"case.json not found"}`，退 1 |
| `case_json_invalid` | `case.json` 不是合法 JSON 或顶层不是对象 | 文件路径 + 解析错误；不得按空契约继续成案 |
| `contract_unsupported` | `output_contract` 既不是对象也不是字段数组 | 实际形态（键名清单）+ 支持的形态说明 |
| `target_missing` | 研究目标或判读终点缺失 | "缺哪个可测终点"；`status=blocked`，不硬凑方案 |
| `hypothesis_unfalsifiable` | `hypothesis` 缺 `statement/direction/falsify_if/endpoint` | 缺的字段名 + 示例写法（"什么结果算否定"） |
| `variables_incomplete` | `variables.independent/dependent/confounders` 任一为空 | 缺哪一组；自变量还要写水平与操作定义，因变量要写仪器与单位，混杂要写控制手段 |
| `controls_insufficient` | 对照 <2，或 `type` 不合法，或没写 `excludes` | 实际对照数与类型；每条必须说明"排除哪一类混杂"；只有阴性对照时记 `warning` |
| `sample_size_invalid` | `n_per_group ≤0`、`groups <2`，或 `basis` 不在 `power/assumed/organizer_contract` | 实际值 + 合法取值；`basis=power` 还须有 `alpha/power/effect_size/sd` 与 `effect_size_source` |
| `parameter_basis_invalid` | `basis` 不在 `equipment_spec/organizer_contract/literature_in_material/assumed` | 参数名 + 实际 basis + 合法取值 |
| `parameter_field_missing` | 参数缺 `value`、数字值缺 `unit`、缺 `range` 或缺 `action` | 参数名 + 缺哪一项；`assumed` 参数还须有 `assumption` 与 `sensitivity` |
| `parameter_value_untraceable` | 非 `assumed` 参数的取值在材料原文里找不到（先原文命中，再数值 token 容错） | 参数名 + 实际取值 + "在 corpus 中未命中"；不得改数字凑通过 |
| `steps_unbound` | 步骤 <5、缺 `action`/`readout`、没绑定参数、引用了不存在的参数名、缺 `duration_h` | 步骤 id + 具体缺项；参数名必须是 `parameters[].name` 的原名 |
| `generic_wording` | 步骤动作或风险备选用"准备样品/设置对照/检测分析/统计分析/常规操作/按标准流程/注意安全/严格操作/约一天"等目录式措辞 | 步骤 id 或风险 mode + 命中的措辞 |
| `arithmetic_mismatch` | 耗材小计 ≠ Σ(数量×单价)，或 `total_hours ≠ sessions×hours_per_session` | 两个数各自的值与差值；先改方案，不改数字 |
| `budget_overrun` | `budget.total > cap`，或 `cap` 有值但缺 `currency` | 总额、上限、币种；裁剪顺序是"保对照、保重复、砍辅助指标" |
| `schedule_overrun` | `total_hours > window_hours`，或设备 `needs_h > available_h` | 工时与窗口（设备则写设备名与两个数）；给"减 n / 加批次"两版方案，不静默缩样本 |
| `step_sum_warning` | 步骤时长合计超过 `schedule.total_hours` | 记 `warning`，提示检查并行关系；不直接判错 |
| `risks_incomplete` | 风险 <3，或五段（mode/indicator/threshold/stop_loss/fallback）缺项 | 风险 mode + 缺哪一段；阈值材料没给就写"待确认"，不编造 |
| `versions_insufficient` | 候选 <3，或某版 `changes` 少于 12 字，或三版 `n/cost/hours` 完全相同 | 版本 id + 具体问题；三版不得只在措辞上不同 |
| `recommendation_invalid` | 缺 `recommendation.id`，或 id 不在版本集合里，或缺 `rationale`/`sacrifice` | 实际 id + 版本集合；"牺牲了什么"必须写 |
| `confirmations_missing` | 没有待确认项，或某项缺 `item/owner/why` | 缺哪一项；涉及人/动物样本且材料含伦理词时必须有伦理确认项 |
| `ethics_unconfirmed` | 材料含 patient/mice/human/动物/受试者/临床等词，但确认项里没有伦理条目 | 命中的材料词 + "需列伦理确认" |
| `pilot_claim_fabricated` | 方案里出现"预实验已/已完成预实验/已做过预实验/pilot study showed"等表述 | 命中的句子；没做过就是没做过，`basis` 不得用预实验 |
| `plan_md_missing` | 交付目录缺 `plan.md` / `plan.json` / `checklist.md` / `basis_table.csv` | 缺的文件名清单（`kernel.check` 退 1） |
| `plan_md_thin` | `plan.md` 少于 1200 字 | 记 `warning`，提示可能不足以执行 |
| `stats_dependency_missing` | 依赖 statsmodels 的功效计算不可用 | 缺哪个库 + 已降级为定量/定性说明；不得套用不满足前提的检验 |
| `refused_fabrication` | 要求编造设备型号、报价、货期、排期余量、预实验结论或安全/伦理批准 | 拒绝的具体对象；`status=refused`，不产出该内容 |
