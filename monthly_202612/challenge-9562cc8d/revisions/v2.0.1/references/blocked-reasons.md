# 拒绝码与措辞

本包有三处拒绝落点：

- `chart_plan.py`：无数值测度列、表为空 → 打印 `FAIL: ...` 并退出码 1，不写 `chart_plan.json`。
- `make_figure.py`：计划缺 `chart`、渲染器不可用 → 打印 `FAIL: ...` 并退出码 1。
- `kernel.py check`：门禁不通过 → 逐条打印 ` - <原因>` 并退出码 1。

| code | 触发条件 | detail 必须包含什么 |
|---|---|---|
| `case_json_missing` | `init --case` 与默认路径都找不到 | `blocked: case.json not found` |
| `no_numeric_measure` | 表里没有可用数值列 | `FAIL: no numeric measure column; nothing to plot`；不生成计划 |
| `empty_table` | 数据文件没有数据行 | `FAIL: empty table` |
| `unparsable_numeric` | 数值列全部无法解析 | 写出被排除的取值样例，不按 0 处理 |
| `plan_missing_chart` | `chart_plan.json` 无 `chart` 键 | `FAIL: plan has no usable chart` |
| `renderer_unavailable` | 环境无 matplotlib 且 `renderer=matplotlib` | 写出 `reportlab` 回退或 `FAIL` 原文；不得静默降级 |
| `dpi_too_low` | `metrics.dpi < 300` | 实际 dpi；投稿位图要求 ≥300 |
| `caption_check_failed` | `caption_check` 任一项为 false | 逐项列出 false 的键（如 `has_axis_unit`） |
| `figure_missing` | `figure.png`/`figure.svg` 未生成 | `required artifact missing: figure.png` |
| `artifact_missing` | `status=ok` 但七件套缺失 | 列出全部缺失文件名 |
| `metrics_missing_chart` | `status=ok` 但 `metrics.chart` 为空 | 提示缺图型 |
| `element_map_empty` | `status=ok` 但 `element_map` 为空 | 提示图元无法回溯到数据 |
| `contract_field_empty` | `check` 发现契约字段为空/缺失 | 字段名；空 `anomalies=[]` 视为合法 |
| `limits_required` | `status` 为 `partial/blocked` 但 `limits` 为空 | 实际 status |
| `status_invalid` | `status` 不在允许集合内 | 实际取值 + 允许集合 |

## 措辞要求

- 引用脚本原文，不写“图不好看”。
- 无数值列时必须写“未生成任何图”，不能让读者以为已出图。
- `caption_check` 失败要写清缺哪一项（样本量/误差线定义/轴单位/来源行数/渲染参数）。
- 不得为了过门禁而虚报 dpi 或补一个不存在的 `caption_check`。

## 退出码

| 退出码 | 含义 |
|---|---|
| 0 | `chart_plan`/`make_figure` 成功、`emit` 完成、`check` PASS |
| 1 | 无数值列、空表、计划非法、渲染失败、`check` 门禁不通过、`init` 找不到 case.json |
