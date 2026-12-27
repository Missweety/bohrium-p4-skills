# 拒绝码与措辞（systematic-review-evidence）

`prepare` / `assemble` 失败时退出码 1，并在 stdout 给结构化 JSON（`status` + `error`/`errors`）。
下表的码中，`*` 为脚本真实输出的错误原文，其余为自测与复算用的归类码。

| code | 触发条件 | detail 必须包含什么 | 出处 |
|-|-|-|-|
| `empty_corpus`* | 输入目录没有可解析材料 | 目录路径、`sources=0`、`failures>=1`、`stage=evidence_prepared` | `prepare` 退出 1，`status=failed` |
| `protocol_criteria_empty`* | 某条款定义为空 | 违规条款 ID（如 `C1`） | `prepare` error: `protocol criteria need a non-empty definition: C1` |
| `protocol_missing` | 没有 `protocol.json` 或不可解析 | 路径与解析错误 | `prepare` 退出 1 |
| `record_source_unresolved`* | `records[].source_id` 在材料里找不到 | 记录 ID 与原始 source_id | `assemble` errors: `record source unresolved: R9 -> ghost.md` |
| `fulltext_contradiction`* | 题录未 include 却给了全文四态 | 记录 ID | `assemble` errors: `fulltext state contradicts title decision` |
| `duplicate_cycle`* | `duplicate_of` 成环 | 环上的记录 ID | `assemble` errors |
| `quote_locator_mismatch`* | 引文与 `locator` 段落不匹配，或 `sha256` 不符 | 记录/主张 + 期望与实际 | `assemble` errors: `exact quote/locator mismatch`、`quote source hash mismatch` |
| `claim_kind_invalid`* | 主张缺 `kind` 或取值非法 | 主张原文 | `assemble` errors: `claim kind missing/invalid` |
| `empty_synthesis_section`* | 段落没有 `claims` | 段落标题 | `assemble` errors |
| `quality_incomplete`* | 纳入全文但质量评估缺 `domain/judgment/basis` | 记录 ID | `assemble` errors: `incomplete quality appraisal: R1` |
| `gap_without_basis`* | 研究空白没写 `basis_type` 或依据不足 | 空白条目原文 | `assemble` errors: `gap needs explicit scope and basis` |
| `flow_not_closed`* | 计数闭合失败（有记录未判定） | 未判定记录 ID 列表 | `assemble` errors: `screening flow does not close` |
| `out_inside_input`* | `--out` 落在输入目录内 | 两个路径 | `prepare`/`assemble` 退出 1 |

## 措辞要求

- 引用错误原文（含记录 ID、条款 ID），不概括成"参数有误"。
- 空语料时写"只可能产出空证据综述与限制"，不产出占位成稿。
- `partial` 必须列出 `errors` 与 `uncertainty`；不得把未闭合的筛选流程写成已完成综述。
- 不得把 `unretrieved`（未得全文）写成不相关排除。

## 退出码

| 入口 | 退出码 | 含义 |
|-|-|-|
| `synthesis.py prepare` | 0 / 1 | 写出 `sources.json` + `synthesis-template.json` / 失败（`status=failed`） |
| `synthesis.py assemble` | 0 / 1 | 写出 `review.md` 等四件产物（`status` 可能是 `partial`）/ 结构性失败 |
