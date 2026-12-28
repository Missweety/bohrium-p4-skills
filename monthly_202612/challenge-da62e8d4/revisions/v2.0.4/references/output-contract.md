# output 契约：产物、字段与生成条件

字段集合由 `/input/case.json` 的 `output_contract` 决定，支持三种写法：

```json
["case_id", "status", "answer", "reproduction", "plan", "evidence", "limits"]
{"fields": ["case_id", "status", "reproduction", "limits"]}
{"required": ["case_id", "status", "reproduction", "limits"]}
```

别名归一（大小写、连字符、下划线不敏感）：`results`/`verification` → `reproduction`；
`claim_list` → `claims`；`check_list` → `checks`；`summary`/`conclusion` → `answer`；
`reproduction_plan`/`steps` → `plan`；`materials` → `sources`；`gaps`/`unknowns` → `uncertainty`；
`limitations` → `limits`；`inconsistencies` → `conflicts`。未识别字段用 `structured` 填充并写
`_contract_field` 与 `_note`，明确标注"需人工确认"，不静默丢字段。

## 产物表

| 产物 | 是否必需 | 字段 | 生成条件 |
| --- | --- | --- | --- |
| `output/result.json` | 必需 | 契约字段（默认 9 项）：`case_id`、`status`、`answer`、`reproduction`、`evidence`、`sources`、`uncertainty`、`limits`、`change_log`；附加 `conflicts`、`metrics`、`coverage`、`audit`、`contract_check` | 任何输入下都写出；`blocked` / `failed` 时写降级版本（`reproduction.claims` 为空） |
| `output/reproduction_report.md` | 必需 | 头部 `case_id`/`status`/计数；`## 复现计划`（按 data/environment/parameters/commands/code 分节）；`## 逐条判定`；`## 边界` | 每次运行都写，内容随 `status` 变化；`blocked` 时只列计划缺口 |
| `work/doc.json` | 必需 | `meta`（materials/可读性）、`paragraphs[]`（`paragraph_id`、`source_file`、`text`） | 索引完成后立即写，供 audit 复算 |
| `work/reproduction.json` | 必需 | `plan`、`plan_complete`、`claims`、`checks`、`conflicts`、`summary` | 计划抽取 + 复算完成后写 |
| `work/checks.csv` | 必需 | `test`、`inputs`、`computed`、`reported`、`verdict`、`tolerance`、`paragraph_id` | 有 checks 时写；无 checks 时仍写表头 |
| `work/audit.json` | 必需 | `pass`、`checks[]`、`errors[]` | 独立进程跑 `audit_result.py` 后写；崩溃时写 `pass=false` 并记原因 |
| `output/*.csv` 额外表格 | 非必需 | 由契约或题面要求决定 | 仅当输入契约/题面明确要求表格产物时生成 |

`result.json` 的 `status` 只有四个值：`success` / `partial` / `blocked` / `failed`。

## reproduction 子结构

| 字段 | 类型 | 含义 | 生成条件 |
| --- | --- | --- | --- |
| `claims[]` | array | `claim_id`、`claim`、`quote`、`paragraph_id`、`source_file`、`status`、`missing_dependencies`、`checks`、`note` | 每句含 t/df、z、前后值或结果线索词时生成一条；无材料时为空 |
| `checks[]` | array | `test`（`student_t`/`normal_z`/`percent_change`）、`inputs`、`computed_p` 或 `computed_pct`、`reported_p` 或 `reported_pct`、`reported_operator`、`tolerance`、`verdict`、`paragraph_id`、`quote` | 只在原文给全输入时生成；输入不全时 `verdict=not_checkable` 且带 `reason` |
| `plan` | object | 五类：`data`/`environment`/`parameters`/`commands`/`code`，每项 `{kind,item,value,status,paragraph_id,quote,note}` | 每类至少一条；找不到就给 `status=missing` 的占位条目，不补默认值 |
| `plan_complete` | object | 五类各自是否有 `specified` 条目 | 与 `plan` 同步生成 |
| `conflicts[]` | array | 复算不一致的 check 原样列出 | `verdict=inconsistent` 时追加 |
| `summary` | object | `claims`、`checks`、`conflicts` 与五个判定计数 | 由列表实际长度统计，改列表必须同步改计数 |
| `method` | object | 复算口径、`no_model_training`、`no_external_data` | 固定文本，声明本工具不训练、不联网 |

`claim.status` 取值：`recomputed_consistent` / `recomputed_inconsistent` /
`partially_reproduced` / `not_reproducible` / `not_checkable`（互斥）。

## 状态判定

```
无可读材料                                  -> blocked
无 claims                                   -> partial
存在 recomputed_inconsistent                -> partial
全部依赖齐全、全部 consistent 且审计通过    -> success
其余                                        -> partial
运行器内部异常                              -> failed（仍写 result.json）
```

## 以下字段未经官方样例确认

- `result.json` 顶层是否必须含 `reproduction` 对象（官方若要求扁平化的 `claims`/`checks`，
  本工具在契约直接点名时已能返回顶层数组，但未拿到官方样例核对嵌套层级）。
- `status` 的官方枚举是否就是 `success`/`partial`/`blocked`/`failed`；若平台用
  `ok`/`partial`/`blocked`，需改 `build_result` 的映射。
- `checks[].tolerance` 是否被平台读取（目前只用于本地对照，不参与打分）。
- `plan` 五类名称（data/environment/parameters/commands/code）是否为官方字段；若题面用
  中文键或别名词表，需在 `SECTION_PATTERNS` 增加映射。
- `work/` 下的中间产物是否被平台收集（本包按"不影响评分也保留，便于复核"处理）。
- 是否存在 `output/` 之外必须写的路径（如 `/app/output/answer.md`）；未确认，故未写。
