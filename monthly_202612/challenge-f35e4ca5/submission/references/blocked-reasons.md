# 拒绝码与措辞（科研图表解析与数值证据抽取）

`scripts/run_case.py` 用 `result.json.status` + stderr 摘要表达结论；退出码固定为 0
（内部异常也写 failed 结果，见 README 已知缺陷）。下表把信号映射成稳定拒绝码，
`examples/selftest.py` 按表核对。

| code | 触发条件 | detail 必须包含什么 |
|-|-|-|
| `no_text_document` | 材料中没有可解析正文与可登记的表/图（含输入目录不存在、空目录、`materials` 全部缺失） | `[run_case] no text document; images=N tables=M`；`coverage=null`，`uncertainty.notes` 写明"按 failed 处理" |
| `unreadable_pdf` | PDF 文件头损坏或 `pdftotext`/`pypdf` 均失败 | `tier=unreadable`、`reason=pdftotext_missing|pypdf_error`；不把 0 结果报成 success |
| `no_text_layer` | 扫描件无文本层 | 页号列表；`extraction_failed` + 人工接管位置；不 OCR 编造 |
| `image_only` | 材料只有图片 | `status=partial`；`pixel_reading=not_performed`，明确"像素读数未执行" |
| `field_not_reported` | 字段在材料中确实没有 | 该 field 标 `not_reported`，不填 0 或猜测值 |
| `field_extraction_failed` | 脚本判定 reported 但取不到 value | 自动降级 `extraction_failed` 并写 notes（需人工接管） |
| `anchor_unresolved` | 引文锚点无法回到具体句/行 | 锚点字符串与失败原因；A3 记入 failures |
| `quote_not_verbatim` | 引文与原文不逐字一致 | 差异片段；A4 记入 failures，不得"改到能匹配" |

## 措辞要求

- 引用 stderr 的 `[run_case]` 行与 `uncertainty.notes` 原文，不概括成"解析失败"。
- 明确写出未产出哪些内容（`coverage`、`parsed`、字段表）。
- 拒绝时 `coverage` 必须为 null，不得给 0 计数冒充"解析成功但没数据"。
- 不得声称读过图片像素；不得在 `failed` 时给出任何抽取出的数值。
