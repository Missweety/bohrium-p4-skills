# output 契约：产物、字段与生成条件（writing）

case.json 若提供 `output_contract`，以题面为准；本文件只做补全与归一化。
`output_contract` 支持三种写法：`["paper","source_map"]`、`{"fields": [...]}`、`{"paper": "string", ...}`，
`emit`/`check` 都归一化为字段名列表；字段名是 `paper`/`report`/`text` 等别名时自动填入
`manuscript.md` 全文，`source_map` 别名填事实映射。

## 产物表

| 产物 | 是否必需 | 字段 | 生成条件 |
| --- | --- | --- | --- |
| `output/result.json` | 必需 | 默认字段：`case_id`、`status`、`artifact_path`、`source_map`、`changes`、`uncertainty`、`limits`、`audit`、`self_check`；附加 `title`、`references`、`figures`、`sources`、`conflicts` | `emit` 写出；契约字段缺一个就补 `null` 并降为 `partial` |
| `output/manuscript.md` | 必需 | 标题、章节正文、图注（`Figure N.`）、参考文献节、数据可得性声明 | `build` 渲染；缺 `work/manuscript.md` 时由 `sections` 现场渲染兜底 |
| `output/source_map.json` | 必需 | 新稿使用 `[{evidence_schema_version:2, claim, value, unit, source_path, locator, subject, metric, group?, timepoint?, condition?, fact_key?, study_id?, report_id?, conflict_group?}]`；旧五字段格式仅作兼容 | 跟随 draft；draft 无 `source_map` 时从 `work/source_map.json` 复制 |
| `output/audit.json` | 必需 | `verdict`（pass/review/fail）、`problems`、`warnings`、`conflicts`、`numbers_unbound`、`citations_unresolved`、`declarations_missing` | `section_audit.py` 跑完即有；未跑时 `self_check.audit_verdict=not_run` |
| `output/claims.json` | 必需 | `verdict`、`unsupported_numbers`、`citations_not_in_sources` | `verify` 跑完即有 |
| `work/contract.json` | 必需 | `case_id`、`contract_fields`、`task`、`materials`、`case_dir`、`status`/`missing` | `init` 写出；缺 case.json 时 `status=blocked` |
| `work/evidence.json` + `work/corpus.txt` | 必需 | 文件清单（`path`/`bytes`/`chars`/`readable`/`sha1`）与统一语料文本 | `index` 写出；零文件时 `status=blocked` 并退出 1 |
| `work/draft.json` | 必需（中间产物） | `sections`、`figures`、`tables`、`references`、`source_map`、`declarations`、`uncertainty`、`limits`、`fields` | 写作阶段产出；`build` 与 `emit` 都读它 |
| `work/manuscript.md` | 必需（中间产物） | 与 `output/manuscript.md` 同内容 | `build` 写出，供 `verify`/`section_audit` 读取 |
| `work/audit.json` | 必需（中间产物） | 同 `output/audit.json` | `section_audit` 写出，`emit` 复制到 `output/` |
| `work/claims.json` | 必需（中间产物） | 同 `output/claims.json` | `verify` 写出，`emit` 复制到 `output/` |
| `output/todo.md` | 非必需 | 待人工确认清单 | 仅当 `work/todo.md` 存在时复制 |

## 状态判定

```
case.json 缺失/非法            -> init 退出 1，contract.json status=blocked
零材料可索引                    -> index 退出 1，evidence.json status=blocked
审计 fail（证据造假）           -> emit 把 status 降为 partial，limits 写 audit failed
契约字段产不出                  -> 该字段补 null，status=partial，emit 退出 1
审计 pass 且契约字段齐全        -> status=ok，emit/check 退出 0
```

## 以下字段未经官方样例确认

- `status` 的官方枚举：本包输出 `ok`/`partial`/`blocked`/`refused`，若平台用 `success` 需改映射
  （`STATUSES` 已同时接受 `success`）。
- `artifact_path` 是否就是官方要求的字段名；已用别名表兼容 `paper`/`report`/`text`/`manuscript`，
  但未拿到官方 `result.json` 样例核对。
- `source_map` 的键名（`claim`/`value`/`source_path`/`locator`）是否为官方口径；
  `sources` 与 `source_map` 是否允许同时存在未确认。
- `figures`/`tables` 之外是否还要求 `summary`/`keywords` 等字段：题面未给，故未生成。
- `todo.md` 是否被平台收集：本包按"存在才复制"处理。
- `refused` 状态何时使用：本包只在明确拒写时预留，实际未触发，缺少官方判定口径。
