# 输出契约（最新文献发现与追踪 / lit-window-tracker）

`case.json` 若给出 `output_contract`，**以题面为准**；本文件只补全题面未写到的部分。
**写入位置**：以下字段在 `work/draft.json` 中放在 `fields.<name>`，因为 `kernel.py emit`
只复制 `output_contract` 列出的键。

| 字段 | 类型 | 必填 | 说明 |
|-|-|-|-|
| case_id | string | 是 | 原样回填 |
| status | enum | 是 | ok / partial / blocked / refused |
| answer | string | 是 | 本窗结论：窗口与时区、新增/版本更新/补抓/抑制各多少、判据、未完成项 |
| structured | object | 是 | 见下表 |
| evidence | array | 是 | `[{claim, source_path, line, quote}]`；quote 逐字取自 `corpus.txt` |
| uncertainty | array | 是 | 日期缺失/粒度粗/基线缺失/来源覆盖不足等 |
| limits | string | 否 | partial/blocked 时写明缺口 |
| tracking_runbook | string | 否 | `tracking_runbook.md` 相对路径 |

## structured 子字段

| 子字段 | 类型 | 说明 |
|-|-|-|
| subscription | object | `{subscription_id, timezone, window{start,end}, sources, blocks[]}`，与 `config_effective.json` 一致 |
| window_report | object | 与 `window_report.json` 的关键字段一致：`first_run`、`continuity`、`counts`、`run_id`、`config_sha1` |
| increment | array | `[{change_type, title, doi, dedupe_key, date_field_used, date_value, date_granularity, why_new}]` |
| backfill | array | 延迟入库条目（发布早于窗口、本窗首次出现） |
| suppressed | array | `[{title, dedupe_key, reason}]`；reason 必须是 `no_date/future_date/seen_before/off_topic/alert_cap/duplicate` 之一（可带参数） |
| snapshot_next | object | `{window{start,end}, keys[], generated_run_id}` 摘要；完整文件落盘 |
| alerts | array | 本次"应投递"的提醒（按优先级排序、已截断），**不代表已发送** |
| counts | object | 与 `window_report.counts` 完全一致，禁止手写 |

## 硬性要求

1. `increment` 中每条的 `why_new` 必须含：`reason`（key_absent_in_snapshot / version_changed /
   first_seen）、`field`（published / first_indexed）、窗口、`source_file`。
2. 首次运行（无快照）：`change_type` 只能为 `first_seen`，且 `answer` 明确"无基线，不能称新增"。
3. `counts`、`alerts` 与 `increment.jsonl`、`window_report.json` 必须自洽；以脚本输出为准。
4. `status: partial` 时必须写 `limits`：缺哪些来源、多少条无日期、是否被提醒上限截断。
5. 不写"已定时运行/已推送"；调度只是配置，投递证据只有题面材料里真实存在的记录。

## 产物清单

| 产物 | 是否必需 | 字段 | 生成条件 |
|-|-|-|-|
| `increment.jsonl` | 必需 | title/doi/dedupe_key/change_type/why_new/date_* | 每次运行（可为空文件） |
| `backfill.jsonl` | 必需 | 同上，`change_type=backfill` | 存在延迟入库条目时 |
| `suppressed.jsonl` | 必需 | title/dedupe_key/reason/source_file | 存在被抑制条目时 |
| `alerts.json` | 必需 | 按优先级排序并截断的提醒 | 每次运行 |
| `window_report.json` | 必需 | window/continuity/counts/run_id/config_sha1 | 每次运行 |
| `snapshot_next.json` | 必需 | window/keys/signatures | 每次运行 |
| `config_effective.json` | 必需 | 配置 + generated_query + config_sha1 | 每次运行 |
| `result.json` | 必需 | `output_contract` 全部字段 + case_id | 执行者用 `kernel.py emit` 落盘 |

## 以下字段未经官方样例确认

1. `result.json` 顶层字段名是否就是 `answer/structured/evidence/uncertainty/limits`。
2. `structured` 是否被允许承载 `window_report` 这类子对象，还是必须扁平化。
3. `why_new.reason` 的枚举是否需要固定为某几个取值。
4. `suppressed[].reason` 是否允许带参数（如 `off_topic(blocks=0)`）。
5. `evidence[]` 的行号口径（物理行 vs 记录序号）。
6. 平台是否要求 `status` 取 `ok/success` 中的哪一个。
