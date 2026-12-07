# 拒绝码与措辞

被拒绝时**必须**留下证据文件，不允许静默退出。本包有两类拒绝落点：

- `prepare`：写 `preparation.json`（`status=failed`）与 `evidence.json` 的 `unreadable`，进程退出码 1。
- `render`：写 `validation.json`（`passed=false`）并把原因放进 `result.uncertainty`；整体 `status=failed` 时退出码 1，其余为 0（拒绝项记在 `validation.rejected`，不会进入 `findings`）。
- `selfcheck`：写 `work/selfcheck.json`（`passed=false`），退出码 1。

| code | 触发条件 | detail 必须包含什么 |
|---|---|---|
| `input_missing` | `--input` 指向的目录不存在或为空 | 实际传入的路径；说明了“没有可读材料” |
| `input_no_readable_material` | 目录内没有任何受支持的素材，或全部解析失败 | 无材料时写 `Scientific review is pending`；有失败时写 `unreadable[].source_id` 与 `reason` |
| `case_json_missing` | 材料目录没有 `case.json` | 写 `case.json missing under input dir; case_id is unknown`；不得猜 case_id |
| `material_unreadable` | PDF 抽取失败、缺 `pdftotext`、DOCX 结构损坏 | `unreadable[]` 里写文件名 + `异常类型: 原文`；不得用摘要替代全文 |
| `evidence_missing` | `render` 找不到 evidence.json 或 JSON 非法 | 异常原文（`FileNotFoundError` / `JSONDecodeError`），并写 `failure.json` |
| `case_id_mismatch` | `review.case_id` 与 `evidence.case_id` 不等 | 两侧取值；不得挑一个“看起来对”的写入结果 |
| `source_changed` | 素材文件被改写、删除或移出目录 | `source changed or disappeared: <source_id>`；要求重新 `prepare` 建索引 |
| `quote_not_in_source` | 证据 `quote` 不是所引段落原文 | finding id + 所引 `source_id/locator`；不得放宽为“大致相同” |
| `evidence_locator_unknown` | `(source_id, locator)` 在 evidence.json 中不存在 | 该键的实际取值与可用键的数量 |
| `evidence_sha_mismatch` | 证据 `sha256` 与索引记录不一致 | 两侧哈希前缀，说明材料版本已变 |
| `evidence_missing_items` | finding 或 checked facet 的 `evidence` 为空 | `no evidence`；不得用“已检查”当证据 |
| `finding_field_missing` | finding 缺 `facet/judgment/severity/basis/action/evidence` | 缺哪个键 |
| `finding_id_invalid` | finding id 缺失或重复 | 重复的那个 id |
| `unknown_facet` | `facet` 不在六个检查面内 | 实际取值 + 允许集合 |
| `unknown_judgment` | `judgment` 不在 7 个允许值内 | 实际取值 + 允许集合 |
| `unknown_severity` | `severity` 不在 `major/minor/informational` | 实际取值 |
| `one_sided_citation_evidence` | `unsupported`/`partial_support`（或 citation_support 的 `supported`）只有一侧来源 | 现有 source_id 列表；要求同时给稿件与被引原文 |
| `unconfirmed_automatic_lead` | `findings` 里残留 `AUTO-CIT-/CIT-/NUM-/SOURCE-META-` 前缀或 `basis` 含“需语义确认” | finding id + “automatic lead was not semantically confirmed” |
| `contract_field_missing` | `result.json` 缺 `case.output_contract` 声明的字段 | 字段名；嵌套写法要展开后逐个核对 |
| `facet_coverage_missing` | 六个检查面有缺项 | 缺的 facet 列表 |
| `no_facet_checked` | 没有任何 facet 状态为 `checked` | 明确“至少一个 facet 需要带证据的 checked” |
| `success_with_unfinished_facet` | `status=success` 但仍有 `not_checked`/`unable_to_determine` | 未完成的 facet 列表；应降为 `partial` |

## 措辞要求

- 引用 `detail` 原文，不概括成“材料有问题”。
- 明确写出**没有生成** `result.json` 的哪些部分，或哪些 finding 被拒，不要让读者以为结论已成立。
- 给出可执行下一步：补 `case.json`、补被引原文全文、重跑 `prepare`、或把候选改写成自有 id 与自有 `basis`。
- `blocked`/`failed` 之后不得用相邻案例的结果顶替，也不得手工补一条近似结论。

## 退出码

| 退出码 | 含义 |
|---|---|
| 0 | `prepare` 产出证据（`partial`）或 `render` 未失败（`success`/`partial`）或 `selfcheck` 通过 |
| 1 | `prepare`/`render` 状态为 `failed`，或 `selfcheck.passed=false` |
