# 拒绝码与措辞

本包有三处拒绝落点：

- `clean_pipeline.py`：表为空或读不出时写 `work/draft.json`（`status=blocked`）并退出码 1。
- `kernel.py init`：找不到 `case.json` 时写 `contract.json`（`status=blocked`）并退出码 1。
- `kernel.py check`：交付门禁不通过时逐条打印 ` - <原因>` 并退出码 1。

| code | 触发条件 | detail 必须包含什么 |
|---|---|---|
| `case_json_missing` | `init --case` 找不到文件，且默认路径也没有 | `blocked: case.json not found`；不得猜 case_id |
| `empty_table` | 数据文件 0 字节或完全没有行 | `empty table`；写明文件路径；不生成 `cleaned.csv` 冒充结果 |
| `header_only_table` | 只有表头没有数据行 | 0 行也要照常产出，并在 `metrics` 与报告里写 `rows_in=0`；不判 blocked |
| `unreadable_encoding` | UTF-8 与 GB18030 都解不开 | 逐列标记不可读，报告不猜；替换字符 `�` 要写出来 |
| `key_missing` | 主键列不在表头 | 写出实际表头与请求的主键；退回整行精确去重并记入 `uncertainty` |
| `unit_unknown` | 单位列缺失或无字典依据 | 只做写法归一，不做数值换算；换算需求进 `uncertainty` |
| `value_unparsable` | 数值列存在无法解析的取值 | 保留原字符串并计数（`anomalies` 里写条数），不替换成 0 |
| `contract_field_empty` | `check` 发现契约字段为空/缺失 | 字段名；`anomalies=[]` 视为“无异常”的合法回答 |
| `artifact_missing` | `status=ok` 但五件套或回滚副本不存在 | `required artifact missing: <文件名>` |
| `metrics_checks_missing` | `status=ok` 但没有 `metrics.checks` | 提示缺少报告自检 |
| `metrics_check_failed` | `status=ok` 但某项自检为 false | 逐项列出失败键名（如 `rules_cover_changed_fields`） |
| `limits_required` | `status=partial/blocked` 但 `limits` 为空 | `status=partial requires non-empty limits` |
| `status_invalid` | `status` 不在 `ok/success/partial/blocked/refused` | 实际取值 |
| `case_id_mismatch` | `result.case_id` 与 `contract.case_id` 不同 | 两侧取值 |

## 措辞要求

- 引用脚本原文，不写“数据有问题”。
- blocked 时明确写“未生成 cleaned.csv / dq_report.md”，不要让读者以为产物存在。
- 自检失败要写清是哪个键、差多少（如 `rows 10->9 consistent=False`）。
- 不得改报告数字迁就结论；不一致就修脚本或降为 `partial` 并写 `limits`。

## 退出码

| 退出码 | 含义 |
|---|---|
| 0 | 该步骤完成（`clean_pipeline` 正常、`emit` 已写 result.json、`check` PASS） |
| 1 | `clean_pipeline` 空表/读不出、`init` 找不到 case.json、`check` 门禁不通过 |
