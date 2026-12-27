# output 契约：产物、字段与生成条件（writing / LaTeX）

case.json 若提供 `output_contract`，**以题面为准**；本文件只做补全与推荐字段。
支持 `["main.tex","lint"]`、`{"fields":[...]}`、`{"artifact_path":"string", ...}` 三种写法，
`emit`/`check` 统一归一化为字段名列表（`{fields:[...]}` 不会再被当成一个名为 `fields` 的键）。

## 产物表

| 产物 | 是否必需 | 字段 | 生成条件 |
| --- | --- | --- | --- |
| `output/result.json` | 必需 | 默认字段：`case_id`、`status`、`artifact_path`、`artifact_format`、`source_map`、`changes`、`uncertainty`、`limits`、`compile_record`、`lint` | `emit` 写出；契约字段缺一个就退 1 |
| `output/main.tex` | 必需 | 可编辑 LaTeX 源码（`\documentclass` 到 `\end{document}` 完整） | 由 `draft.artifacts` 落盘；必须与 `artifact_path` 同名 |
| `output/refs.bib` | 条件必需 | 参考文献条目 | 正文用 `\bibliography`/`\addbibresource` 时必须提供 |
| `output/figures/` | 条件必需 | 正文实际引用的图 | 只用正文真正 `\includegraphics` 到的文件 |
| `output/BUILD_REPORT.md` | 推荐 | 引擎、命令、轮次、错误与修复记录 | 每次构建后写；无引擎时写 `engine_unavailable` |
| `output/build/main.log` | 条件必需 | 引擎真实日志 | 仅在真的跑过引擎时提供 |
| `output/*.pdf` | 条件必需 | 编译产物 | 仅当 `compile_record.compiled=true`；文件名与 `compile_record.pdf` 一致 |
| `work/contract.json` | 必需 | `case_id`、`contract`、`task`、`raw_keys`、`contract_source` | `init` 写出；缺 case.json 时 `status=blocked` |
| `work/evidence.json` + `work/corpus.txt` | 必需 | 文件清单（`path`/`bytes`/`chars`/`readable`/`sha1`）与统一语料 | `index` 写出 |
| `work/lint.json` | 必需 | `verdict`（pass/review/fail/blocked）、`errors`、`warnings`、`main`、`stats` | `tex_lint.py` 写出；有 error 时退 1 |
| `work/build.json` | 必需 | `engine`、`available`、`compiled`、`passes`、`pdf`、`errors`、`verdict` | `build_tex.py` 写出；无引擎时 `verdict=blocked` 且退 1 |
| `work/claims.json` | 必需 | `verdict`、`unsupported_numbers`、`citations_not_in_sources` | `verify` 写出 |
| `work/draft.json` | 必需（中间产物） | `status`、`fields`、`source_map`、`changes`、`uncertainty`、`artifacts` | 交付阶段手写/生成；`emit` 读它 |

## `compile_record.compiled` 的判定

只有 `build_tex.py` 实际产出 PDF 且最后一轮 `returncode == 0` 才可写 `true`；
无引擎（`engine_unavailable`）、缺类文件、超时、错误未解决 → `false`，且 `status` 不得为 `ok`。
`check` 会拦：`compiled=true` 必须有 PDF 落盘、`passes>=1`、`errors_unresolved==0`；
`status=ok` 必须有 `compiled=true`。

## 状态判定

```
case.json 缺失/非法        -> init 退出 1，contract.json status=blocked
tex_lint 有 error          -> lint.verdict=fail，退出 1
无引擎/编译失败            -> build.json compiled=false，退出 1，status 不得为 ok
契约字段产不出              -> emit 退出 1，check 报 contract field empty/missing
编译成功且 lint 无 error    -> status=ok（同时要求 check PASS）
```

## 以下字段未经官方样例确认

- `status` 的官方枚举：本包输出 `ok`/`partial`/`blocked`/`refused`，若平台用 `success` 需改映射。
- `artifact_path` 是否应指向 `.tex` 还是编译后的 `.pdf`：本包按"可编辑源码"处理，未拿到官方样例。
- `compile_record` 的键名（`engine`/`passes`/`compiled`/`pdf`/`errors_unresolved`）是否为官方口径。
- `lint` 是否应作为顶层字段，还是并入 `self_check`；当前按题面契约直接放顶层。
- `source_map.locator` 的定位格式（`line N` / `row` / `p.`）是否被平台解析。
- `BUILD_REPORT.md` 与 `build/main.log` 是否被平台收集；本包按"有则提供"处理，不强制。
- `refused` 状态的实际使用口径未确认，本包仅在枚举中预留。
