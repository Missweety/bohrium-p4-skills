# 默认输出契约（reading 契约 + 深度研究附加字段）

`case.json` 若提供 `output_contract`，**以题面为准**：其中每个字段都必须出现在 `result.json` 顶层，
缺失视为未完成。本文件只做补全。

## 顶层字段

| 字段 | 类型 | 必填 | 说明 |
|-|-|-|-|
| case_id | string | 是 | 原样回填输入案例标识 |
| status | enum | 是 | ok / partial / blocked / refused |
| answer | string | 是 | 综述主文（题面语言），每条结论带证据 id |
| structured | object | 是 | 见下表 |
| evidence | array | 是 | `[{claim, source_path, locator, quote, grade, stance}]` |
| uncertainty | array | 是 | 冲突、单一来源、不可读材料、年份缺失等 |
| limits | string | 否 | partial 时说明未完成子问题与材料限制 |

## structured 建议字段

| 字段 | 内容 |
|-|-|
| `decomposition` | `[{id, text, facet, depends_on, search_terms[], stop_condition}]` |
| `search_log` | `[{subq, query, tool, scope, hits, empty, decision}]` |
| `evidence_matrix` | `[{id, subq, source_path, locator, quote, grade, directness, stance, year}]` |
| `coverage` | `[{subq, verdict, evidence_count, distinct_sources, single_source}]` |
| `conflicts` | `[{subq, sources[], difference}]` |
| `counter_evidence` | 反证证据 id 与定位 |
| `gaps` | `[{subq, basis, missing}]` |
| `verification_todo` | `[{item, needs, would_upgrade, blocks}]` |
| `source_inventory` | `{files_total, files_readable, files_unreadable[]}` |
| `artifacts` | 实际落盘文件名列表 |

## 落盘产物

`research_report.md`、`evidence_matrix.csv`、`plan.json`、`search_log.json`、`evidence_rank.json`、
`quote_check.json`（中间件放 `/app/work`）。

## status 取值

- `ok`：全部子问题 covered，或无覆盖已用检索记录明确声明。
- `partial`：部分子问题 weak/not_covered、材料不可读，或预算内未完成。
- `blocked`：材料缺失/不可读，无法形成任何有证据的结论。
- `refused`：请求需要联网或材料外文献，超出执行期能力。

## 产物清单（谁看哪个字段）

| 产物 | 是否必需 | 关键字段 | 生成条件 |
|-|-|-|-|
| `result.json` | 必需 | `case_id`、`status`、`answer`、`evidence[]`（`claim_id/source_path/locator/quote`）、`uncertainty[]`、`limits` | `kernel.py emit`；`limits` 取自 `draft` 顶层 |
| `work/report.md` | 必需 | 八段固定标题 + 结论段每句 `[E..]` | Agent 依据证据表写 |
| `work/evidence_table.json` | 必需（中间件） | `subquestions[]`、`evidence[]`（`id/subq/claim/source_path/locator/quote/source_type/directness/design/stance/year`） | Agent 写 |
| `work/evidence_rank.json` | 必需（证据） | `ranked[].grade`、`coverage[]`、`conflicts[]`、`gaps[]`、`single_source_subqs[]` | `evidence_rank.py` |
| `work/quote_check.json` | 必需（机检） | `verdict`、`results[].status`（`pass/not_verbatim/wrong_source`） | `quote_check.py` |
| `work/report_audit.json` | 必需（机检） | `verdict`、`sections_found`、`errors[]`、`warnings[]` | `report_audit.py` |
| `work/claims.json` | 必需（机检） | `unsupported_numbers[]`、`citations_not_in_sources[]` | `kernel.py verify` |
| `work/corpus.txt` + `work/evidence.json` | 必需（证据） | 分块语料与文件台账 | `kernel.py index` |

## 以下字段未经官方样例确认

1. `output_contract` 形态与字段名（本包只兼容别名表里的键）。
2. `evidence_table.json` 的字段名（`source_type/directness/design/stance/subq`）为本包自定。
3. 分级字母 `A/B/C/X/D` 的含义与升降级规则为本包自定。
4. `report_audit` 的八段判定依赖标题正则，标题换成同义说法可能误判。
5. `kernel.py check` 对 `answer` 长度的阈值（综述体最低字数）为本包经验值。
6. `status` 枚举 `ok/partial/blocked/refused` 是否与平台一致未知。
