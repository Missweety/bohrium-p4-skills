# 拒绝码与措辞（anchored-annotation-notes）

`status=blocked` 时必须写 `limits`；`search.py` 的拒绝直接给 `reason` 字段。

| code | 触发条件 | detail 必须包含什么 | 出处 |
|-|-|-|-|
| `materials_empty` | 材料目录不存在，或里面没有可读文档/批注导出 | 尝试过的路径、可读文件数 0、未生成伪清单 | `result.json:limits` 含"没有可读文档"，`annotations=[]` |
| `index_unreadable` | 检索索引文件不存在或不是合法 JSON | 目标路径与 OS 错误原文 | `search.py` 输出 `{"status":"blocked","reason":"index_unreadable: ..."}` |
| `case_missing` | 找不到 `case.json` | 说明按默认契约运行，契约字段以材料实际内容为准 | `result.json:limits` 末条 |
| `pdf_invalid_header` | PDF 文件头损坏或不是 PDF | 文件名与判定依据 | `result.json:failures_recovery.skipped[]`，`status=partial` |
| `text_layer_unavailable` | 扫描件/加密 PDF 无文本层 | 文件名与"未参与证据"说明 | `documents[].readable=false`、`anchor.status=text_layer_unavailable` |
| `low_fidelity_text` | 文本层乱码（CID 字体等），保真度 <0.55 | 文件名、保真度数值 | `anchor.status=low_fidelity_text`，`needs_review=true` |
| `quote_not_found` | 引文在该文件文本层里找不到 | 引文原文、声明页、声明源 | `anchor.status=quote_not_found`，进 `conflicts` |
| `ambiguous_anchor` | 同一引文在该页出现多次 | 首个字符区间 + 出现次数 | `anchor.ambiguous=true`，`needs_review=true` |
| `page_unknown` | 导出记录缺页码 | 文件名与记录 id | `anchor.status=page_unknown` |
| `export_only` | 只来自导出记录、未与原文核对 | 导出文件名与行号 | `anchor.status=export_only` |
| `unknown_type` | 批注类型无法归一 | 原始 subtype | `annotations[].type=unknown`，`needs_review=true` |
| `link_rejected` | 仅词面重合的关联候选 | 候选两侧 note_id 与拒绝原因 | `links[].accepted=false` + `reason` |
| `unsupported_carrier` | 文件类型不支持解析 | 文件名与扩展名 | `failures_recovery.skipped[].reason` |

## 措辞要求

- 引用原文：`anchor.status`、`reason`、`limits` 的句子照抄，不概括成"锚点有问题"。
- `blocked` 时写"未产出批注/笔记清单"，不要留空文件让人误以为已处理。
- `partial` 时写明是哪一类降级：待复核锚点数、不可读文件数、跳过文件数。
- 不得把 `quote_not_found` 改成"相邻段落"，也不得把颜色推成含义（除非案例给了 `color_legend`）。

## 退出码

| 入口 | 退出码 | 含义 |
|-|-|-|
| `scripts/run_case.py` | 0 | 恒定 0；成败看 `result.json.status`（`ok`/`partial`/`blocked`） |
| `scripts/search.py` | 0 | 恒定 0；索引不可读时输出 `status=blocked` + `reason` |
