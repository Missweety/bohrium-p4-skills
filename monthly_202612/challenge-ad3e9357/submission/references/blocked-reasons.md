# 拒绝码与措辞（专利与技术文献检索）

`scripts/patent_normalize.py` 用退出码 + `families.json.status` + `issues[]` 表达结论：
`0=ok`、`2=issues/empty`、`1=failed`。下表把信号映射成稳定拒绝码，
`examples/selftest.py` 按表核对。

| code | 触发条件 | detail 必须包含什么 |
|-|-|-|
| `no_record_file` | `--input` 下没有 .csv/.tsv/.json/.jsonl | `no .csv/.tsv/.json/.jsonl record file found under <路径>` |
| `invalid_as_of` | `--as-of` 不是 YYYY-MM-DD 或日期不存在 | `--as-of must be YYYY-MM-DD, got '<原值>'` |
| `jurisdiction_missing` | 号码无已知局代码前缀且未给 jurisdiction | 号码原值与行号；该记录标 `jurisdiction_unverified` |
| `number_unparsed` | 号码无法规范化 | 保留原值 + `normalized_valid=false`，不得丢弃 |
| `family_conflict` | 同一优先权连接出多个声明族，或同号记录族号不一致 | 涉及族号与优先权号；不擅自合并/拆分 |
| `family_unknown` | 既无 `family_id` 又无优先权 | 记录标 singleton 并写该问题，不猜同族 |
| `status_missing` | 法律状态为空 | 行号与来源；`status_class` 留空，不填 active |
| `status_stale` | 状态日期早于 `--as-of - max-status-age-days` | 日期原值、阈值、`as_of`；提示"状态可能已变化" |
| `source_secondary` / `source_unknown` | 来源不是官方登记页 | 来源名与定位；证据强度不得标 high |

## 措辞要求

- 引用 `issues.csv` 的 `detail` 原文，不概括成"数据有问题"。
- 明确写出未生成哪些产物（`result.json`、`claims.csv`、`report.md`）。
- 区分"空结果"（`status=empty`，正常但无记录）与"输入不可用"（`status=failed`）。
- 不得把聚合站/转载页写成官方著录项，也不得声称实时法律状态。
