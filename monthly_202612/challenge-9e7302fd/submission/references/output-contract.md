# 运行接口与适用范围

prepare 输入为实际材料目录，输出 evidence.json、source-index.md、review-template.json、preparation.json。
原文件路径和 SHA-256 与物理页/段绑定。纯文本的页仅为文本容器页，引用时优先使用行/段标识并说明文本来源。
PDF 每页换页符产生物理页定位，表格、公式和 OCR 需视觉核验。DOCX 读段落，不承诺保留版式。

render 接受 evidence.json 与 Agent 读原文后填写的 reviewed.json，输出审查报告、result.json 和 validation.json。缺字段、错源、改稿哈希、重复编号、未知类型都会记录。不得将模板未查项改成已查且省略证据。已查可以无问题。
quote 比对前归一空白/连字/软连字符，归一后须 ≥12 字符。validation.json.passed 仅当六个检查面均为 checked（not_checked 与 unable_to_determine 均计未完成）、无拒绝条目、unfinished_facets 为空且 status 非 failed 时为 true。
check_statistics 逐行独立检查；单行结构错误记 invalid_row/invalid_arms 并继续其余行，出现无效行或解析失败时退出码为 1。
缺材料时提交诚实 partial/failed 和具体原因。外部资源先按清单解析，再显式放入实际材料目录，记录其原始来源。
当前 case 的 output_contract 优先，Agent 应读取 schema 的全部字段与类型，针对实际任务完成最终 JSON。
机器核验通过只支持原文绑定与结构通过，语义、因果、统计适用条件由 Agent 核实。

## 产物清单（脚本原生）

| 产物 | 是否必需 | 字段 | 生成条件 |
|---|---|---|---|
| `evidence.json` | 必需 | `case_id`、`sources[]`、`paragraphs[]`（source_id/locator/quote/sha256）、`unreadable[]` | `audit.py prepare` 扫到可解析素材；无素材时 `paragraphs=[]` 且 `status=failed` |
| `source-index.md` | 必需 | 段落定位 + 原文摘录 | 同 `prepare` |
| `review-template.json` | 必需 | `case_id`、`summary`、`findings`（空）、`checks[]`（六面，初值 `not_checked`） | 同 `prepare` |
| `preparation.json` | 必需 | `case_id`、`status`（`partial`/`failed`）、`stage`、`sources`、`uncertainty`、`change_log` | 同 `prepare` |
| `result.json` | 必需 | 契约字段 + `case_id`/`status`/`summary`/`findings`/`checks`/`sources`/`uncertainty`/`change_log`/`boundary` | `audit.py render` 成功；finding 需通过引文与哈希校验 |
| `validation.json` | 必需 | `passed`、`status`、`errors[]`、`rejected[]`、`missing_facets`、`unfinished_facets`、`accepted_findings` | 同 `render` |
| `review-report.md` | 必需 | 逐条问题、原句、严重度、修订建议、覆盖与待核 | 同 `render` |
| `stat-check.json` | 条件 | `status`（`checked`/`partial`/`failed`）、`rows[]`（`candidates`/`unresolved`）、`invalid_rows` | 运行 `check_statistics.py` 时 |

字段归属：`status`/`uncertainty`/`limits` 给平台；`findings`/`review-report.md` 给作者逐条回复；`validation.json`/`stat-check.json` 给复核人复跑；`rows[].candidates` 只是算术候选，需回到原文确认后方可入 `findings`。

## 已知未对齐

以下字段未经官方样例确认：

1. `case.json` 的真实键名（`case_id`/`caseId`/`id` 已按别名兼容）。
2. `output_contract` 是否还有 `fields`/`required` 之外的包装层。
3. 平台要求的固定文件名（当前 `result.json` + `review-report.md`）。
4. `judgment` 的官方枚举（本包 7 值）。
5. `severity` 三档命名是否与平台一致。
6. `check_statistics` 的输入字段名（`p`/`ci`/`estimate`/`arms`/`scale`）是否与官方统计输出一致。
7. `validation.passed` 是否被平台直接采信（本包按“六面全 checked 且无拒绝项”定义）。

