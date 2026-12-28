# result.json 契约

`/app/output/result.json` 必须包含 `case.json` 中 `output_contract` 声明的**全部**字段，
并额外提供下列基础字段；缺失字段不得静默省略，应写 `null` 并记入 `issues`。

| 字段 | 类型 | 说明 |
|---|---|---|
| `case_id` | string | 与 `case.json` 的 `case_id` 一致 |
| `status` | enum | `success` / `partial` / `failed`，与 `issues` 一致 |
| `sources` | array | 读取的输入文件、解析方式、sha256；不可读项标注原因 |
| `deliverables` | array | 实际写出的文件路径与大小 |
| `uncertainty` | array | 需人工确认或无法自动核验的事项 |
| `change_log` | array | 读了什么、做了哪些核验、为何是该状态 |
| `issues` | array | 未通过项、级别与原因 |
| `contract_fields` | object | 契约字段名到实际值的映射 |

判定规则：

- `success`：契约字段齐全，无 error 级 issue，产物存在且可重开/可解析。
- `partial`：产物完整但存在开放 issue、无法核验项或材料缺口，须写清原因。
- `failed`：无可用输入或无法产出，不写占位内容，仍输出全部契约字段。

字段名以运行时 `output_contract` 为准，本 Skill 不硬编码具体业务字段。

## 产物清单

| 产物 | 是否必需 | 字段 | 生成条件 |
|-|-|-|-|
| `result.json` | 必需 | 契约字段 + `case_id`/`status`/`sources`/`uncertainty`/`change_log`/`audit` | 每次运行 |
| `review_sheet.json`（work） | 必需 | 字段逐条复核表 | 每次运行 |
| `doc.json`（work） | 必需 | 页/节/句/数值/表/图注 | 每次运行 |
| `field_results.json`（work） | 必需 | 每个 field_id 的 state/value/evidence | 每次运行 |
| `audit.json`（work） | 必需 | A1–A7 复核项与 failures | 每次运行 |

## 以下字段未经官方样例确认

1. `parsed` 下 `units/tables/axes/captions/images` 的键名是否为官方命名。
2. `evidence[].anchor` 形式 `p.1/tab.1/row.4` 是否被平台接受（或要求 `{page,table,row}` 对象）。
3. `coverage` 的计数口径（`table_numeric_values` 是否含显著性标记列）。
4. `status` 的取值集合是否只用 success/partial/failed/blocked。
5. `audit` 是否允许作为 `result.json` 的附加键出现。
6. `uncertainty` 使用对象（level/notes/unresolved）还是数组。
