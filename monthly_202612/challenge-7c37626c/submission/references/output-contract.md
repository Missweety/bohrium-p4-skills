# 产物契约（公式解析与数学推理）

`case.json` 若给出 `output_contract`，以题面为准；本文件只做补全。
字段名不固定时，`run_case.py` 用别名表把契约字段映射到下面这些槽位，并在
`result.json.contract_check` 里写出 `required` / `present` / `missing`。

## 0 产物一览

| 产物 | 是否必需 | 字段 | 生成条件 |
|-|-|-|-|
| `result.json` | 是 | `case_id`、`status`、`answer`、`structured`、`evidence`、`uncertainty`、`limits` | 所有路径都写（含 `blocked`） |
| `formula_sheet.md` | 是 | 逐式 LaTeX、结构计数、符号表、推导步骤 | 抽到至少一处公式表示 |
| `symbols.csv` | 是 | `symbol`、`meaning`、`unit`、`definition_status`、`locator` | 同上 |
| `formula_check.json` | 是 | `verdict`、`errors`、`warnings`、`counts` | 每次运行末尾由 `formula_check.py` 生成 |
| `quote_check.json` | 是 | `verdict`、`total`、`failed`、`results[]` | 有 `evidence` 引文时 |
| `work/evidence.json`、`work/corpus.txt` | 否 | 材料索引（可读性、字符数、sha1）与统一文本 | `kernel.py index` 之后 |
| `work/formulas.json` 等 | 否 | 公式/符号/推导/数值四张中间表 | 调试用分步链路 |

## 1 result.json 字段

| 字段 | 类型 | 必填 | 说明 |
|-|-|-|-|
| `case_id` | string | 是 | 原样回填；`case.json` 不可解析时取输入目录名 |
| `status` | enum | 是 | `ok` / `partial` / `blocked` / `refused` |
| `answer` | string | 是 | 主答案（按题面语言），说明认到几式、缺什么 |
| `structured` | object | 是 | `formulas[]`、`symbols[]`、`derivations[]`、`numeric_checks[]` |
| `evidence` | array | 是 | `[{claim, source_path, locator, quote}]`，`quote` 必须是原文片段 |
| `uncertainty` | array | 是 | 未报告/无法判断项；无则空数组 |
| `limits` | string | `partial`/`blocked` 时必填 | 缺哪个文件、哪个式号、哪条证据不足 |
| `contract_check` | object | 是 | `required` / `present` / `missing` |

## 2 structured.formulas[] 字段

| 字段 | 说明 |
|-|-|
| `id` | 式号；MathML 有 `xml:id` 时沿用，否则按出现顺序编号 |
| `status` | `transcribed` / `extracted` / `insufficient_evidence` |
| `latex` | 转写结果；`insufficient_evidence` 时必须为空字符串 |
| `structure` | `{fractions, subscripts, superscripts, bracket_depth}` 计数 |
| `source` | `{path, locator}`，不可为空 |
| `uncertainty` | 该式的开放不确定项 |

## 3 structured.symbols[] 字段

`symbol`、`meaning`、`unit`（缺失时写 `null` 并在 `note` 说明）、`definition_status`
（`reported` / `conventional` / `context_inferred` / `unknown`）、`locator`、`quote`、`note`。
`definition_status=unknown` 的符号不得参与数值代入。

## 4 以下字段未经官方样例确认

本包按题面描述与本地合成夹具实现，**未与平台官方样例逐字对齐**：

| 待确认项 | 本包当前做法 |
|-|-|
| `case.json` 真实字段名 | 只按别名表识别（`case_id`/`task`/`output_contract`/`focus` 等） |
| 公式 XML 的真实文件名 | 只认 `artifacts/source-formulas.xml`（及 `source_formulas.xml` 变体），其他名字回退文本层 |
| `status` 是否允许 `refused` | 本包允许；题面若只允许三值需映射到 `blocked` |
| `structured` 的子字段命名 | `formulas` / `symbols` / `derivations` / `numeric_checks`，未与官方 schema 核对 |
| `formula_sheet.md`、`symbols.csv` 是否为平台要求的产物名 | 本包自定；平台若要求别的文件名需在 `run_case.py` 侧加别名 |
| 数值容差 | 本包按报告精度判定 `consistent`/`inconsistent`，阈值未与官方口径核对 |
