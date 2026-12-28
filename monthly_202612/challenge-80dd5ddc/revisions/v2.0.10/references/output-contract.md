# 默认输出契约（reading 契约 + 知识库问答附加字段）

`case.json` 若提供 `output_contract`，**以题面为准**：其中每个字段都必须出现在 `result.json` 顶层，
缺失视为未完成。本文件只做补全。

## 顶层字段

| 字段 | 类型 | 必填 | 说明 |
|-|-|-|-|
| case_id | string | 是 | 原样回填输入案例标识 |
| status | enum | 是 | ok / partial / blocked / refused |
| answer | string | 是 | 主答案（题面语言）；含 not covered 声明 |
| structured | object | 是 | 见下表 |
| evidence | array | 是 | 新任务使用 `[{evidence_schema_version:2, claim, source_path, version, locator, quote, stance, kind, basis, subject, metric, group?, timepoint?, condition?, fact_key?, study_id?, report_id?, conflict_group?}]` |
| uncertainty | array | 是 | 不可读、冲突、版本不明、推断依据等；无则空数组 |
| limits | string | 否 | partial 时说明缺哪些 facet/文件/版本 |

## structured 建议字段

| 字段 | 内容 |
|-|-|
| `citations` | `[{claim_id, source_path, version, locator, quote}]`，与 `evidence` 同源 |
| `not_covered` | `[{question_part, queries[], files_searched, missing}]` |
| `library` | `{files, readable, unreadable[], duplicate_groups, variant_groups, latest[]}` |
| `conflicts` | `[{group, claims[], locations[], difference}]` |
| `answer_scope` | `{covered_facets[], uncovered_facets[]}` |
| `artifacts` | 实际落盘文件名列表 |

## 落盘产物

`answer.md`、`evidence.csv`、`files.csv`、`versions.json`、`quote_check.json`、`search_log.json`
（中间件另放 `/app/work`，不进入产物目录也可，但必须在 `limits` 或 `artifacts` 中说明位置）。

## status 取值

- `ok`：问题各部分均有依据，或已用检索记录明确声明 not covered。
- `partial`：部分 facet 无覆盖、部分文件不可读，或预算内未完成。
- `blocked`：材料缺失/全部不可读，无法形成答案。
- `refused`：请求超出给定材料范围（如要求联网或外部文献）。

## 产物清单（谁看哪个字段）

| 产物 | 是否必需 | 关键字段 | 生成条件 |
|-|-|-|-|
| `result.json` | 必需 | `case_id`、`status`、`answer`、`evidence[]`（`claim_id/source_path/version/locator/quote`）、`uncertainty[]`、`limits` | `kernel.py emit`；契约字段来自 `draft.fields`，`limits` 取自 `draft` 顶层 |
| `answer.md` | 必需（人读） | 每条论断内联 `[D03 · v2 · L42-46]` | Agent 依据命中写，脚本不生成 |
| `evidence.csv` | 建议 | `id,claim,source_path,version,locator,quote,stance,kind,basis` | Agent 写 |
| `quote_check.json` | 必需（机检） | `verdict`、`results[].status`、`support_issues`、`locator_ok`、`conflicts`、`non_independent_reports` | `quote_check.py`；`emit` 强制读取，非 pass 降为 partial |
| `claims.json` | 必需（机检） | `unsupported_numbers[]`、`citations_not_in_sources[]` | `kernel.py verify` |
| `corpus.txt` + `evidence.json` | 必需（证据） | 文件台账（路径/字节/sha1/可读）与语料正文 | `kernel.py index` |
| `kb/chunks.json` | 必需（证据） | 段落 `file + L起-止 + snippet` | `kb_map.py` |
| `kb/versions.json` | 必需（证据） | `exact_duplicates[]`、`variant_groups[]`（`latest`/`superseded`/`basis`） | `kb_map.py` |
| `kb/hits_*.json` | 按检索式 | `hits[].file/locator/snippet/cite` | `kb_search.py` |
| `search_log.json` | 必需（缺证声明依据） | 每个 facet 的检索式、命中数、`empty` | Agent 汇总 |

## 以下字段未经官方样例确认

1. `output_contract` 的真实形态与字段名；本包只按别名表兼容 `case_id/question/materials/output_contract`。
2. `status` 枚举 `ok/partial/blocked/refused` 与平台是否一致。
3. `emit` 的取数规则（`draft.fields` 优先、`draft` 顶层兜底、`limits` 只读顶层）为本包实现细节。
4. `evidence[]` 的字段名（`claim_id` vs `claim`、`locator` 粒度）未与官方样例对齐。
5. `quote_check` 的 `locator_ok` 口径（按 corpus 分块声明的行号区间比对）为自定规则。
6. `not_covered` / `citations` / `library` 等附加字段是否被平台读取未知。
