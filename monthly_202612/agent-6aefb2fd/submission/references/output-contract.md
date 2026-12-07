# 接口与计数

案例与任务指定的output_contract优先。脚本result.json是可改写的工作结果，Agent须满足原始字段、类型和产物名。
源输入、计划、字典和环境保留哈希/来源。CSV默认UTF-8-BOM兼容，明确分隔符，重复列名拒绝。
features为真实数值列，target为实际结局/分组，不得两者重叠。字段不存在直接失败。缺失转换逐列记录来源行；异常仅标记。
独立Welch需确认分析单位，n为有效独立观察数，CI为第一组减第二组均值的95%区间。相关为complete-case。
分类采用分层留出或group_id整组切分，回归采用种子留出或实体切分，median/mean/SD均仅拟合训练集。保存训练测试源行与逐条预测。
所有报告数字来自statistics和plot-data，不手动填“预期”结果。模型方法或科学范围若与任务不符，Agent应改真实代码再重跑。
没有GitHub公开仓库时不填虚构链接，本包不声明附加分。正式三案例由平台执行。

分类plan可选classifier=nearest_centroid或knn，k用neighbors显式固定；参数选择若需要调优应只使用训练集内验证，不能看测试集选参数。

## 产物与生成条件（v2.0.0 补充）

| 产物 | 是否必需 | 字段 | 生成条件 |
|---|---|---|---|
| `result.json` | 必需 | 按运行时 `output_contract` 映射的全部字段 + `case_id`/`status`/`uncertainty`/`change_log`/`sources`/`artifacts` | `pipeline.py` 结尾；失败时也写（`status=failed`+`error`） |
| `report.md` | 必需 | 结果、方法选择依据、适用边界、未决项；失败时为“本次分析失败 + 原因” | 同上 |
| `figure.png` | 必需（成功时） | — | 由 `plot-data.csv` 同源渲染；`compare`/`correlation` 才有 |
| `results-table.csv` | 必需（成功时） | `metric,value` 两列（method/groups/n/difference/se/df/t/p/ci95_low/ci95_high） | 同一次运行由 statistics 派生 |
| `statistics.json` | 必需（成功时） | `method`/`groups`/`n`/`difference`/`se`/`df`/`t`/`p`/`ci95`/`comparison_order` | 分析步骤写出 |
| `cleaned.csv` | 必需（成功时） | 清洗后表（原始列 + 标记列） | import 步骤 |
| `change-log.json` | 必需（成功时） | 每阶段的行数、列、变更 | 各阶段追加 |
| `snapshot.json` | 必需（成功时） | 源文件 `sha256`、行数、列 | import 后立即写，前后核对 |
| `environment.json` | 可选 | Python 与依赖版本 | import 步骤 |
| `model.json` | 条件（预测模式） | 模型参数、训练/测试边界 | `classification`/`regression` |

字段归属：`status`/`uncertainty` 给平台；`report.md` 给作者；`results-table.csv`/`statistics.json`/`snapshot.json`/`environment.json` 给复核人复算；`change-log.json`/`cleaned.csv` 给数据管理员回滚。

## 以下字段未经官方样例确认

1. `case.json` 的真实键名与 `output_contract` 包装层（`case_id`/`caseId`/`id` 与裸列表/`fields`/`required` 已兼容）。
2. 平台要求的固定文件名（本包默认 `result.json`/`report.md`/`figure.png` 等十件）。
3. `status` 的官方枚举（本包用 `success`/`partial`/`failed`）。
4. `statistics` 的字段名与官方评测口径是否一致（`difference`/`se`/`df`/`t`/`p`/`ci95`）。
5. 失败时是否要求非 0 退出（本包按既有实现恒返回 0，仅靠 `status` 表达）。
6. `plot-data.csv` 的列规范（本包按图型输出聚合后的 x/y/误差）。
7. 预测模式下 `model.json` 的键名与平台要求。
