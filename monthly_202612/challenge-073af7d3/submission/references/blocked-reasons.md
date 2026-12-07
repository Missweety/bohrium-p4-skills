# 拒绝码与措辞（research-trend-evidence）

`run_case.py` 在任一环节失败时写"部分结果"并以退出码 1 结束；`result.json.status` 为
`blocked`（索引/契约类）或 `partial`。下表第一列：`*` 为脚本输出原文，其余为归类码。

| code | 触发条件 | detail 必须包含什么 | 出处 |
|-|-|-|-|
| `case_missing`* | `case.json` 不存在或非法 JSON | 缺哪个路径 | `work/contract.json:missing="case.json not found"`，退出 1 |
| `no_readable_materials` | 材料目录不存在或无可读文件 | 中止步骤 `engine.py index` 与退出码 2 | `result.json.limits` 含 `运行中止于 engine.py index` |
| `screening_empty` | 筛选后纳入为 0 | 排除原因统计 | `report.md` 写"无纳入文献"，`status=partial` |
| `contract_field_unmapped` | `output_contract` 里的字段无法从结果映射 | 字段名，且已置 `null` | `result.json.limits` 含 `契约字段 ... 无法从结果映射` |
| `too_few_records_for_trends` | 纳入 <5 篇 | 实际纳入数与"不做新兴/衰退判断" | `result.json.limits` |
| `year_missing` | 题录抽不到年份 | 具体 `source_id` 列表 | `result.json:uncertainty.missing_year` |
| `abstract_missing` | 题录抽不到摘要 | `source_id` 列表 | `result.json:uncertainty.missing_abstract` |
| `fulltext_missing` | 只有题录/摘要 | `source_id` 列表，`evidence_strength=low` | `result.json:uncertainty.missing_fulltext` |
| `duplicate_doi` | 同一 DOI 多版本 | 保留首条的 `source_id` 与其余来源路径 | `screening.duplicates[]` |
| `quote_mismatch` | 引文与源文件不逐字一致 | `source_id` 与引文原文 | `checks.metrics.quotes_verbatim=false` |
| `citations_unresolved` | 报告里的来源编号无法解析 | 编号 | `checks.metrics.citations_resolve=false` |
| `output_not_writable` | `--out` 无法写入 | 路径与 OS 错误 | 进程非 0 退出 |

## 措辞要求

- 中止时必须写：中止步骤、原因原文、已完成的输入处理、未产出的内容（趋势/空白/演化一律写"未产出"）。
- `partial` 必须写 `limits`：缺摘要篇数、纳入数是否足以判断趋势、哪些契约字段无法映射。
- 空白必须区分"作者明说"与"证据稀薄"，不得把检索遗漏写成"领域空白"。
- 不得把 `partial` 写成 `ok`，不得在被阻断时给出任何趋势结论。

## 退出码

| 入口 | 退出码 | 含义 |
|-|-|-|
| `scripts/run_case.py` | 0 | 全链跑完且 `kernel.py check` PASS |
| `scripts/run_case.py` | 1 | 中途停止，已写部分结果 |
| `scripts/engine.py index` | 2 | 无可读材料 |
| `scripts/kernel.py check` | 0 / 1 | PASS / 有 `problems[]` |
