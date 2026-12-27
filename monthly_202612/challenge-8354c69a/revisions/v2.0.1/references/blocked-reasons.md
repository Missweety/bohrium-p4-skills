# 拒绝码与必须写明的理由

`status`：`ok` = 所有请求的分析都在真实解析的数据上跑通；`partial` = 有可用结果但至少一处
诚实缺口（文件未解析、`case.json` 非法/缺失、公式无缓存、缺可选依赖、分类配置不完整）；
`blocked` = 完全没有可用输入。

入口恒退出 0，所以"被拒绝"的证据是 `result.json` 的 `status` / `uncertainty` / `limits`。
每条拒绝都必须写明**哪个文件、哪一行、哪个依赖、哪条阈值**；只写"数据异常"不算完成。

| code | 触发条件 | detail 必须包含什么 |
|-|-|-|
| `case_json_missing` | `--case` 指向的文件不存在 | `status=partial`，`uncertainty` 写"case.json 缺失：未读到任务要求与契约字段" |
| `case_json_invalid` | `case.json` 不是合法 JSON 或顶层不是对象 | "case.json 无法解析：<异常类型>"，仍可分析材料但结论标 `partial` |
| `no_usable_input` | 材料目录没有任何可解析的数值文件 | `status=blocked`，`uncertainty` 写"未识别出可计算的数值曲线（需 ≥2 数值列且 ≥3 完整行）" |
| `unreadable_file` | 单文件解码失败/非 UTF-8/损坏 | 文件名 + 异常类型 + 已尝试的编码，进 `limits` |
| `no_curve_traces` | 有表格但不足 2 个数值列或有效行 <3 | 文件名 + 列类型统计 + 有效行数；该文件不计入指标 |
| `column_unresolved` | 无法确定 x/y 列且 case 未指定 | 实际表头 + "未指定 x/y，按前两个数值列"的说明 |
| `formula_without_cache` | 工作簿含公式但 `data_only=True` 读到空 | 表名 + 公式数 + "重算前未知，未按 0 处理" |
| `classification_incomplete` | 分类配置缺特征/标签/种子/模型参数 | 缺哪项 + "按探索性配置执行"或"未执行"，`classification.status=partial` |
| `dependency_missing` | 缺 `openpyxl` / `scikit-learn` / `h5py` / `scipy` | 依赖名 + 受影响的产物 + "未估算指标" |
| `mat_v73_needs_h5py` | `.mat` 为 v7.3 且无 h5py | 文件名 + 版本判断 + "需 h5py 或转存 v7" |
| `anomaly_without_locator` | 离群点缺 `source`/`row`/`threshold` | 条目 id + 缺哪一项；不得保留无定位的异常 |
| `threshold_defaulted` | 题面未给阈值，使用默认 robust z=3.5 与 5% 量程 | `uncertainty` 写明"属可复核假设"，不得当成题面阈值 |
| `cohort_too_small` | 同批曲线 <3 条，队列离群判定不成立 | `uncertainty` 写"同批曲线少于 3 条，队列离群判定不成立或未执行" |
| `unit_missing` | 缺几何/标距/校准，无法把位移换算成应变 | 缺哪项 + "只报告位移与力，不宣称模量" |
| `refused_fabrication` | 要求编造观测值、阈值、重复次数、原因或平台分数 | 拒绝的具体对象；不产出该内容 |
