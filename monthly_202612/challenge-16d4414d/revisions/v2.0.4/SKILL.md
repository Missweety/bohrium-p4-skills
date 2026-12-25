---
name: source-bound-argument-review
description: Review a scientific manuscript's claims, evidence and cross-section reasoning with exact source locations, calibrated findings and actionable revisions.
version: 2.0.4
---
# Source-bound manuscript argument review

## 触发场景 / Trigger scenarios

“这段结论有证据支持吗”“引言的承诺在方法/结果里落实了吗”“这句话是不是外推过头了”——需要对稿件的论断、证据链与跨章节呼应逐条给出原文定位、严重度和可执行修订时使用。不触发：只要文献检索、译文润色、纯统计重算。

## 输入 / Inputs

`/input/case.json`（键名兼容 `case_id`/`caseId`/`id`）、`/input/task.md`、稿件与被引原文/补充材料（`.pdf`/`.docx`/`.txt`/`.md`/`.csv`/`.tsv`/`.json`）。PDF 走 `pdftotext -layout` 按页切分，DOCX 按段落，其余按行。缺字段的行为：无 `output_contract` 时按本包默认字段输出并在 `uncertainty` 注明；某文件无法抽取时 `documents[].status` 记 `pdf_error`/`extraction_error`/`unsupported_visual_or_binary`，**不猜内容**。

## 输出 / Outputs

| 产物 | 给谁看 |
|---|---|
| `evidence.json` | 复核人：每文件 `sha256` + 页/段/行级 `units`，可直接复跑 |
| `review.json` | Agent 填写：`claims`、`findings`、`facet_status`、`unverified`、`uncertainty` |
| `quote-check.json` | 复核人：每条 claim/evidence 引文是否逐字命中定位单元 |
| `review.md` / `result.json` | 作者与平台：按契约字段交付，`review.md` 给作者逐条回复 |

字段与生成条件见 `references/output-contract.md`；拒绝码见 `references/blocked-reasons.md`。

## 一条命令 / One command

```bash
python3 scripts/evidence.py extract --input /input --out /app/work/evidence.json
```

随后 `verify`：

```bash
python3 scripts/evidence.py verify --index /app/work/evidence.json --review /app/output/review.json --out /app/work/quote-check.json
```

## 失败态 / Failure states

- `blocked`/`failed`：输入目录不存在、所有文件都不可读、`sha256` 校验发现素材在抽取后被改写（`source missing, changed or outside root`）、或输出目录落在源目录内（`output inside source refused`）。必须写明哪个文件、哪条异常原文。
- `mismatch`（`quote-check.json`，退出码 1）：引文不在定位单元（`quote absent at specified unit or unit unavailable`）、定位缺 `page/paragraph/line`、引文所在文件未被索引。只有“该单元无可抽取文本（扫描页）+ finding 写了 `unverified_reason`”才记 `accepted_unverified`。
- `ok_with_unverified`：有豁免项，**不等于**全部核验通过，必须在报告里单列。

## 能力边界 / Boundaries

- 只验证“引文是否逐字出现在该定位单元”，不验证语义、因果或统计是否成立。
- 不做文献检索、不做在线核验；被引原文缺失时标 `unverified`，不判为“错误”。
- 不做 OCR 自动识别；扫描页只给视觉核验路线并记录该路线。
- 不重算未报告的统计量，不判定学术不端。

## 自检 / Self-check

```bash
python3 examples/selftest.py   # 1 正例 + 2 负例，打印“N 项断言，M 项失败”
python3 eval/metrics.py        # 独立复算（默认 examples/_out/positive），全过退出码 0
```


Read `/input/case.json`, `/input/task.md`, every actual manuscript and supplied reference/data, plus `environment/resources.yaml`. The workorder and actual `output_contract` determine scope and field types. Work in `/app/work`; put a complete, source-derived report and `result.json` in `/app/output`. Inspect files themselves, not their labels. Do not submit prewritten findings or claim a hidden-case result.

