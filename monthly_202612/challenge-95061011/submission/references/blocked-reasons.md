# 失败态与拒绝原因

本包的入口 `scripts/run_case.py` **任何已处理的路径都退出 0**，失败不靠退出码表达，
而靠 `result.json.status` 与 `limits` / `uncertainty` / `fields.status` 表达。
判定表如下：`failed` 等价于其他包的 `blocked`（无有效结论、无产物），
`partial` 表示有产物但缺证据或字段未取到。

| 情形标记 | result.status | 触发条件 | 必须写到哪些字段 |
|-|-|-|-|
| `no_readable_document` | `failed` | 输入目录里没有任何可抽取文档（pdf/tex/docx/md/txt 全无，或全部不可读） | `uncertainty.notes` 写 `no readable document in <dir> (documents=N …)`；`limits` 写材料缺口；不生成 `comparison_matrix.csv` |
| `target_fields_missing` | `partial` | 输入目录没有 `target-fields.json`（及兼容名 `target_fields.json` / `fields.json` …） | `fields.status=extraction_failed`；`fields.meta.error='target fields not found'`；矩阵为空，不凭空造单元格 |
| `workorder_document_missing` | `partial` | `comparison-workorder.json` 里列的文件在输入目录找不到 | `comparison.documents` 只含真实抽取到的文档；缺失文件写入 `fields.meta.extract_errors` 与 `uncertainty` |
| `document_unreadable` | `partial` / `failed` | 文档存在但抽不出文字（扫描件无文本层） | `sources[].tier` 标降级层级；`uncertainty` 记录不可读原因；不依据领域常识补内容 |
| `field_not_reported` | `partial` | 字段表驱动抽取后，全部字段 `status=not_reported` | `limits` 写 `status: not_reported` 与原因；`fields[].value` 必须为空（不填 0） |
| `case_json_unparsable` | `partial` | `case.json` 截断或非合法 JSON | 回退默认契约；`case_id` 取输入目录名；`change_log` / `uncertainty` 记录解析失败 |
| `case_json_missing` | `partial` | 目录下没有 `case.json` | 同上，契约取本包默认字段集，不猜测任务要求 |
| `contract_field_missing` | `partial` | `output_contract.required` 里有字段本包无法产出 | `contract_check.missing` 列出缺的字段名；`uncertainty.unresolved` 同步记录 |
| `audit_errors` | `partial` | 独立复核（`audit_result.py`）报 `pass=false` | `audit.errors` 逐条落地，状态不得为 `success` |

## 措辞要求

- 引用 `limits` / `uncertainty` 原文，不概括成"材料有问题"。
- 明确写出"未生成 `comparison_matrix.csv`"或"矩阵为空"，不要让读者以为有对照结论。
- 给出可执行下一步：补 `target-fields.json`、补工作单列出的文件、提供含文本层的 PDF。
- 不得用单篇结论冒充多文档对照，也不得把不同数据集/物质池化合并。

## 状态取值

| status | 含义 |
|-|-|
| `success` | 契约齐全、每格有锚点与逐字引文、可比性判定完成 |
| `partial` | 已产出矩阵，但存在未报告字段、单位/条件不可比、文档缺失或复核告警 |
| `failed` | 无可读材料，未产出任何对照结论（等价 blocked） |
