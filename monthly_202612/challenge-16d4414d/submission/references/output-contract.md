# Runtime result

The runtime case and output_contract are authoritative. The agent must read them, fill every original field using the requested type and actual values, validate artifact paths, retain original case_id, status and uncertainty, and distinguish missing sources from negative findings. The helper's review.json is a working format, not a substitute for case-specific contract mapping. Do not add fabricated defaults just to satisfy a schema.

## 产物清单 / Artifact contract

| 产物 | 是否必需 | 字段 | 生成条件 |
|---|---|---|---|
| `evidence.json` | 必需 | `input_root`、`documents[]`（`file`/`sha256`/`status`/`units[]`/`limitations`）、`notice` | `scripts/evidence.py extract` 成功遍历输入目录；单文件失败记 `status`，不中断 |
| `review.json` | 必需（Agent 填写） | `case_id`、`status`、`coverage`、`claims[]`、`findings[]`（`id`/`type`/`severity`/`claim_quote`/`claim_location`/`evidence_quote`/`evidence_location`/`reason`/`revision`/`verification_state`）、`facet_status`、`unverified[]`、`sources[]`、`uncertainty[]` | 读完全部可读单元后由 Agent 写出；不得填预制结论 |
| `quote-check.json` | 必需 | `status`（`ok`/`ok_with_unverified`/`mismatch`）、`checks[]`（`finding`/`kind`/`matched`/`accepted_unverified`/`reason`）、`unverified_accepted`、`notice` | `scripts/evidence.py verify` 跑完；任何不匹配即 `mismatch` |
| `review.md` | 必需 | 按影响排序的 findings、原句、修订句、覆盖与限制 | Agent 依据 `review.json` 写出 |
| `result.json` | 必需 | 运行时 `output_contract` 的全部字段 + 原 `case_id`、`status`、`uncertainty`、`sources` | Agent 映射真实结果；脚本不生成 |
| `failure` 记录 | 条件 | `status=failed`、`reason`/`error` | `verify` 开始前先写占位，异常时保留 |

字段归属：`quote-check.json` 给复核人确认“引文真的在那一段”；`review.json`/`review.md` 给作者逐条回复；`evidence.json` 供第三方独立复跑；`result.json` 给平台。

## 已知未对齐 / Unconfirmed

以下字段未经官方样例确认：

1. `case.json` 的真实键名与嵌套（`case_id`/`caseId`/`id` 仅做兼容）。
2. 平台要求的 `result.json` 固定文件名与字段（本包不给脚本生成，由 Agent 按契约映射）。
3. `findings[].type` 的官方枚举（本包用 `confirmed_error`/`insufficient_support`/`needs_verification`/`editorial_suggestion`）。
4. `severity` 的官方分档（本包用 `high`/`medium`/`low`/`unverified`）。
5. `verification_state` 的官方取值（本包接受 `unverified`/`needs_verification`/`pending_verification`/`待复核` 作为豁免前提）。
6. `quote-check.json` 是否被平台采信为交付证据。
7. `coverage` 的统计口径（本包按 `pages_total`/`covered` 计数，平台口径未知）。
