# 输出契约（analysis · research-data-cleaner）

`kernel.py emit` 以 `case.json` 的 `output_contract` 为准逐字段回填；契约缺字段时按本表兜底，
并在 `limits` 注明"契约缺失、使用默认字段"。`case_id` 始终原样回填。

| 字段 | 类型 | 必填 | 来源 | 说明 |
|-|-|-|-|-|
| case_id | string | 是 | case.json | 原样回填，不改写 |
| status | enum | 是 | draft | `ok` / `partial` / `blocked` |
| result_table | string | 是 | `cleaned.csv` | 清洗后的结果表（UTF-8-SIG，含 `_flag`/`_lod` 列） |
| rules_file | string | 是 | `rules_table.csv` | step/field/rule/action/rationale/affected |
| change_log | string | 是 | `change_log.csv` | step/field/row/before/after/reason，逐条可回滚 |
| dq_report | string | 是 | `dq_report.md` | 字段级缺失前后、异常条数、动作、未决项 |
| data_snapshot | string | 是 | `snapshot.json` | 输入 sha256、字节数、编码、分隔符、行列数、主键 |
| metrics | object | 是 | `make_dq_report.py` | 行数守恒、去重条数、缺失前后、`_lod`/异常计数、自检布尔值 |
| anomalies | array | 是 | `outlier_meta.json` | 解析失败、异常值、低于检出限的处置说明 |
| code_path | string | 是 | 固定 | `scripts/clean_pipeline.py`（配合 `flag_outliers.py`、`make_dq_report.py`） |
| uncertainty | array | 是 | 台账 | 未插补、未剔除、单位/主键待确认等 |
| limits | string | 否 | 自检 | `partial` 的原因与未完成项 |

## 一致性约束

- `metrics.rows_out` 必须等于 `cleaned.csv` 实际行数；`rows_in - duplicates_removed == rows_out`。
- `missing_after` 不含 `_lod=1` 的单元格（低于检出限≠缺失）。
- 报告、日志、结果表三者数字由同一脚本回读生成；不一致时修脚本，不改数字。
- 额外产物：`cleaned_unflagged.csv`（回滚副本）随结果一并放入 `/app/output/`。

## 产物与生成条件

| 产物 | 是否必需 | 字段 | 生成条件 |
|---|---|---|---|
| `result.json` | 必需 | 上表全部契约字段 + `case_id` | `kernel.py emit` 读取 `work/draft.json` 与 `work/contract.json` 后写出 |
| `cleaned.csv` | 必需（`status=ok`） | 归一后的表头 + 原始列 + `<col>_flag` / `<col>_lod` | `clean_pipeline.py` + `flag_outliers.py` |
| `rules_table.csv` | 必需（`status=ok`） | `step/field/rule/action/rationale/affected` | 每个被改字段至少一行；无改动时只有表头 |
| `change_log.csv` | 必需（`status=ok`） | `step/field/row/before/after/reason` | 每次值变化一行，去重行写保留的源行号 |
| `dq_report.md` | 必需（`status=ok`） | 字段级缺失前后、异常条数、动作、未决项 | `make_dq_report.py` 回读 `cleaned.csv` 重算后写出 |
| `snapshot.json` | 必需（`status=ok`） | `sha256`/`bytes`/`encoding`/`delimiter`/`rows_in`/`rows_out`/`duplicates_removed`/`key` | `clean_pipeline.py` 只读输入时计算 |
| `cleaned_unflagged.csv` | 必需（`status=ok`） | 异常标记前的表 | `flag_outliers.py` 生成回滚副本 |
| `profile.json` / `evidence.json` / `corpus.txt` | 可选（工作区） | 列画像、材料索引 | `data_profile.py` / `kernel.py index` |
| `work/draft.json` | 内部 | `status`/`fields`/`uncertainty`/`limits`/`artifacts` | 各步骤写入，`emit` 读取 |

字段归属：`status`/`limits`/`uncertainty` 给平台；`cleaned.csv`/`result_table` 给下游分析；`rules_table.csv`/`change_log.csv`/`dq_report.md` 给复核人逐条回滚与复算。

## 以下字段未经官方样例确认

1. `case.json` 的真实键名（`case_id`/`id`/`caseId`/`task_id` 仅按别名兼容）。
2. `output_contract` 的嵌套写法（裸列表、`{"fields":[]}`、`{"required":[]}` 已兼容，是否还有别的包装层未确认）。
3. 平台是否要求固定文件名（本包默认 `result.json` + 上表五件套 + 回滚副本）。
4. `status` 的官方枚举（本包用 `ok`/`partial`/`blocked`，也接受 `success`/`refused`）。
5. `metrics.checks` 的键名是否被平台直接采信。
6. `anomalies` 的元素结构（本包为 `{type, detail, action}`）。
7. 数据字典的真实字段名（单位列、缺失标记、物理上下限）未与官方样例对齐。
