# 产物契约（多文档比较与整合）

`/app/output/result.json` 必须包含 `case.json` 中 `output_contract` 声明的**全部**字段，并额外提供下表的基础字段；
缺失字段不得静默省略，应写 `null` 并记入 `contract_check.missing` 与 `uncertainty.unresolved`。
字段名以运行时 `output_contract` 为准，本包不硬编码业务字段。

## 0 产物一览

| 产物 | 是否必需 | 字段 | 生成条件 |
|-|-|-|-|
| `result.json` | 是 | `case_id`、`status`、`sources`、`uncertainty`、`change_log`、`contract_check`，外加契约声明的业务字段（本题为 `answer`、`fields`、`comparison` 等） | 所有路径都写（含 `failed`） |
| `comparison_matrix.csv` | 是 | `field_id` + 每文档 `value`/`unit`/`paragraph_id` + `relation` + `note` | 有可读文档且找到字段表；否则矩阵为空 |
| `work/field_results.json` | 否 | 逐字段结果 `fields[]`、`documents[]`、`meta` | 有可读文档 |
| `work/comparison.json` | 否 | `matrix`、`rows[]`、`comparability`、`comparable_subset`、`conflicts`、`unreported` | 多文档或契约含 comparison 槽位 |
| `work/audit.json` | 否 | `pass`、`errors`、`warnings`、`checks` | 每次运行末尾由独立进程复核 |
| `work/docset.json` | 否 | 逐文档页/节/句索引 | 文档抽取成功时 |

## 1 result.json 基础字段

| 字段 | 类型 | 说明 |
|---|---|---|
| `case_id` | string | 与 `case.json` 的 `case_id` 一致；`case.json` 不可解析时取输入目录名 |
| `status` | enum | `success` / `partial` / `failed`（`failed` 等价 blocked） |
| `sources` | array | 读取的输入文件、解析档位（`tier`）、段落数；不可读项写原因 |
| `uncertainty` | object/array | `notes`（开放不确定项）与 `unresolved`（未产出/未核验的契约字段） |
| `change_log` | array | 读了什么、做了哪些判定、为何是该状态 |
| `contract_check` | object | `required`、`present`、`missing` 三份列表 |
| `audit` | object | 独立复核报告（`pass`/`errors`/`warnings`/`checks`） |
| `comparison` | object | `documents`、`fields`、`matrix`、`rows`、`comparability`、`comparable_subset`、`conflicts`、`unreported` |
| `fields` | array/object | 逐字段结果：`field_id`、`status`、`value`、`unit`、`quote`、`paragraph_id` |

## 2 判定规则

- `success`：契约字段齐全、`contract_check.missing` 为空、每个 `reported` 单元格都有锚点与逐字引文。
- `partial`：产物完整但存在 `not_reported` 字段、单位/条件不可比、文档缺失或复核告警；`limits` 必须非空。
- `failed`：无可用文档或无法产出，不写占位内容，仍输出全部契约字段（值为 `null`/空数组）。

## 3 证据锚点格式

`p.N`（PDF 页序）、`sec.X`（第 X 个章节单元）、`sent.K`（该单元第 K 句）、`tab.M/row.K`、`cap.M`。
每个 `reported` 单元格的 `value` 必须是同格 `quote` 的连续子串，否则视为编造。

## 4 以下字段未经官方样例确认

本包按题面描述与本地合成夹具实现，**未与平台官方样例逐字对齐**，下列项需在拿到官方样例后复核：

| 待确认项 | 本包当前做法 |
|-|-|
| `case.json` 的字段表文件名 | 依次尝试 `target-fields.json`、`target_fields.json`、`fields.json`、`target-field-list.json`，再退回「文件名含 field 的 .json」 |
| 工作单文件名与结构 | 只认 `comparison-workorder.json` 的 `documents[].source_document_id/.file`，别名 `id`/`path` |
| `comparison` 是否属于官方契约字段 | 本包把 `matrix`/`rows`/`comparability` 放在 `comparison` 下，若官方要求顶层展开需调整 |
| `status` 词表 | 本包用 `success`/`partial`/`failed`；题面若规定 `blocked`/`refused` 需映射 |
| 单元格状态词表 | 本包用 `reported`/`not_reported`/`source_conflict`/`extraction_failed` |
| `deliverables` 字段 | 旧契约写 `deliverables`，本包实际用 `contract_check` + 输出目录文件清单，二者未统一 |
| 单位换算口径 | 本包不换算单位，只在 `comparability.units` 标 `unit_mismatch`；官方若要求换算需补 |
