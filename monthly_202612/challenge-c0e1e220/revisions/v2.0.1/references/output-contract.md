# 输出契约（analysis / 统计分析）

`case.json` 若提供 `output_contract`，**以题面为准**；本文件只补全与映射。
`result.json` 必须含 `case_id` 与 `status`，其余按下列字段回填。

| 字段 | 类型 | 必填 | 来源 | 说明 |
|-|-|-|-|-|
| case_id | string | 是 | contract.json | 原样回填 |
| status | enum | 是 | draft | ok / partial / blocked / refused |
| result_table | string | 是 | stat_report | 分组描述统计表 `stat_results.csv` |
| report | string | 否 | stat_report | 结果与解释 `report.md` |
| metrics | object | 是 | stat_report | 方法、α、各组 n、描述统计、前提检查、检验统计量与 df、p、效应量、区间、p 口径 |
| code_path | string | 是 | 本 Skill | 可复跑脚本（`stat_report.py`） |
| data_snapshot | object | 否 | stat_report | `{file, sha1}` |
| anomalies | array | 是 | stat_report | 缺失/重复/不可解析/零方差及处置 |
| uncertainty | array | 是 | stat_report | 功效不足、未做事后比较、配对结构未处理、单位不明 |
| limits | string | 否 | draft | partial 时说明缺哪一步 |

## 题面字段映射

- `p_value`/`test_result`/`statistics` → 从 `metrics.test` 取，缺失时填 `null` 并在 `limits` 说明。
- `effect_size`/`confidence_interval` → 从 `metrics.effect_size`、`metrics.test.diff_ci` 取。
- `cleaned_data`/`cleaned_table` → 填 `result_table`（已去重、注明排除规则）。
- `sample_size`/`n` → 填 `metrics.n_total`。
- 题面其它字段名：在 `work/draft.json` 的 `fields` 用**题面原名**补一条，`emit` 会原样搬运。

## 数值口径

| 量 | 口径 | 精度 |
|-|-|-|
| n | 去重并排除不可解析值后的观测数（逐组分别给） | 整数 |
| 均值 / SD | 样本均值、样本标准差（n−1） | 3–4 位有效数字 |
| 中位数 / IQR | 排序后位置法，Q1/Q3 取四分之一/四分之三位 | 3–4 位有效数字 |
| p | p<0.001 报上界，其余 3 位小数 | 统一格式 |
| 效应量 | Hedges g / η² / ω² / ε²，注明方向 | 3 位小数 |
| 区间 | 95% CI，注明方法与 df（t 分布或正态近似） | 3–4 位有效数字 |

## 产物落盘

| 路径 | 内容 | 是否由 emit 写出 |
|-|-|-|
| `/app/output/result.json` | 上表字段 | 是 |
| `/app/output/report.md` | 结果与解释 | 是（artifacts） |
| `/app/output/stat_results.csv` | 分组描述统计 | 是（artifacts） |

自查：`kernel.py check --out /app/output` 打印 PASS；emit 输出 `missing_contract_fields=none`。

## 产物与生成条件

| 产物 | 是否必需 | 字段 | 生成条件 |
|---|---|---|---|
| `result.json` | 必需 | 上表契约字段 + `case_id` | `kernel.py emit` 读 `work/draft.json` + `work/contract.json` 后写出 |
| `stat_results.csv` | 必需（`status=ok`） | `group/n/mean/sd/median/q1/q3/min/max/skew` | `stat_report.py` 去重与排除不可解析值后生成 |
| `report.md` | 必需（`status=ok`） | 数据体检、描述统计、前提检查、方法、效应量与区间、解释与限制 | `stat_report.py` 生成后由 Agent 按模板改写 |
| `stat_report.json` | 必需（`status=ok`） | `status`/`descriptives`/`checks`/`test`/`sensitivity`/`effect_size` | 同 `stat_report.py` |
| `draft.json` | 内部 | `status`/`fields`/`uncertainty`/`limits` | 同上，供 `emit` 使用 |
| `profile.json` / `evidence.json` | 可选（工作区） | 列画像、材料索引 | `data_profile.py` / `kernel.py index` |

字段归属：`status`/`limits`/`uncertainty` 给平台；`result_table` 与 `metrics` 给下游分析；`report.md` 给作者；`stat_report.json` 给复核人复算。

## 以下字段未经官方样例确认

1. `case.json` 的真实键名（`case_id`/`id`/`caseId`/`task_id` 仅按别名兼容）。
2. `output_contract` 的嵌套写法（裸列表、`fields`、`required` 已兼容）。
3. 平台要求的固定文件名（本包默认 `result.json`/`report.md`/`stat_results.csv`/`stat_report.json`）。
4. `status` 的官方枚举（本包用 `ok`/`review`/`partial`/`blocked`/`refused`）。
5. `metrics.test`/`metrics.effect_size` 的字段名是否与平台一致。
6. `p` 值文本格式要求（本包按 p<0.001 报上界、其余 3 位小数）。
7. 题面要求的结果段文字长度与语言（中/英）未对齐。
