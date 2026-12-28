# 运行与边界（1.1.0）

prepare产出sources.json、source-index.md、synthesis-template.json。protocol.question与criteria必需；每条criteria须有非空可判定定义（字符串或含definition/text/description的对象），空定义直接失败并报条款ID。records为记录数组，有id与source_id；source_id会归一`./`、反斜杠与目录内绝对路径，原值留在source_id_original，对不上冻结材料的记录在prepare写failure、在assemble报`record source unresolved`。指定记录表优先。每文件一记录只是缺表时的明确降级，不能冒称独立研究数；需要独立研究数时在记录上标study_id。

文本材料按UTF-8、UTF-8 BOM、UTF-16/32、GB18030探测，files[].extraction记录实际编码或提取引擎；PDF先pdftotext后pypdf，失败保留双方原因。仅材料根目录的case.json/task.md/resources.yaml/README.md被跳过并记入skipped，嵌套同名文件按补充材料入库。

synthesis-template.json的题录判定默认pending、fulltext默认not_applicable；只有改为include的记录才填fulltext四态，其余保持not_applicable。assemble产出可读review.md、证据矩阵、flow与结构化结果，并回显冻结问题、case_id、协议版本、条款定义与检索式；现场output_contract仍由执行Agent完整满足，可用`assemble --case /input/case.json`按list/dict/逗号串/properties补齐字段，未映射字段填null并在contract_fields.unmapped列出。

脚本检查协议哈希、源文件当前哈希、定位/逐字引文、筛选唯一去向、排除理由条款、两阶段计数闭合及质量字段，不替代科学语义与方法学判断。失败（坏JSON、缺必需字段、空语料、记录源不存在、输出落在输入目录内）统一退出码1；assemble遇空语料直接拒绝，不产出占位成稿。来源缺失、坏文件、扫描页、未知元数据、未取得全文应逐条记录。

本地SMOKE与example-output是合成输入回归。官方固定原案例与基础Agent同输入对照由组织方提供，未测增益不得填数字。

flow中included_records是纳入题录数，included_reports按纳入实际源哈希去重计，闭合在records层计算。记录带study_id时另给included_studies与study_mapping=record.study_id；映射不全时标incomplete并列入uncertainty，不推算独立研究数。成稿问题始终使用冻结protocol.question，不能用草稿question覆盖。

## 产物清单（谁看哪个字段）

| 产物 | 是否必需 | 关键字段 | 生成条件 |
|-|-|-|-|
| `result.json` | 必需 | `case_id`、`status`、`protocol`、`protocol_sha256`、`screening[]`、`flow`、`evidence_matrix[]`、`sections[]`、`uncertainty[]`、`deliverables[]`、`errors[]` | `assemble` 每次写入；失败时只写 `{status,error}` |
| `review.md` | 必需 | 回显问题/协议版本/条款定义/检索式 + 分段主张 | `assemble` |
| `evidence-matrix.json` | 必需 | 每条主张的 `source_id/locator/quote/sha256` | `assemble` |
| `flow.json` | 必需 | `records_identified/fulltext_requested/included_records/included_reports/closed` | `assemble` |
| `validation.json` | 必需 | `passed`、`errors[]`、`warnings[]` | `assemble` |
| `work/review-sources/sources.json` | 必需（中间件） | `protocol_sha256`、`paragraphs[]`（`source_id/locator/quote/sha256`）、`records[]`、`failures[]` | `prepare` |
| `work/review-sources/synthesis-template.json` | 必需（中间件） | 待填 `decisions[]/sections[]/gaps[]/limitations[]` | `prepare` |

## 以下字段未经官方样例确认

1. `output_contract` 形态与字段名（本包兼容 8 种键名别名，均未在官方样例上验证）。
2. `protocol.json` 的字段名（`criteria` 定义支持字符串或 `definition/text/description` 对象）。
3. `screening[].title_abstract/fulltext` 的四态取值与 `not_applicable` 约定。
4. `evidence[].sha256` 为原始文件的 SHA-256，段落由 locator 和 quote 共同定位。
5. `flow.closed` 的闭合口径（identified = 各终态之和）。
6. `status` 枚举 `success/partial/failed` 是否与平台一致未知。
