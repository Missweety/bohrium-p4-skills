# 拒绝码与必须写明的理由

`status`：`ok` = 参数在域内、成本可复算、校验全过；`partial` = 缺参数域/成本信息或有冲突项；
`blocked` = 缺 `case.json` 或没有可用材料。

入口 `run_case.py` 按约定**恒退出 0**，所以"被拒绝"的证据是 `result.json` 的
`status` / `summary` / `limits` / `validation`，不是退出码。每条拒绝都必须写明
**缺哪个参数、哪份材料、哪一行、差多少**；只写"建议核实"不算完成。

| code | 触发条件 | detail 必须包含什么 |
|-|-|-|
| `case_json_missing` | `--case`、`./case.json`、`/input/case.json` 都找不到 | `status=blocked`、`summary="case.json 缺失或不可读"`、`parameter_plan=[]` |
| `case_json_invalid` | `case.json` 不是合法 JSON 或顶层不是对象 | 路径 + 解析错误；不得按空契约给建议 |
| `no_readable_materials` | 材料目录只有 `case.json`/`task.md`，或没有可读文本 | `summary="材料目录为空或不可读"`，`limits` 写目录与已发现文件数 |
| `unreadable_file` | 单文件读不出文本（扫描 PDF、二进制、加密 docx） | 文件名 + 字节数 + 失败原因；相关参数按 `missing` 处理并进 `limits` |
| `domain_missing` | 材料里没抽到任何参数域 | `status=partial`；`limits` 与 `uncertainty` 同时写明"无可行域，推荐点仅作起始探索" |
| `domain_ambiguous` | 同名参数在多处给不同上下限 | 两处来源与取值；取最严边界并进 `exceptions` |
| `no_candidate` | 材料里没有可识别的候选方案 | `candidate_evaluation=[]`，推荐改为"按可行域生成的起始点"，并在理由里说明 |
| `all_candidates_infeasible` | 所有候选方案都有参数越界 | 逐条列出越界参数、原值与边界；推荐用裁剪后的值并标 `exceptions` |
| `no_feasible_solution` | 上下限互斥或步进无法落在区间内 | 冲突参数对 + 两个来源；建议放宽或换设备，不输出越界值 |
| `cost_input_missing` | 缺单价或时长 | 缺哪个输入 + `cost_model` 里哪一项为 `null`；保留公式，不填假定价格 |
| `price_conflict` | 两份材料给出不同单价/机时费 | 两处来源与数值；按较高值预算并进 `exceptions` |
| `budget_exceeded` | 单次成本 > 预算 | 单次成本、预算、差额；写进 `risks` 与校验项"单次成本是否在预算内" |
| `unit_mismatch` | 参数单位与材料单位不一致 | 两个单位 + "不做隐式换算，需人工统一后重跑"；进 `uncertainty` |
| `evidence_unlocated` | 某条建议找不到来源文件/行号 | 参数名 + 已搜索的文件；不得留空 `source` 却当已定位 |
| `refused_fabrication` | 要求编造量程、步进、报价、货期或"预期提升"数值 | 拒绝的具体对象；在 `limits` 写明不产出该内容 |
