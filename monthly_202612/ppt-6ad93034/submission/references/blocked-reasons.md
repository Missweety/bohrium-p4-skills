# 拒绝态与必须写明的理由

本入口按平台约定**始终退出 0**：扫描件、空目录、坏 JSON 都不能让 Harness 崩。
因此"被拒绝"的证据是 `result.json` 的 `status` 与其 `uncertainty.notes`
（字段级则看 `fields[].status` 与 `notes`），而不是退出码。

`status = failed` 表示本次没有可用交付；`partial` 表示有产物但至少一项没做全。
两者都必须写明**缺哪个文件、哪个字段、哪条证据不足**，只写"失败"不算完成。

| code | 触发条件 | detail 必须包含什么 |
|-|-|-|
| `case_json_missing` | 输入目录找不到 `case.json` | 实际尝试的路径；`status=failed`，`sources=[]`，契约字段全部以占位出现 |
| `case_json_invalid` | `case.json` 不是合法 JSON 或顶层不是对象 | 文件路径 + "不是合法 JSON"；不得回退到空契约继续产出内容 |
| `no_readable_document` | 输入目录没有任何 `.pdf/.tex/.docx/.md/.txt` 文档 | `documents/images/aux` 三个计数 + `case.json:materials` 原文，便于判断是材料没挂上还是格式不支持 |
| `document_extraction_failed` | 有文档但抽取链路抛错或抽到空内容 | 异常文本 + 已读到的页数/字符数；`status=failed` |
| `scan_without_text_layer` | PDF 无文本层（扫描件）、加密或字体无法解码 | 文件名、页数、`coverage.extraction.tier`；字段行记 `extraction_failed`，说明人工接管位置 |
| `contract_field_missing` | `output_contract.required` 里的字段在结果里没有值 | 字段名清单写进 `uncertainty.unresolved`；不得静默省略该键 |
| `target_fields_unreadable` | `target-fields.json` 存在但无法解析出字段列表 | 文件路径 + 期望结构（`{"fields":[...]}` / 顶层数组）；此时按契约通用结构装配，不编造字段 |
| `field_value_unverifiable` | 字段行 `status=reported` 但 `value` 为空或不逐字出现在同一行 `quote` 里 | 字段 id + 实际 value 前 40 字 + "未逐字包含于引文"；该行降级为 `extraction_failed` |
| `field_not_reported` | 原文确实没有该字段（不是 0、不是空串） | 字段 id + "按 not_reported 处理（未填 0、未推测）" |
| `field_source_conflict` | 原文两处给出互斥取值 | 字段 id + 两处 `paragraph_id` 与逐字引文；不得二选一后当成唯一答案 |
| `lane_slides_failed` | 契约要求 deck/slides 但 `lane_slides.py` 未产出 `lane_slides.json` | 子进程 stderr 尾部 + `uncertainty.unresolved` 里的 `deck` |
| `template_missing` | 案例给了模板名但目录里找不到该 pptx | 期望文件名 + 实际目录清单；`render_log.template` 写明用默认母版 |
| `export_dependency_missing` | 缺 `python-pptx` 或 `soffice`/`lowriter`，无法导出 pptx/pdf | 缺哪个依赖 + 已降级交付的替代件（`deck.md`、`slide_evidence.json`）；`status` 随之 `partial` |
| `evidence_gap_on_page` | 某页没有任何带锚点的逐字证据 | 页号 + "需补证据或与相邻页合并"；进 `uncertainty.unresolved`，`status=partial` |
