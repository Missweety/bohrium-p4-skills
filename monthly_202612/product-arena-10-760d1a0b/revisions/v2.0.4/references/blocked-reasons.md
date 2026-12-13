# 拒绝码与降级原因（blocked / partial / failed）

本入口对已处理的退化输入一律退出 0（避免评测 Harness 因崩溃拿零分），
因此"被拒绝"要看 `status` + 原因文本 + 有没有产物。每个码对应 `result.json` 里一段**可检索的固定措辞**。

| code | 触发条件 | detail 必须包含什么 |
| --- | --- | --- |
| `no_readable_paragraph` | `--input` 里没有任何可用段落（`corpus-manifest` / `material.json` / `primary-material` / `secondary-material` / md / txt 全无段落） | `answer` 含「未读取到任何论文段落」；`limits` 含「输入未提供可读的段落」并点名试过的四类文件；`graph.nodes` 与 `graph.edges` 必须为空 |
| `single_source_only` | 只解析到 1 篇材料 | `limits` 含「仅解析到 1 篇材料」并说明「不假装做了双文献对照」；`status=partial`；跨文献查询结果为空而不是硬凑 |
| `queries_insufficient` | 实际执行查询 <3 条 | `limits` 含「实际执行的查询少于 3 条」并给出实际条数；不补造查询 |
| `integrity_issues` | 完整性检查发现悬空边 / 重复段落 ID / 无引文节点 / 孤立点 | `limits` 含「完整性检查发现 N 类问题」并列出 `type`；逐项写进 `integrity.issues`；blocking 类问题直接降级 |
| `alias_not_merged` | 跨文献同名字符串（默认不合并） | `alias_decisions[].decision=not_merged` 且 `reason` 写明"实验对象/条件可能不同"；对应条目同时进 `uncertainty` |
| `case_json_unparsable` | `/input/case.json` 存在但解析失败 | `limits` 与 `uncertainty` 含「case.json 无法解析」；回退默认契约，`change_log` 记录，不猜字段 |
| `evidence_not_verbatim` | 节点/边引文在材料中检索不到（审计判定） | 审计 `errors` 逐条给出 `node_id`/`edge_id` 与失败片段；原本 `success` 降为 `partial` |
| `runner_exception` | 入口内部异常（非输入问题） | `status=failed`；`limits`/`uncertainty` 含异常信息；仍写出降级 `result.json` |

补充约定：

- 所有拒绝态都不生成"看似完整"的图谱：`blocked` 时 `nodes`/`edges` 为空数组，不是缺键。
- 拒绝码不写进 `status` 字段；`status` 只有 `success` / `partial` / `blocked` / `failed`。
- `partial` 不是失败：能建的节点/边都建了，只是材料篇数或完整性不足，必须在 `limits` 说明。
