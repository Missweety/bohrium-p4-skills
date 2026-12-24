# 拒绝码与措辞（evidence-first-research）

`kernel.py emit` 的 `status` 必须与证据强度一致；`report_audit.py --strict` 与 `quote_check.py`
在失败时退出 1。下表的码分两类：`*` 是脚本真实输出的字段/错误原文，其余是
`examples/selftest.py` 与 `eval/metrics.py` 依证据归类的码。

| code | 触发条件 | detail 必须包含什么 | 出处 |
|-|-|-|-|
| `case_missing` | 工作目录与 `--case` 都找不到 `case.json` | 尝试过的路径；写 `status=blocked` 的 `contract.json` | `kernel.py init` 退出 1，`contract.json.missing` |
| `materials_missing` | `--materials` 不存在或没有可读文件 | 路径与可读文件数 0 | `evidence.json.files_readable=0` |
| `quote_not_verbatim`* | 引文在语料中找不到逐字片段 | 证据 id、声明源、引文原文 | `quote_check.json:verdict=fail` |
| `wrong_source`* | 引文存在但不在声明的源文件里 | 声明源 + 实际命中源 | `quote_check.json:results[].status` |
| `refute_missing_from_conflict_section`* | `stance=refute` 的证据没出现在「冲突与反证」段 | 证据 id 与段落名 | `report_audit.json:errors[]` |
| `conflict_subq_missing`* | 有冲突的子问题在冲突段没有任何证据 | 子问题 id | 同上 |
| `gap_not_reported`* | `not_covered` 的子问题没写进「研究空白」段 | 子问题 id | 同上 |
| `forbidden_phrasing`* | 出现「领域空白 / 尚无研究」等措辞 | 命中措辞原文 | 同上 |
| `overclaim_without_two_sources`* | 「普遍认为 / 一致表明 / 已证实」但锚点背后不足 2 个独立 A/B 来源 | 该句原文与涉及来源 | 同上 |
| `material_count_mismatch`* | 正文「共 N 篇/份」与 `files_readable` 不一致 | 正文 N 与实际值 | 同上 |
| `conclusion_without_anchor`* | 综合结论中 ≥24 字且以句号结尾的断言没有 `[E..]` | 该句原文 | 同上 |
| `unknown_evidence_id`* | 正文出现 `E..` 但证据表里没有 | 该 id | 同上 |
| `unsupported_number`* | 答案里出现材料中没有的数字 | 数字与所在句 | `claims.json:unsupported_numbers[]` |
| `citations_not_in_sources`* | 引用标记不在语料中 | 标记原文 | `claims.json` |
| `answer_too_short`* | `status=ok` 但 `answer` 不足以构成综述 | 实际长度 | `kernel.py check` 输出 |
| `output_not_writable` | `--out` 无法创建 | 路径与 OS 错误 | 进程非 0 退出、无 `result.json` |

## 措辞要求

- 引用原文：`errors[]`、`limits`、`contract.json.missing` 照抄。
- `blocked` 时写"未形成有证据的结论"，并说明缺哪些材料。
- `partial` 时必须写 `limits` 与 `uncertainty`（未覆盖子问题、冲突、材料缺失）。
- 不得把 `not_covered` 写成"领域空白"；不得把 `weak` 写成"已证实"。

## 退出码

| 入口 | 退出码 | 含义 |
|-|-|-|
| `kernel.py init` | 0 / 1 | 读到契约 / 找不到 `case.json`（写 `blocked` 骨架） |
| `kernel.py index` | 0 | 写出 `evidence.json` + `corpus.txt` |
| `evidence_rank.py` | 0 | 写出 `evidence_rank.json`（含 `gaps`/`conflicts`/`verdict`） |
| `quote_check.py` | 0 / 1 | `verdict=pass` / 有失败项 |
| `report_audit.py` | 0 / 1 | 无 error（或非 `--strict`）/ `--strict` 且有 error |
| `kernel.py emit` | 0 | 写出 `result.json`（`missing_contract_fields` 可能非空） |
| `kernel.py check` | 0 / 1 | PASS / 有 `-` 明细 |
