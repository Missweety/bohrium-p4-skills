# 拒绝码与必须写明的理由

`blocked` 表示本次运行不能交付；`partial` 表示有可用产物但至少一项没做全。
两者都必须在 `result.json`（或对应证据文件）里写明：**缺哪个文件、哪个字段、
哪条证据不足**。只写"失败"或"数据不足"不算完成。

| code | 触发条件 | detail 必须包含什么 |
|-|-|-|
| `case_json_missing` | 指定路径与默认位置都找不到 `case.json` | 实际尝试过的路径；`contract.json` 写 `{"status":"blocked","missing":"case.json not found"}` |
| `case_json_invalid` | `case.json` 不是合法 JSON，或顶层不是对象 | 文件路径 + 解析错误文本 + 首处出错位置 |
| `paper_unreadable` | 论文无文本层、加密、格式不支持 | 文件名、格式、失败原因（缺 `pdftotext`/`pypdf`、扫描件等）、已读到的字符数 |
| `spec_missing_or_invalid` | `deck_spec.json` 不存在或不是合法 JSON | 路径 + 解析错误；不得回退到默认页级内容 |
| `evidence_quote_mismatch` | `evidence[].quote` 在原文中找不到逐字匹配，或去空白后 <12 字 | 页号 + 引文前 36 字 + "非原文逐字" |
| `figure_ref_untraceable` | `visual.ref` 不是论文编号形状（`Fig. 2a`/`Table 1`/`图 2`/`表 1`），或原文找不到 | 页号 + 实际 `ref` 值 |
| `number_untraceable` | 页面可见数字（标题/主张/要点）在原文找不到 | 页号 + 数字 + 提示"改回原文或删掉该数字" |
| `caption_missing` | 图表页没有 `visual.caption` | 页号 + `visual.type`/`ref` |
| `source_pages_missing` | 非标题/非备用页缺 `source_pages` | 页号 + 说明"必须能回到论文页/行" |
| `timing_out_of_budget` | 主讲页数不在窗口内，或逐页秒数合计偏离 `duration_min×60` 超过 `max(30 秒, 10%)` | 实际页数/秒数 + 允许窗口 |
| `slides_window_violated` | 主讲页数 < 下限或 > 上限（题面上限优先） | 实际页数 + 生效窗口 + 题面 `max_slides` |
| `export_dependency_missing` | 缺 `python-pptx` 或 `soffice`，无法导出 pptx/pdf | 缺哪个依赖 + 已降级交付的替代产物（spec/Marp/讲稿） |
| `render_unverified` | 有导出件但没有可核对的渲染记录 | 说明未渲染与需人工打开确认的位置 |

`status` 取值：`ok` = 页/秒合规、`selfcheck` PASS、有可编辑源文件；
`partial` = 缺导出依赖、部分页缺失或存在未消除的 `uncertainty`（必须在 `limits`
或 `uncertainty` 里写明是哪一项）；`blocked` = 上表任一 `blocked` 级拒绝码成立；
`refused` = 要求编造论文没有的图、表或数值。
