# 拒绝码与待确认码

`status=blocked` 时必须带 `reason.code`。下表第一段是拒绝码（整次运行被拒、无产物）；
第二段是待确认码（已产出结果、该格子进 `pending.json`）。

## 1 拒绝码（status=blocked，outputs 为空）

| code | 触发条件 | detail / 附加字段必须包含 |
|-|-|-|
| `case_dir_missing` | 第一个参数不是已存在目录 | 实际传入的路径 |
| `case_json_missing` | 目录下没有 `case.json` | 找过的文件名 |
| `case_json_unparsable` | `case.json` 不是合法 JSON / 编码错误 | JSON 解析错误原文（不抛堆栈） |
| `input_keys_missing` | 缺 `case_id` / `fields` / `rows` 等必需键 | `missing_keys` 逐个写键名，如 `["fields"]` |
| `field_spec_invalid` | `fields[]` 非法：不是对象、缺 `name`/`value_from`、`unit` 解析不了、`range` 不是数字对或下限大于上限、`precision` 越界；`rows[]` 缺 `row_id`/`source_id`；`field_map` 不是对象；`disable_rules` 含未知规则编号 | `invalid_keys` 写出 `fields[i].unit=...` 这类可定位的键路径 |
| `target_column_absent` | `fields[].value_from` / `unit_from` 指定的列在所有行里都不存在 | `missing_keys` 列出 `fields['name'].value_from='列名'` |
| `input_rejected` | 兜底：以上都不匹配 | 实际情况描述 |

## 2 待确认码（status=partial，写在 pending.json.items[].code）

| code | 触发条件 | detail 必须包含 | action 必须写出 |
|-|-|-|-|
| `missing_value` | 值命中缺失标记（`—`、`NA`、`n.r.`、`未报告`…） | 原始字符串 | 回原文补数或确认该指标未报告 |
| `value_not_numeric` | 值列写的是文本/多值，无法解析成单值或区间 | 原文 | 拆列或确认是否数值列 |
| `unit_absent` | 有数值但没有任何单位，而字段声明了目标单位 | 原文 | 回原文补单位 |
| `unit_unresolved` | 单位串无法解析（含空格/符号写法不在表内） | 原始单位串 | 补等价写法或核对排版 |
| `unit_not_convertible` | 温度与非温度混用 | 原单位与目标单位 | 确认单位 |
| `unit_dimension_mismatch` | 两边量纲不同（如 `mg/L` vs `mAh/g`） | 两边量纲与原文 | 确认单位或改目标单位 |
| `unit_conflict_between_columns` | 值内单位与单位列量纲不同 | 两个单位原文 | 确认以哪个为准 |
| `field_column_absent_in_row` | 该行没有该字段对应的列 | 列名 | 确认是抽取遗漏还是文献未报告 |
| `field_map_collision` | 两列映射到同一规范字段且值不同 | 两列名与值 | 改 `field_map` |
| `same_key_different_source` | 同键同值但 `source_id` 不同 | 两行 id 与来源 | 确认是重复实验还是重复录入，不自动合并 |
| `value_conflict` | 同键同字段出现不同值 | 各值及所属行 | 确认是条件差异还是抽错，选定前不进统计 |
| `out_of_range` | 值超出 `fields[].range` | 值+单位+范围 | 回原文核对数量级/小数点 |

## 3 措辞要求

- 引用原文，不概括成"数据有问题"。
- blocked 时明确写"未生成 `clean_table.json` / `changes.jsonl` / `pending.json`"，不让读者误以为有产物。
- 待确认项给可执行下一步，不写"请人工处理"这类空话。
- 不得在 blocked 后用手工补的表顶替，也不得把待确认值写成 0 或均值。

## 4 退出码

| 退出码 | 含义 |
|-|-|
| 0 | `status=success` |
| 1 | `status=partial`（产物已生成，有待确认项） |
| 2 | `status=blocked`（result.json 已写出，产物未生成） |
