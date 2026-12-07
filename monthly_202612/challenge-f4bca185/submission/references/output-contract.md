# 产物契约（文献数据清洗与标准化）

本文件定义 `scripts/main.py` 运行后在输出目录写出的产物与字段。题面 `case.json` 若给出
`output_contract`，以题面为准；本文件只做补全。

## 0 产物一览

| 产物 | 是否必需 | 字段 | 生成条件 |
|-|-|-|-|
| `clean_table.json` | 是 | `case_id`、`columns`、`units`、`rows`、`unmapped_fields`、`summary` | `status ∈ {success, partial}` |
| `changes.jsonl` | 是 | 一行一条 `{row_id, field, rule_id, before, after, formula, note}` | `status ∈ {success, partial}`，可为空文件 |
| `pending.json` | 是 | `case_id`、`count`、`by_code`、`items[]` | `status ∈ {success, partial}` |
| `report.md` | 是 | 规则命中统计、待确认表、未映射字段、口径 | `status ∈ {success, partial}` |
| `result.json` | 是 | `case_id`、`status`、`outputs`、`summary`、`rules_applied`、`issues`、`limits`；blocked 时另有 `reason`、`missing_keys`、`invalid_keys` | 任何路径都写 |

## 1 clean_table.json

- `columns`：`["row_id", "source_id"] + key_fields + fields[].name`，顺序固定。
- `units`：`{字段名: 目标单位或 null}`，来自 `fields[].unit`。
- `rows[]`：每行至少含 `row_id`、`source_id`；每个字段一格，格子结构：

| 键 | 类型 | 含义 |
|-|-|-|
| `kind` | string | `single` / `range` / `value_pm` / `missing` / `text` |
| `value` | string\|null | `kind=single`、`value_pm` 时的数值（十进制字符串） |
| `low` / `high` | string\|null | `kind=range` 时区间两端，两端都保留 |
| `uncertainty` | string\|null | `kind=value_pm` 时的 ± 值 |
| `unit` | string\|null | 换算后的目标单位；解析不了时为 null |
| `raw` | string | **输入原文**，逐字保留，不覆盖 |

- 行级附加键：`duplicate_of`（被合并到哪一行或 null）、`duplicate_kind`
  （`duplicate_record` / `same_key_different_source`）、`merged_row_ids`（同源重复被合并的行）。

## 2 changes.jsonl

每行一个 JSON 对象，字段固定：`row_id`、`field`、`rule_id`、`before`、`after`、`formula`、`note`。
`formula` 必须写出换算因子或量化表达式（例如 `158.3 × 1 = 158.3`、`quantize(2, ROUND_HALF_UP)`），
不允许只写"已换算"。`rule_id` 取自包内规则库 `R-001`…`R-014`。

## 3 pending.json

`items[]` 每条含 `row_id`、`field`、`code`、`detail`、`action`。
`detail` 必须带原文（例如 `原始值为缺失标记 '—'`、`单位 'mAh g-1' 无法解析`），
`action` 必须给出可执行的下一步（回原文补哪一列、确认哪个单位）。

## 4 result.json

- `status` 取 `success` / `partial` / `blocked`。
- `blocked`：`outputs == []`，`reason.code` 与 `reason.detail` 必填，`missing_keys`/`invalid_keys` 列出具体键。
- `partial`：`issues` 非空，`summary.pending_by_code` 给出每类待确认的条数。
- `success`：`summary.pending == 0`。
- `limits`：固定列出本包不做的事（不判断科学合理性、不跨来源合并等）。

## 5 一致性要求

- `outputs` 列出的文件必须真实存在于输出目录且非空。
- `summary.rows_out` 必须等于 `clean_table.json` 的 `rows` 长度。
- `summary.pending` 必须等于 `pending.json` 的 `count` 与 `result.json` 的 `issues` 长度。
- 任一 `changes.jsonl` 的 `row_id` 必须能在输入 `rows` 中找到。

## 6 以下字段未经官方样例确认

以下内容本包按自定最小契约实现，**未与平台官方样例逐字对齐**，平台若给出 `output_contract`
应以题面为准：

| 待确认项 | 本包当前做法 |
|-|-|
| `case.json` 的真实字段名 | 只认 `case_id`/`fields`/`rows`/`key_fields`/`field_map`/`dedupe_on`/`disable_rules`，其他名字不猜 |
| `result.json` 顶层字段集合 | 本包最小集，可能少于平台要求 |
| 单元格值的编码方式（字符串 vs 数值 vs `{value, unit}`） | 本包用 `{kind, value, unit, raw}` 对象 |
| 待确认项是否要求独立文件 | 本包同时写 `pending.json` 与 `result.json.issues` |
| 变更记录的编号体系 | 本包自定 `R-001`…`R-014`，未与任何外部规则库对齐 |
