---
name: research-library-organizer
description: >-
  Organize a real research library: inventory real file types, decode text
  (UTF-8/UTF-8-SIG/GB18030), probe PDFs, copy files through a validated plan
  with partial-failure handling, detect byte duplicates, shared DOIs and
  preprint/published/supplementary/correction relations, search metadata and
  body text, and assemble result.json from the case output_contract. Use for
  文献与资料自动分类, 科研资料整理, 文献库盘点, 去重与版本关系, 文件清单与改名,
  批量整理, library classification, literature deduplication, metadata inventory.
version: 2.0.0
---

# Research library organizer (evidence-first)

This skill turns a messy research directory into a verified, searchable library and a
case-shaped `result.json`. It never invents metadata, never deletes source files and never
claims an operation that did not happen on disk.

## 1. When to use it

Use when the task asks to inventory, classify, rename, organize, deduplicate or index a
collection of papers, notes, bibliography exports, PDFs, scans, aliases or administrative
version notes, or to answer questions over that collection with locatable evidence.

Do not use it for literature discovery/search on the web, single-paper deep reading,
translation or writing polish. This skill organizes what is actually on disk.

## 2. Runtime contract

- Inputs: `/input/case.json` and `/input/task.md`. Attached materials may be under `/input`
  or another directory named by the case; read the actual files, never assume content from
  a filename or from these instructions.
- Work area: `/app/work`; final artifacts under `/app/output`.
- Deliverable: `/app/output/result.json` containing `case_id` plus every field of the case
  `output_contract`, with honest `status`, evidence, uncertainty and change records.
- Budget: 64 model requests, 900 s, 16384 tokens per response. Run the pipeline once, then
  improve incrementally; save partial deliverables early.
- Runtime: Python 3 standard library only. `pdftotext` / `pdfinfo` are used when present;
  their absence degrades PDF text extraction but does not crash the pipeline.
- Environment note (Linux vs macOS): paths are normalized to Unicode NFC, so names created
  on either platform resolve consistently.

## 3. Quick start (script paths are absolute because the skill is installed at `/skills/weekly-skill`)

```bash
K=/skills/weekly-skill
S=/input/materials             # set to the directory that actually holds the library;
                               # if the library is directly in /input, do not plan case.json/task.md
W=/app/work
O=/app/output/library

python3 "$K/scripts/library.py" inventory --source "$S" --out "$W/inventory.json"
# read $W/inventory.json, then write $W/plan.json (schema in section 4)
python3 "$K/scripts/library.py" validate-plan --source "$S" --out "$O" --plan "$W/plan.json"
python3 "$K/scripts/library.py" apply --source "$S" --out "$O" --plan "$W/plan.json" --allow-partial
python3 "$K/scripts/library.py" dupes --out "$O"
python3 "$K/scripts/library.py" search --out "$O" --queries-file "$W/queries.txt"
python3 "$K/scripts/library.py" report --out "$O" --case /input/case.json
python3 "$K/scripts/library.py" check --out "$O" --case /input/case.json --result /app/output/result.json --require-relations
```

`report` writes `/app/work/result.json` by default when `--out` is `/app/work/library`;
pass `--result /app/output/result.json` to be explicit. Copy or rerun with the required
path; do not leave the deliverable only inside the work area.

## 4. Writing `plan.json`

```json
{
  "files": [
    {
      "source": "relative/path/in/source/tree",
      "target": "Category/Year/filename.ext",
      "metadata": {
        "title": "exact title or null",
        "authors": ["First Last"],
        "year": 2021,
        "doi": "10.xxxx/yyyy",
        "venue": "exact venue or null",
        "type": "article|preprint|thesis|notes|metadata|admin|supplementary"
      },
      "tags": ["topic", "method"],
      "version_relation": "preprint|published|supplementary|correction|null",
      "evidence": ["file.txt:line 12", "paper.pdf:page 3"],
      "reason": "why this category and name follow from the evidence"
    }
  ],
  "exclude": [
    {"source": "relative/path/to/skip", "reason": "explicit reason this file is out of scope"}
  ]
}
```

