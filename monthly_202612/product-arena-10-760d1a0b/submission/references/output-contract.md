# output 契约：产物、字段与生成条件

`result.json` 的字段集合由 `/input/case.json` 的 `output_contract` 决定。运行器支持：

```json
["case_id", "status", "answer", "graph", "queries", "evidence", "limits"]
{"fields": ["case_id", "status", "answer", "graph", "queries", "evidence", "limits"]}
{"required": ["case_id", "status", "answer", "graph", "queries", "evidence", "limits"]}
```

字段名按别名表归一（大小写、连字符、下划线不敏感）：`knowledge_graph`/`nodes_edges` → `graph`；
`nodes`/`entities` → `nodes`；`edges`/`relations`/`triples` → `edges`；
`query_results`/`qa` → `queries`；`aliases`/`merge_decisions` → `alias_decisions`；
`quality_checks`/`consistency` → `integrity`；`citations`/`quotes` → `evidence`；
`limitations` → `limits`。无法识别的字段名用 `structured` 填充，并写
`_contract_field` / `_note`，便于人工发现，而不是留 null。

## 产物表

| 产物 | 是否必需 | 字段 | 生成条件 |
| --- | --- | --- | --- |
| `output/result.json` | 必需 | 契约字段（默认 12 项）：`case_id`、`status`、`answer`、`graph`、`queries`、`alias_decisions`、`integrity`、`evidence`、`sources`、`uncertainty`、`limits`、`change_log`；附加 `metrics`、`conflicts`、`audit`、`contract_check` | 任何输入都写出；`blocked` 时 `graph.nodes` / `graph.edges` 为空 |
| `output/knowledge_graph.json` | 必需 | `docs`、`nodes`、`edges`、`alias_candidates` | 建图完成后写，节点/边数与 `result.json` 一致 |
| `output/nodes.csv` | 必需 | `node_id`、`label`、`type`、`source_id`、`paragraphs`、`quote` | 与 `graph.nodes` 一一对应，行数相等 |
| `output/edges.csv` | 必需 | `edge_id`、`source`、`target`、`predicate`、`source_id`、`paragraph_id`、`quote` | 与 `graph.edges` 一一对应，行数相等 |
| `work/graph.json` | 必需 | 构建中间结构（`nodes`、`edges`、`queries`、`integrity`、`docs`、`alias_candidates`、`warnings`） | 建图后立即写，供审计重载 |
| `work/audit.json` | 必需 | `pass`、`checks[]`、`errors[]` | 独立进程跑 `audit_result.py` 后写；崩溃时写 `pass=false` |
| 额外图可视化/摘要文件 | 非必需 | — | 题面未要求，故未生成 |

`result.json` 的 `status` 只有四个值：`success` / `partial` / `blocked` / `failed`。

## 关键子结构

| 字段 | 类型 | 含义 | 生成条件 |
| --- | --- | --- | --- |
| `graph.nodes[]` | array | `node_id`、`label`、`normalized`、`type`、`source_id`、`paragraphs`、`aliases`、`evidence[]` | 每个实体短语一个节点；`evidence[0]` 必须有 `paragraph_id` 与逐字 `quote` |
| `graph.edges[]` | array | `edge_id`、`source`、`target`、`predicate`、`rule`、`source_id`、`paragraph_id`、`quote` | 同句共现或原文明确关系；端点必须在节点表内 |
| `queries[]` | array | `query_id`、`type`、`query`、`executed`、`result`、`answer`、`evidence`、`no_hit`、`empty_reason`、`limitations` | 4 类查询各一条；空结果写 `no_hit=true` + `empty_reason`，不伪造引文 |
| `alias_decisions[]` | array | `alias_id`、`labels`、`nodes`、`sources`、`decision`、`reason`、`paragraphs` | 跨文献同名字符串各一条，默认 `not_merged` |
| `integrity` | object | `pass`、`issues[]`（`type`、`items`）、`blocking[]`、`totals` | 建图后检查悬空边/重复段落 ID/无引文节点；`totals` 与列表长度一致 |
| `sources[]` | array | `source_id`、`file`、`title`、`paragraph_count`、`paragraph_ids`、`formats`、`doi`、`authors`、`license` | 每篇材料一条；缺 manifest 时用文件名作 `source_id` |
| `metrics` | object | `documents`、`paragraphs`、`nodes`、`edges`、`alias_candidates`、`queries_executed`、`integrity_issues` | 由实际列表统计，必须与 `graph` 长度一致 |

## 状态判定

```
无任何可读段落                              -> blocked（nodes/edges 为空）
节点或查询不足（<3 条查询 / 无节点）        -> partial
只解析到 1 篇材料                            -> partial（limits 写「仅解析到 1 篇材料」）
完整性 pass 且 ≥2 篇、≥3 条查询、审计通过    -> success
运行器内部异常                              -> failed（仍写 result.json）
```

## 以下字段未经官方样例确认

- `graph` 是否为官方容器名：若平台要求顶层 `nodes` / `edges`（扁平），本工具已支持契约直接点名
  `nodes` / `edges` 时返回顶层数组，但未拿到官方 `result.json` 样例核对嵌套层级。
- `status` 的官方枚举（是否用 `ok` 而非 `success`）未确认；映射集中在 `run_case.py` 的判定分支。
- `nodes.csv` / `edges.csv` 的列名与列序是否被平台读取；当前按"人读 + 可复核"设计，未对齐官方模板。
- `queries[].type` 四个值（`degree_ranking`、`cross_source_shared_labels`、`condition_listing`、
  `conflict_check`）是否就是官方要求的四类查询；若题面用别名词表，需在 `graph_build.py` 加映射。
- `alias_decisions[].decision` 是否允许 `merged`（本包默认全 `not_merged`）；合并规则未经官方样例验证。
- 是否存在 `output/` 之外必须写的路径（如 `/app/output/graph.md`）；未确认，故未生成。
- `integrity.issues` 的 `type` 词表（如 `orphan_nodes`）是否为官方口径；本包自行定义并有测试覆盖。
