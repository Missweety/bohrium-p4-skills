# 拒绝码与措辞

本包有三处拒绝落点：

- `stat_report.py`：结局列不存在、去重与缺失处理后无可用数值 → 写 `work/stat_report.json`（`status=blocked`）与 `draft.json`，退出码 1。
- `kernel.py init`：找不到 `case.json` → 写 `contract.json`（`status=blocked`），退出码 1。
- `kernel.py check`：交付门禁不通过 → 逐条打印 ` - <原因>`，退出码 1。

| code | 触发条件 | detail 必须包含什么 |
|---|---|---|
| `case_json_missing` | `init --case` 与默认路径都找不到 | `blocked: case.json not found` |
| `value_column_missing` | `--value` 不在表头 | 请求的列名 + 前 12 个实际表头；不生成 `stat_results.csv` |
| `no_usable_values` | 去重与不可解析值排除后没有观测 | 原因原文；`status=blocked` |
| `group_column_missing` | `--group` 不在表头 | 退回单组描述统计并说明未做组间推断（不报错） |
| `unparsable_value` | 部分结局值无法解析为数值 | `anomalies` 写条数与处置（排除，不按 0 处理） |
| `duplicate_rows` | 存在完全重复行 | 写去重条数；按 `--keep-duplicates` 说明保留还是剔除 |
| `missing_group_label` | 分组字段为空 | 单列 `(missing)` 组并保留，写条数 |
| `possible_paired_design` | 某列同一取值出现在多个分组 | 写列名与命中比例；声明配对分析未执行 |
| `zero_variance_group` | 某组取值恒定 | 参数前提不成立，降级非参数并写 `valid=false` |
| `variance_ratio_high` | 方差比 > 4 | 记录比值，改用 Welch 而非 Student t |
| `small_n_group` | 最小一组 n<5 或某组 n<3 | 写 n 与功效限制；n<3 省略误差线式推断 |
| `review_status` | 前提筛查不通过 | `status=review`，`limits` 写清降级原因 |
| `contract_field_empty` | `check` 发现契约字段为空/缺失 | 字段名；`anomalies=[]` 视为合法回答 |
| `artifact_missing` | `status=ok` 但三件套（`stat_results.csv`/`report.md`/`stat_report.json`）缺失 | `required artifact missing: <文件名>` |
| `metrics_missing_test` | `status=ok` 但缺 `metrics.test` | 提示缺检验统计量 |
| `metrics_missing_effect_size` | `status=ok` 但缺 `metrics.effect_size` | 提示缺效应量 |
| `report_numbers_not_traced` | `report_numbers_traced` 不为 true | 提示报告中 n/p/方法/效应量未能回查 |
| `limits_required` | `status` 为 `partial/blocked/review` 但 `limits` 为空 | 实际 status |
| `status_invalid` | `status` 不在允许集合内 | 实际取值 + 允许集合 |

## 措辞要求

- 引用脚本原文，不写“统计方法不当”。
- 不显著只能写“未检出差异 + 区间范围 + 样本量限制”，不得写“无差异/相同/无效”。
- blocked 时明确写“未生成 stat_results.csv / report.md”。
- 门禁失败要逐条列出缺哪个产物、哪个 `metrics` 键不满足。

## 退出码

| 退出码 | 含义 |
|---|---|
| 0 | `stat_report` 完成（`ok`/`review` 均写文件）、`emit` 完成、`check` PASS |
| 1 | `stat_report` 被 blocked、`init` 找不到 case.json、`check` 门禁不通过 |