`exclude` is optional. Every source file not listed in `files` is reported as
`not_in_plan` (status `partial`); a file listed in `exclude` with a reason is recorded as
`excluded` instead and remains visible in `coverage.excluded`, `skipped.json` and
`result.json` without pretending it was organized.

Rules:

1. Plan every file that needs organizing, including aliases, supplements, bibliography
   exports and administrative records. `apply` records source files that no plan entry
   covers as `not_in_plan` skipped items and reports `coverage`
   (`planned`/`covered`/`unplanned`/`total`); any `unplanned` file makes the run `partial`.
2. `source` must match an inventoried path (NFC); do not plan symlinks as sources — plan the
   real file they point to.
3. `target` is relative, must stay inside the output root, and must be unique. The tool
   refuses `..`, absolute paths, symlinked parents, reserved record names and different
   content already at the target.
4. `evidence` and `reason` are mandatory. Cite a real line (text) or page (PDF). Never
   infer a title, author, year or DOI from a filename alone or from a guess: use
   `null`/`unknown` when the material does not say.
5. Use inventory `hints` only as leads; confirm against the quoted excerpt or the original
   before putting a value in `metadata`.
6. Keep version roles evidence-based: preprint/arXiv, published/peer-reviewed,
   supplementary, correction/erratum, accepted manuscript. Same DOI does not mean same bytes.
7. Prefer stable categories (topic/type/year). Cross-topic files get tags, not duplicates.
8. Never delete, rename or modify source files. This skill only copies.

## 5. Step-by-step

### 5.1 inventory

`inventory` records every entry: type sniffed from magic bytes (PDF, ZIP/OLE, image,
archive, text), extension, size, SHA-256, permissions, readability, text encoding
(UTF-8-SIG → UTF-8 → GB18030 → Big5 → Latin-1 with a confidence flag), PDF facts
(`pdf_status`: `ok`, `not_a_pdf`, `encrypted`, `no_text_layer`, `pdf_error`; page count),
a text excerpt, evidence-located metadata hints, and symlink target details (never followed
outside the source root). Unreadable files stay in the inventory with a reason.

If inventory reports `not_a_pdf`, `encrypted` or `no_text_layer`, record the limitation and
do not treat the bytes as reliable text.

### 5.2 validate-plan

Always run this before `apply`. It reports blocking errors (`source_missing`,
`source_unreadable`, `source_symlink`, `duplicate_target`, `target_conflict`,
`target_invalid`, missing `evidence`/`reason`) and warnings (unplanned files, incomplete
metadata, changed suffix). Exit code 1 means the plan has errors; fix them first.

### 5.3 apply

Strict by default: any plan error aborts before writing anything. With `--allow-partial`,
invalid items are skipped and written to `skipped.json` with codes and reasons while the
rest are copied. Copies are exclusive-create + SHA-256 verified; a target with different
content is never overwritten. Outputs: `index.json`, `inventory.json`, `operations.json`,
`skipped.json`, `tree.json`, and a text cache under `.library-cache/` (internal; ignored by
`check` and not part of the organized library). The source tree is inventoried once per run
and that single result is reused; `operations.json` is accumulated in memory (flushed every
50 entries) and written atomically at the end.

If a previous run was hard-interrupted, a target may exist with a partial hash and no
`operations.json` record. Strict mode reports `interrupted_partial` with a prompt to delete
or rename that file; `--allow-partial` records it as skipped. A leftover target whose hash
matches the source is verified and reused (`created: false`), and an operation record is
added.

`--dry-run` prints the operations without creating files or directories.

### 5.4 dupes

Builds `relations.json` with:

- `byte_identical` groups by full SHA-256 (exact duplicate downloads);
- `same_doi_different_content` groups from explicit DOI strings in text or plan metadata;
- `version_relation` when explicit preprint/published/supplementary/correction markers
  coexist in the same DOI group;
