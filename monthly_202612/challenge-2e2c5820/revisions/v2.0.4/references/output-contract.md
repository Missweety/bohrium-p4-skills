# 输出契约

`result.json` 顶层字段（`case.json.output_contract` 出现同名时以题面为准；未给契约时按本表兜底）：

| 字段 | 类型 | 含义 | 完成标准 |
|-|-|-|-|
| `case_id` | string | 案例标识 | 与输入一致 |
| `status` | string | `ok` / `partial` / `blocked` / `refused` | `partial` 必须在 `limits` 说明原因 |
| `verdict` | string | `feasible` / `conditionally_feasible` / `not_feasible` / `insufficient_evidence` | 与 `blockers`、`conditions` 自洽 |
| `summary` | string | 一句话结论 + 核查/阻塞/待补计数 | 计数与实际列表一致 |
| `findings` | array | 逐条核查记录 | 每条含类目、状态、严重度、方案定位、资源证据、动作 |
| `conditions` | array | 放行条件 | 每条可执行、指向具体资源或批件 |
| `blockers` | array | 阻塞项 | 非空时 `verdict` 必须为 `not_feasible` |
| `risks` | array | `{trigger, consequence, mitigation, severity}` | 有触发条件与缓解动作 |
| `confirmations` | array | `{item, why, evidence}` | 不把待确认写成已落实 |
| `evidence_map` | array | `{claim, source, line, quote}` | 每行可回查 |
| `uncertainty` | array | 口径/单位/识别不确定 | 与 `limits` 区分：这是判断不确定，不是缺文件 |
| `limits` | string | 不可读文件、缺失材料、脚本失败 | 失败时不得留空 |
| `changes` | array | 与题面契约的差异及处理 | 无差异可为空 |

`findings[]` 字段：

| 字段 | 取值 |
|-|-|
| `category` | equipment / materials / sample / ethics / safety / time / budget / parameter / personnel |
| `status` | found / missing / conflict |
| `severity` | blocker / major / minor / info |
| `plan_file`, `plan_line`, `plan_quote` | 方案定位，必须能按行号回查 |
| `resource_evidence[]` | `{source, line, quote, negative}`，资源清单定位 |
| `action` | 下一步可执行动作（补件、替代、复跑） |

附带工件：`feasibility_report.md`（人读）、`findings.csv`（进评审表）。

## 以下字段未经官方样例确认

本包**没有**拿到平台真实样例的 `result.json` 与真实方案/资源清单，下列内容按题面描述与自定合成夹具
推定，接真机前需逐一核对：

1. `output_contract` 是字段名数组、字段名→类型对象，还是 JSON Schema；本包三种都兼容，只实测数组。
2. `verdict` 的合法取值是否就是 `feasible` / `conditionally_feasible` / `not_feasible` / `insufficient_evidence`（本包未用 `ok`/`blocked` 作为 verdict）。
3. `summary` 是否要求固定句式（本包写"结论：不可行。共核查 N 条，阻塞 M 条、待补 K 条。"）。
4. `findings[]` 是否需要 `plan_section`；本包保留该键但多数情况下为空串。
5. `resource_evidence[]` 的 `negative` 字段是否被平台要求（本包用它标否定证据）。
6. `blockers` 与 `findings` 是否允许重复条目（本包 blockers 是 findings 中 severity=blocker 的投影）。
7. `confirmations[]` 的字段名（本包用 `{item, why, evidence}`）。
8. `status=partial` 与 `verdict=insufficient_evidence` 的组合是否被接受。
9. `evidence_map[]` 是否要求覆盖全部 findings（本包只保证关键结论有行号与引文）。
10. `sources` 是否期望绝对路径或相对路径（本包用相对文件名，避免泄漏本机路径）。
