# 运行接口与适用范围

prepare 输入为实际材料目录，输出 evidence.json、source-index.md、review-template.json、preparation.json。
原文件路径和 SHA-256 与物理页/段绑定。纯文本的页仅为文本容器页，引用时优先使用行/段标识并说明文本来源。
PDF 每页换页符产生物理页定位，表格、公式和 OCR 需视觉核验。DOCX 读段落，不承诺保留版式。
review-template.json 的 `findings` 恒为空数组；机器线索在独立的 `candidates` 数组中，带“需语义确认”前缀，不能直接当作结论。

render 接受 evidence.json 与 Agent 读原文后填写的 reviewed.json，可选 `--case /input/case.json`，输出审查报告、result.json 和 validation.json。缺字段、错源、改稿哈希、重复编号、未知类型、未确认候选都会记录。运行时 `output_contract` 中脚本原生未映射的字段会以 `null` 保留并记入 `uncertainty`，交付前需补全。不得将模板未查项改成已查且省略证据。已查可以无问题。
缺材料时提交诚实 partial/failed 和具体原因。外部资源先按清单解析，再显式放入实际材料目录，记录其原始来源。
当前 case 的 output_contract 优先，Agent 应读取 schema 的全部字段与类型，针对实际任务完成最终 JSON。
机器核验通过只支持原文绑定与结构通过，语义、因果、统计适用条件由 Agent 核实。

`selfcheck` 子命令（`--result /app/output/result.json --case /input/case.json --evidence /app/work/audit/evidence.json --out /app/work`）在交付前检查：运行时 `output_contract` 的字段是否齐全（支持字典、`fields`、`required` 与列表写法）、finding 引文是否仍逐字存在于所引段落、六个 facet 是否有覆盖记录、是否至少有一个 facet 真为 `checked`、是否残留未确认的自动候选。不通过时退出码 1，并在 `selfcheck.json` 列出原因；通过不代表语义正确。

## 产物清单（脚本原生）

| 产物 | 是否必需 | 字段 | 生成条件 |
|---|---|---|---|
| `evidence.json` | 必需 | `case_id`、`sources[]`（source_id/path/sha256/paragraphs）、`paragraphs[]`（source_id/locator/quote/sha256）、`unreadable[]` | `prepare` 扫描到至少一个可解析素材；无素材时 `paragraphs=[]` 且 `status=failed` |
| `source-index.md` | 必需 | 段落定位 + 原文摘录 | 同 `prepare`，便于人工核对候选 |
| `review-template.json` | 必需 | `case_id`、`summary`、`findings`（恒空）、`candidates[]`、`checks[]`（六 facet，初值 `not_checked`） | `prepare` 完成即写出 |
| `preparation.json` | 必需 | `case_id`、`status`（`partial`/`failed`）、`stage`、`sources`、`candidates`、`uncertainty`、`change_log` | 同 `prepare` |
| `result.json` | 必需 | 契约字段 + `case_id`/`status`/`summary`/`findings`/`checks`/`sources`/`uncertainty`/`change_log`/`boundary` | `render` 执行成功；每个 finding 通过源绑定校验才进入 `findings` |
| `validation.json` | 必需 | `passed`、`errors`、`rejected[]`、`missing_facets`、`accepted_findings` | 同 `render`，拒绝项只记在这里 |
| `review-report.md` | 必需 | 逐条问题、位置、严重度、修订建议、覆盖与待核 | 同 `render` |
| `selfcheck.json` | 必需 | `passed`、`errors`、`warnings`、`missing_facets`、`findings`、`checks` | `selfcheck` 子命令 |
| `failure.json` | 条件 | `status=failed`、`error`、`uncertainty`、`change_log` | 任何子命令抛异常时 |

字段归属：`status`/`uncertainty`/`limits` 给平台看运行状态；`findings`/`review-report.md` 给作者逐条回复；`evidence.json`/`validation.json` 给复核人独立重跑；`candidates` 只给 Agent 做定位提示。

## 已知未对齐

以下字段未经官方样例确认：

1. `case.json` 的真实键名（`case_id` / `caseId` / `id` 均在别名表内，实际用哪个未确认）。
2. 运行时 `output_contract` 的嵌套写法（裸列表 / `{"fields":[]}` / `{"required":[]}` 已兼容，是否还有别的包装层未确认）。
3. 平台是否要求固定文件名（当前为 `result.json` + `review-report.md`，题面只说“指定文件名”）。
4. `findings[].judgment` 的官方枚举（本包用 7 值，平台是否同名未确认）。
5. `severity` 的三档命名（`major/minor/informational`）是否与平台一致。
6. 官方是否要求给出 `page` 一级定位而非 `p.N/para.M`。