- `alias_links` parsed from files that explicitly declare `Alias "X" -> file`.

Every relation carries evidence locators and a recommendation (`keep`, `archive`,
`keep_as_attachment`, `manual_confirm`) with `auto_delete: false`. The tool never deletes.

### 5.5 search

Searches both plan metadata and extracted body text, returning the file, line or page and a
snippet. `--queries-file` accepts a JSON list/`{"queries": [...]}` or one query per line and
writes `queries.json` with an `answered` flag per question. Phrase search is tried first;
natural-language questions fall back to distinctive terms and report `mode: "terms"` plus
`matched_terms` and `term_coverage`.

Use the case's real questions. Answer from `queries.json`; if `answered` is false, say the
evidence is absent instead of guessing.

### 5.6 report

Reads the case `output_contract` (JSON Schema, dict field map, list of names, list of
`{name,type}` objects, `{fields: [...]}`, bare array, or a JSON string) and writes
`result.json` with `case_id`, `status` and every contract field, plus `files` (with hashes
and metadata), `tree`, `duplicates`, `versions`, `relations`, `changes`, `queries`,
`unanswered`, `coverage`, `skipped` and `uncertainty`. Contract fields that cannot be
filled are `null` and listed in `field_notes`; nothing is fabricated. See
`references/output-contract.md`.

If the `output_contract` is missing or cannot be parsed, the generic schema is emitted,
`status` is downgraded to `partial`, and `uncertainty` says the contract was unavailable.
Unanswered queries are written to `unanswered` (with a reason) and surfaced in
`uncertainty`. `coverage` reports `planned`/`covered`/`unplanned`/`total` plus explicit
exclusions; `permissions` uses the mode bits already captured by `inventory`.

Status: `ok` = indexed files with no skipped/unresolved issues; `partial` = files were
organized but something is skipped, unreadable or unmapped; `blocked` = nothing could be
organized or the index is empty.

### 5.7 check

Verifies index ↔ disk consistency (existence, hash, size, no unindexed files), skipped
reasons, `result.json` presence, `case_id`, allowed status, `queries.json` readability, and
(with `--case`) every contract field. It accepts a list-shaped `case.json` and reports a
malformed helper JSON as a problem instead of crashing. Exit 0 = pass, 1 = problems. Run it before finishing; paste the final
status into your response rather than claiming success.

## 6. Failure handling and degradation

- Missing/unreadable source: default strict run fails without writing; with
  `--allow-partial` it is skipped with a reason and the run continues. Report `partial`.
- Broken PDF: marked `not_a_pdf`; encrypted: `encrypted`; scanned: `no_text_layer`. No text
  is trusted from these files; cite that limitation.
- GBK/GB18030 text is decoded and its actual encoding recorded; `encoding_fallback: true`
  and low confidence are surfaced as uncertainty.
- Filename NFC/NFD differences are normalized before matching; original name is preserved in
  `nfc_normalized`.
- Symlinks are recorded with target, readability and whether the target stays inside the
  root; they are never copied outside the root.
- No `pdftotext`: PDF entries keep `pdf_status: "unavailable"`; search falls back to
  metadata and other files.
- Interrupted copy: exclusive create plus per-operation journal; unverified partial files
  are removed on error. Rerun the same plan to continue; already verified copies are reused.
  A leftover partial file with no operation record is reported as `interrupted_partial`
  (delete or rename it, or rerun with `--allow-partial` to skip it).

## 7. Idempotency and rollback

Rerunning the same plan does not rewrite copies whose hash matches; the index stays
byte-identical and ownership of previously created copies is preserved.

```bash
python3 "$K/scripts/library.py" rollback --out /app/output/library
```

Rollback removes only copies recorded as created by this tool whose hash is unchanged.
Modified copies are preserved and reported as `modified_preserved`; reused pre-existing
files are never removed. After rollback the index is historical, so `check` will report
missing files by design; rerun `apply` to rebuild, or state that the library was rolled back.

