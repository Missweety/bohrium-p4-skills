# 输出契约

`result.json` 顶层字段。`case.json.output_contract` 给出的字段优先；未给时按本表兜底。
字段名大小写/下划线/连字符不敏感，常见同义词（`recommended_parameters`、`cost_estimate`、
`search_strategy` 等）会归一到本表字段。

| 字段 | 类型 | 含义 | 完成标准 |
|-|-|-|-|
| `case_id` | string | 案例标识 | 与输入一致 |
| `status` | string | `ok` / `partial` / `blocked` / `refused` | `partial` 必须在 `limits` 说明 |
| `recommendation` | object | `{choice, plan_id, rationale, settings, expected_effect}` | 选择理由可回溯到材料 |
| `parameter_plan` | array | 每参数 `{parameter, suggested, min, max, step, unit, requested, in_domain, reason}` | 建议值在 `[min,max]` 内且步进对齐 |
| `feasible_domain` | array | `{parameter, category, unit, min, max, step, source, line, quote}` | 每条边界带文件与行号 |
| `response_metrics` | array | `{metric, value, unit, source, line, quote}` | 材料无响应数值时为空并写 `uncertainty` |
| `search_plan` | object | `{method, initial_points, batch_per_round, max_rounds, stop_criteria, reproducibility}` | 停止判据可判定 |
| `cost_model` | object | `{unit_price, duration_hours, budget, estimated_cost_per_run, arithmetic, unknowns}` | 算术式与单位自洽 |
| `assumptions` | array | `{item, detail}` | 假设显式，不埋在正文 |
| `variables` | array | `{name, role, unit}` | 区分自变量/响应量 |
| `controls` | array | `{name, detail}` | 有对照与重复口径 |
| `risks` | array | `{trigger, consequence, mitigation}` | 有触发条件与缓解动作 |
| `exceptions` | array | `{case, action}` | 覆盖无可行解/约束冲突/缺数/设备报错 |
| `confirmations` | array | `{item, why, evidence}` | 不把待确认写成已落实 |
| `evidence_map` | array | `{claim, source, line, quote}` | 每行可回查 |
| `validation` | object | `{arithmetic_recomputed, checks[], rerun}` | 复算式与结论齐全 |
| `uncertainty` | array | 判断不确定（口径、单位、识别） | 与 `limits` 区分 |
| `limits` | string | 缺文件、不可读、脚本失败 | 失败时不得留空 |
| `changes` | array | 与题面契约的差异及处理 | 无差异可为空 |

附带工件：`optimization_report.md`（人读）、`parameter_plan.csv`（进评审表）。

## 以下字段未经官方样例确认

本包**没有**拿到平台真实样例的 `result.json` 与真实参数域/价格合同，下列内容按题面描述与
自定合成夹具推定，接真机前需逐一核对：

1. `output_contract` 是字段名数组、字段名→类型对象，还是 JSON Schema；本包三种都兼容，只实测数组。
2. `recommendation.plan_id` 是否要求指向真实候选方案 id（本包用 A/B/C 或 `start_point`）。
3. `parameter_plan[]` 的 `requested`（原请求值）是否被平台需要（本包保留，用于说明裁剪）。
4. `feasible_domain[]` 的 `line` 是否要求与平台 locator 一致（本包用材料内行号）。
5. `cost_model` 是否要求拆到 `unit_price`/`hourly_rate` 两个对象（本包拆开，便于独立复算）。
6. `validation.checks[].result` 的合法取值是否只有 `PASS`/`FAIL`/`SKIP`。
7. `search_plan.stop_criteria` 的条目结构（本包为字符串数组）。
8. `exceptions[]` 与 `violations[]` 是否会被平台要求（本包都写，可能重复）。
9. `status=partial` 与 `recommendation` 非空是否冲突（本包允许 partial 给起始探索点）。
10. `self_check` 要求哪些键（本包给 `{checklist, errors}`）。