1. Identify primary manuscript, version, supplement, cited full-text documents and figure/table sources. Inventory/extract: `python scripts/evidence.py extract --input /input --out /app/work/evidence.json`. For each PDF page use `pdftotext -layout` if installed; for scanned/missing pages use available OCR or visual page rendering and mark what was actually read. For DOCX the helper extracts paragraph text; open drawings/tables separately when needed. Do not treat file hashes or extraction as semantic reading. Review all actual pages and sections, tracking total/covered/unreadable pages. For long documents use batches and carry forward structured claims; never claim full review after truncation. Inspect actual tables/figures and references when relevant; distinguish inaccessible cited work from contradictory evidence.
2. Build a claim-evidence ledger in `/app/work/claims.json`: each important claim records verbatim quotation, actual file and page/paragraph locator, section, speaker (`author`, `cited_author`, `hypothesis`, `control`, `limitation`), modality, population/intervention/time, associated methods/results and their locators. Build from abstract and introduction through methods, results, discussion, conclusion, tables and supplied sources. Identify each introduction promise and its corresponding method/result; mark unassessed if missing or unreadable. Separate primary analysis, exploratory and hypothetical analyses. Do not conflate patient groups, time points, association with causation, unadjusted and adjusted results, or quotations with author endorsements.
3. For each candidate concern compare the original claim with the strongest *available* supporting and contrary evidence; explicitly test alternative explanations: pre-specified control, stated assumption, cited author's position, subgroup/context, denominator, direction, limitations, statistical uncertainty, and an explicit qualifier elsewhere. If a cited primary text is unavailable, mark citation support `unverified`, not false. Distinguish `confirmed_error` (specific conflicting evidence), `insufficient_support`, `needs_verification`, and `editorial_suggestion`. A lack of observed evidence after incomplete access is not proof of absence. Check six facets when relevant: facts, citation support, methods, statistical reporting, argument chain and academic standards; do not claim statistical recalculation or misconduct determination without actual evidence. Track each facet as checked, no finding, not applicable or unverified.
4. Prioritize by effect on central result and repairability: `high` undermines a central conclusion or key evidence; `medium` materially affects a secondary inference/reproducibility; `low` local or clarifying; `unverified` for uncertain premise. Each issue needs an exact manuscript excerpt and independent evidence location, reasoned warrant, impact and precise proposed sentence or experiment/analysis that would close the gap. Say what the existing data can support; do not invent a statistic or citation. If no actual issue is established, report that honestly. Sort by importance and keep a separate unresolved list.
5. Write `review.json` with `case_id`, `status`, `coverage`, `claims`, `findings`, `facet_status`, `unverified`, `sources` and `uncertainty`; write a human-readable `/app/output/review.md` containing prioritized findings, exact excerpts and concrete revisions, plus coverage and limitations. Each finding has `id`, `type`, `severity`, `claim_quote`, `claim_location` (file + `page` for PDFs or `paragraph` for DOCX / `line` for text), `evidence_quote`, `evidence_location`, `reason`, `unverified_reason` (when applicable), `revision`, and `verification_state`. Supporting and conflicting quotes must be literal. Run `python scripts/evidence.py verify --index /app/work/evidence.json --review /app/output/review.json --out /app/work/quote-check.json` and fix every failure. A finding whose source or locator is genuinely unavailable keeps `verification_state` as `unverified`/`needs_verification`/`pending_verification`/`待复核` with a non-empty `unverified_reason` (or `reason`); the helper then records `accepted_unverified` instead of failing only when the quote is absent or the located page has no extractable text (visual verification route). A supplied quote whose file is not indexed, whose locator lacks a unit, or that is absent from a text-bearing unit still fails. Any other nonzero verify exit means this run failed: do not use a previous quote-check file as current evidence, even if it still exists (for example, an unreadable index prevents safely determining the input boundary). A passing run with accepted-unverified items reports `status: ok_with_unverified`, not a clean `ok`. The helper checks literal presence at locator, not scientific reasoning. For OCR or images verify visually and record that route; don't claim automatic quote verification.
6. Write `/app/output/result.json` with every original output_contract field and original case_id, matching required types. Map actual report/claims/findings and artifact paths to the case's actual fields, not JSON Schema descriptors. Preserve status and uncertainty; an inaccessible source or unreviewed section makes the relevant facet unverified and may require partial. Check all paths and field meanings; the provided helper does not validate arbitrary contract schemas. Give actual results, not only a plan.

See [references/review-checklist.md](references/review-checklist.md) for independent adversarial checks and a synthetic example. Python 3.10+, standard library and optional `pdftotext`; no network required. If input parsing fails, produce a partial result with explicit unreadable paths; never silently substitute guessed facts. Full citation-text checks require access to the cited source; background knowledge alone does not establish what a paper says.


## 2.0.3 复核说明

复核时从原件重新提取文本，核对索引单元与文件指纹。每处引文仅使用一个正整数定位字段。索引与原件不符时先重建索引。文字匹配不能证明推论成立。


## v2.0.4 引文核验

逐字核验时保留完整词和数值。例如原文为 15.2%，仅截取 5.2% 或 15 会被标记为不匹配。遇到范围、连字符或公式时请引用完整上下文。该检查不判断语义或统计有效性。