## 8. Example (synthetic illustration, not a case result)

Input `demo/` contains `a.txt` ("Title: Example; Author: Li; Year: 2020") and `b.md`
(byte-identical to `a.txt`). Commands:

```bash
python3 "$K/scripts/library.py" inventory --source demo --out work/inventory.json
cat > work/plan.json <<'JSON'
{"files":[
 {"source":"a.txt","target":"Notes/2020/example.txt","metadata":{"title":"Example","authors":["Li"],"year":2020},"tags":["notes"],"evidence":["a.txt:line 1"],"reason":"title/author/year are explicit"},
 {"source":"b.md","target":"Notes/2020/example.md","metadata":{"title":"Example"},"tags":["notes"],"evidence":["b.md:line 1"],"reason":"same content, second copy retained"}
]}
JSON
python3 "$K/scripts/library.py" apply --source demo --out out/library --plan work/plan.json
python3 "$K/scripts/library.py" dupes --out out/library
python3 "$K/scripts/library.py" search --out out/library --query Example
```

Expected (synthetic): two indexed files, one `byte_identical` relation recommending keep
`Notes/2020/example.md` / archive `Notes/2020/example.txt` (the canonical key prefers the
lexically smaller path when both are equal depth), and a search hit at `line 1` in each
file. This is an interface illustration only; it is not an official case output.

## 9. 版本与改动记录

### 2.1.0（本版，均由合成文献库真实复现后修复）

1. `bibliography` / `references` / `catalog` / `collection` / `records` 等字段现在映射到
   新增的 `bibliography` 模型（target/source/title/authors/year/doi/venue/type/sha256/evidence）。
   复现：契约含 `bibliography`(array) 时 result 里该字段为 `null`，`field_notes` 写“未映射”。
2. 检索把 DOI 当作整体标识符（`10.1234/abcd.2020.001` 不再拆成 10/1234/2020/001 后被
   高频词过滤）。复现：问“Which files report DOI 10.1234/abcd.2020.001?”命中 0 个文件。
3. 检索判定改为：DOI 精确命中即命中；否则“2 个以上特征词命中 / 覆盖率 ≥0.3 / 单个
   全库唯一且 ≥4 字符的特征词”三者之一即命中。复现：`preprint`、`XRD` 这类单词问句
   原先 0 命中（4/5 问句答不出），修复后 4/5 命中，缺失的 NMR 仍如实不答。
4. `check --case` 现在默认读取 `out/../result.json`（原先只有显式 `--result` 才校验契约），
   并对契约字段 `null` 分级：`required` → problem，非必填 → warning。
   复现：契约字段为 null 时 `check` 仍返回 `ok=true`。
5. 契约类型兜底：`string` 字段收到结构化数据时序列化为字符串并写 `field_notes`，
   避免类型不符直接失败（不伪造内容，只做类型转换并注明）。

## 10. Limitations

- Text search is lexical, not semantic; phrase and term matching are reported separately.
- PDF extraction depends on `pdftotext`; image-only scans yield `no_text_layer`.
- DOI and version detection only use explicit strings found in text or plan metadata.
- Aliases are parsed only from explicit declarations (`Alias "X" -> file`, `别名 ... -> file`,
  `参见 file`); free-form references are not inferred.
- Large libraries: extracted text is capped per file and in total; truncation is reported in
  `uncertainty`, and relation/search coverage may be reduced.
- `permissions` reports the mode bits captured by `inventory` (path -> mode); ACLs are not read.
- Hidden evaluation cases and platform scores are not observable here; this skill provides
  reproducible tooling and honest artifacts, not a guaranteed score.

## 触发场景

