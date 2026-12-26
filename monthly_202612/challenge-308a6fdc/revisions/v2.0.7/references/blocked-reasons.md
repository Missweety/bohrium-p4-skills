# 拒绝码与降级原因（blocked / partial / refused）

写作链路的"拒绝"发生在四个关口：`init`（缺案例）、`index`（缺材料）、`section_audit`（证据造假）、
`emit`（契约字段产不出）。前两者用**非 0 退出码 + blocked 状态**，后两者用 `verdict` / `status` 降级。

| code | 触发条件 | detail 必须包含什么 |
| --- | --- | --- |
| `case_json_missing` | `--case` 指向的 case.json 不存在（含默认路径全落空） | `contract.json` 写 `status=blocked` 与 `missing="case.json not found"`；`init` 退出 1；不猜任务、不生成正文 |
| `case_json_unparsable` | case.json 存在但 JSON 非法 | `contract.json` 写 `status=blocked` 与解析错误；`init` 退出 1；不按默认模板硬写 |
| `no_material_indexed` | 材料目录/文件全不存在，或遍历后一个文件都没索引到 | `index` 退出 1，打印 `blocked: no material files found`；`evidence.json` 写 `status=blocked` 与 `missing`；不生成空语料正文 |
| `material_unreadable` | 文件存在但抽不出文字（扫描件 PDF、二进制） | `evidence.json` 的 `unreadable` 列表写出路径；正文不得据其补内容，`uncertainty` 记一条 |
| `fabricated_number` | 正文出现既不在 `source_map` value 也不在语料里的数值 | `verify` 的 `claims.json` 写 `verdict=review` 与 `unsupported_numbers`；`section_audit` 写 `verdict=fail`、`problems` 含 `numbers not traceable to source_map/corpus`，退出 1 |
| `citation_unresolved` | `\cite{key}` 或 `[n]` 在语料/参考文献里找不到 | `verify` 写 `citations_not_in_sources`；`section_audit` 的 `citations_unresolved` 逐条给出 `citation` 与 `reason`，判 fail |
| `source_map_broken` | 事实卡缺 `claim`/`value`/`source_path`/`locator`，或 `source_path` 指向不存在的文件 | `section_audit` 的 `problems` 写出 `source_map[i] missing ...` / `cites a missing file: ...`，判 fail |
| `contract_field_missing` | 契约要求的字段产不出（如 `artifact_path` 为空、字段名不在别名表） | `result.json` 该字段补 `null`，`status` 降为 `partial`，`limits` 写 `contract fields not producible: ...`，`emit` 退出 1；`check` 输出 FAIL 并列出缺项 |
| `audit_failed` | `section_audit` 判 fail | `emit` 把 `status` 从 `ok` 降为 `partial`，`limits` 追加 `audit failed: ...`；不保留 ok |
| `declaration_missing` / `section_short` / `caption_incomplete` | 缺声明段、章节偏短、图表题注不全 | 只记 `warnings`，`verdict=review`，**不**判 fail、不阻断交付；`self_check.warnings` 保留原文 |

补充约定：

- `verdict=fail` 只用于**证据造假**（数字查无此值、引用无法解析、事实卡指向不存在的文件）；
  其余质量问题记 warning，避免把"写得不够长"当成造假。
- `status` 只有 `ok` / `success` / `partial` / `blocked` / `refused` 五个值，拒绝码不写进 `status`。
- `partial` 必须在 `limits` 写清缺什么；`blocked` 必须写出缺哪个文件。
