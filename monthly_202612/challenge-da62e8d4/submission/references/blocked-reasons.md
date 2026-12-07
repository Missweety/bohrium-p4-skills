# 拒绝码与降级原因（blocked / partial / failed）

每个码对应 `result.json` 里一段**可检索的固定措辞**（写在 `answer`、`limits` 或 `uncertainty`）。
自测用这些措辞断言"被拒绝"，而不是只看退出码——本入口在任何退化输入下都返回 0，
真正的拒绝信号是 `status` + 原因文本 + 没有生成判定。

| code | 触发条件 | detail 必须包含什么 |
| --- | --- | --- |
| `no_readable_material` | `--input` 目录里没有任何可读文本材料（0 个文件，或全部空/二进制不可解） | `answer` 含「未能读取任何论文材料」与可读文件数；`limits` 含「没有可读的论文材料」并给出 `materials`/`paragraphs` 计数；`reproduction.claims` 必须为空 |
| `no_checkable_claim` | 材料可读，但没有任何句子含 t/df、z、前后值或结果线索词 | `limits` 含「未定位到可判定的结果陈述」；`claims` 为空；不得用摘要句硬凑判定 |
| `dependency_missing` | 数据/环境/参数/命令/代码 五类依赖中有任一在材料里找不到原文依据 | `limits` 含「材料缺少以下复现依赖：」并逐项列出缺的类别（如 `code`）；相关 claim 只能标 `partially_reproduced` / `not_reproducible` |
| `recomputation_conflict` | 复算值与原文报告值之差超出报告精度容差 | `limits` 含「条复算与原文报告不一致」；冲突项进 `reproduction.conflicts` 且带 `test`/`computed_*`/`reported_*`/`tolerance`；不改原文数字 |
| `not_checkable_claim` | 句子给出了结果但缺 df/p/数值（或只给前后值未给变化幅度） | 该 check 的 `verdict=not_checkable` 且带 `reason`；claim 标 `not_checkable`；`limits` 含「条陈述缺少 df/p/数据」 |
| `case_json_unparsable` | `/input/case.json` 存在但 JSON 解析失败 | `limits` 与 `uncertainty` 含「case.json 无法解析」；回退默认契约并在 `change_log` 记录，不猜测字段内容 |
| `audit_errors` | 独立进程 `audit_result.py` 报出问题（复算不符、引文抖动、契约缺字段） | 原本 `success` 降为 `partial`；`limits` 含「独立复核发现 N 项问题」；`audit.errors` 逐条可定位 |
| `runner_exception` | 入口内部异常（非输入问题） | `status=failed`；`limits` 与 `uncertainty` 含异常信息；仍写出降级 `result.json`，不让评测拿到空文件 |

补充约定：

- 所有拒绝态都**不生成** `reproduction_report.md` 之外的"结论性"内容；报告里只写计划抽取结果与缺什么。
- 拒绝码不写进 `status` 字段（`status` 只有 `success` / `partial` / `blocked` / `failed` 四个值）。
- `partial` 不等于失败：它表示"能算的都算了，但依赖不全"，必须在 `limits` 说明缺什么。