- "把这批文献/资料按项目、年份、类型归档" → 真实复制入库 + `index.json` + `tree.json`。
- "找出重复下载 / 区分预印本与正式版" → `relations.json`（`byte_identical`、DOI 组、版本关系），只标识不删除。
- "按约定重命名并生成清单" → `plan.json` 驱动的 `target` + `index.json` 每项带 `evidence`。
- "这些问题资料里怎么说的" → `search` 返回 `target + locator + snippet`，答不出写 `unanswered`。
- 不触发：联网检索新文献、单篇精读、翻译润色、写作代劳。

## 输入

| 输入 | 必需 | 缺字段时的行为 |
|-|-|-|
| `/input/case.json`（`case_id`、`materials`/`files`、`output_contract`） | 是 | 读不到契约时 `report` 用最小字段集，`status` 降为 `partial`，`field_notes._contract` 说明原因 |
| 材料目录（`--source`） | 是 | 不存在时 `inventory`/`apply` 报错退出，不写任何文件 |
| `plan.json`（`files[]`：`source`/`target`/`metadata`/`tags`/`evidence`/`reason`；可选 `exclude[]`） | 是（`apply` 前） | 缺 `evidence`/`reason` 或 `source` 不存在 → `validate-plan` 列出 `errors[].code`，`apply` 严格模式拒绝写入 |
| `queries.txt` / `--query` | 否 | 不提供则不生成 `queries.json`，`result.json` 无 `queries` 内容 |
| `--allow-partial` | 否 | 不加即严格模式：任何计划错误都不落盘 |

## 输出

| 产物 | 给谁看 | 关键字段 |
|-|-|-|
| `result.json` | 评审 / 下游 | `status`、`files[]`、`tree`、`duplicates[]`、`relations`、`skipped[]`、`queries`、`unanswered[]`、`uncertainty[]`、`field_notes` |
| `library/index.json` | 复核"落库了什么" | `files[].target/source/sha256/metadata/evidence`、`coverage` |
| `library/relations.json` | 复核"重复与版本" | `relations[].type/members/recommendation/auto_delete` |
| `library/operations.json` | 复核"每一步动作" | 每条复制/复用的 `source/target/sha256/created` |
| `library/skipped.json` + `result.json:skipped[]` | 复核"没做什么" | `source`、`reason`、`reason_code` |
| `library/queries.json` | 复核"答案出处" | `hits[].target`、`hits[].locator`、`mode` |

## 一条命令

```bash
python3 scripts/library.py apply --source <材料目录> --out /app/output/library --plan plan.json
```

最小可跑通序列见第 3 节；完整七步见 README。

## 失败态

- `blocked`：没有任何文件能落库，或索引为空/缺失。必须写 `status`、`skipped[]` 原因与尝试过的路径。
- `partial`：有落库但存在未计划文件、不可读文件、未映射契约字段、未答问题、未决冲突。
  必须逐条写 `skipped[]` / `unanswered[]` / `uncertainty[]` / `field_notes`。
- 计划非法：`validate-plan` 退出 1 并给 `errors[].code`（`source_missing`、`duplicate_target`、
  `target_conflict`、`target_invalid`、`evidence_missing`、`reason_missing` …）；`apply` 严格模式
  输出 `plan validation failed`、退出 1、**一个文件都不写**。
- 完整码表与措辞要求见 `references/blocked-reasons.md`。

## 能力边界

- 只复制，不移动/改名/删除源文件；`rollback` 只删本工具创建且未改动的副本。
- 不做语义检索、不做主题聚类；检索是词面匹配，答不出就写 `unanswered`。
- 不从文件名猜标题/作者/年份/DOI；元数据必须有 `evidence`（`file:line` 或 `file:page`）。
- 不判断"哪一版改了什么"；版本关系只按显式标记、DOI 或字节判断。
- 不联网；不导入 Zotero 等外部库；不产出"分类建议清单"充当成果。

## 自检

```bash
python3 examples/selftest.py     # 1 正例 + 2 负例，真实执行七个子命令
python3 eval/metrics.py          # 13 项独立复算，全过退出 0
python3 scripts/pack.py          # zip + sha256 + 文件数/单文件/总量核对
```
