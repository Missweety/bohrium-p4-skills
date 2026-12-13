# result.json 输出契约

`/app/output/result.json` 必须包含 `case.json` 中 `output_contract.required` 声明的**全部**字段，
外加下表的基础字段。缺失字段不得静默省略：写诚实占位并把字段名记入
`uncertainty.unresolved`（不是 `issues`，本包不产生该键，见文末）。

| 产物 | 是否必需 | 字段 | 生成条件 |
|---|---|---|---|
| `result.json:case_id` | 必需 | string，与 `case.json:case_id` 一致 | 任何运行路径 |
| `result.json:status` | 必需 | enum `success` / `partial` / `failed` | 任何运行路径，与 `audit`、`uncertainty.unresolved` 一致 |
| `result.json:<契约字段>` | 必需 | 类型由运行时契约决定（`slides` 数组、`slide_count` 整数、`render_log` 对象…） | 契约声明即生成，缺失写占位 |
| `result.json:sources` | 必需 | array，每项 `file` / `locator` / `fields` / `tier` | 抽取成功后；`failed` 时为空数组 |
| `result.json:uncertainty` | 必需 | 对象，`level` / `notes[]` / `unresolved[]` | 任何运行路径；未解决项必须逐条列出 |
| `result.json:change_log` | 必需 | array，读了什么、跑了哪些步骤、为何是该状态 | 任何运行路径 |
| `result.json:audit` | 必需 | 对象，`pass` / `errors[]` / `warnings[]` / `checks[]` | 独立进程 `audit_result.py` 复核后 |
| `result.json:slides[]` | deck 类契约必需 | `slide_no` / `title` / `claim` / `bullets[]` / `speaker_notes` / `evidence[]` / `needs_review` | 契约含 slide/deck/render/deliverables 或给了模板/起始稿 |
| `result.json:slide_evidence[]` | deck 类契约必需 | `slide_no` / `title` / `claim` / `evidence[]` / `needs_review` | 同上 |
| `result.json:render_log` | deck 类契约必需 | `pptx` / `pdf` / `preview` / `slides` / `template` / `degraded[]` | 同上；路径为交付目录下的相对文件名 |
| `result.json:artifacts[]` | deck 类契约必需 | `path` / `kind` / `bytes`（pptx 另含 `template`/`layout`/`slides`） | 同上 |
| `result.json:fields[]` | 提供目标字段表时必需 | `field_id` / `status` / `value` / `unit` / `statistic` / `experimental_condition` / `comparator` / `paragraph_id` / `quote` / `candidates[]` / `notes` | 输入含 `target-fields.json` 等字段表文件 |
| `result.json:coverage.extraction` | 可选 | `tier` / `pages` / `encoding` / 单元与表格计数 | 主材料抽取成功后 |
| `deck.md` / `slide_evidence.json` / `deck.pptx` / `deck.pdf` | deck 类契约必需 | 见 SKILL.md「输出」 | 编排 lane 成功；pdf 依赖 `soffice` |

判定规则：

- `success`：契约字段齐全且非空、`audit.pass=true`、`uncertainty.unresolved` 为空、导出件存在。
- `partial`：产物完整但存在开放项（缺证据页、图注编号不一致、导出降级、字段
  `not_reported`/`extraction_failed`），须在 `uncertainty` 写明是哪一项。
- `failed`：无可用输入或无法产出；不写推测内容，仍输出全部契约字段的占位。

## 以下字段未经官方样例确认

本包**没有**拿到平台真实样例的 `result.json`，下列内容是按题面描述与本包自定合成夹具
推定的，接真机前需逐一核对：

1. `output_contract` 是否总以 `{"required":[...]}` 给出，还是也可能是顶层数组或 `{"fields":{...}}`（本包三种都兼容，但只实测了 `required`）。
2. 契约里 `deliverables` / `issues` / `contract_fields` 三个键是否真的会被要求；本包当前**不写**这三个键，只写 `artifacts` / `uncertainty` / 顶层契约字段。
3. `sources[]` 的 `locator` 取值格式（本包用 `p.N/sec.X/sent.K`、`tab.M/row.K`、`cap.M`）是否为平台可接受形式。
4. `uncertainty` 在题面里被称为"数组"还是"对象"；本包统一用对象，`notes`/`unresolved` 为数组。
5. `status` 是否还存在 `ok` / `blocked` 等其它合法取值；本包只产出 `success`/`partial`/`failed`。
6. `slide_count` 是否要求等于 `deck.pptx` 的实际页数（本包保证相等），以及是否包含备用页。
7. 页级证据字段名是 `slide_evidence` 还是 `page_evidence_map`（本包按 `contract_map` 别名映射，未在真机验证映射结果）。
8. 导出件命名是否必须固定为 `deck.pptx`/`deck.pdf`（本包用该名）。
