# 拒绝码与措辞

本包只有一个落点：`scripts/pipeline.py` 的 preflight 与分析阶段。**失败时进程仍以 0 退出**，拒绝态写在 `result.json`（`status=failed` + `error` + `uncertainty`）与 `report.md`（“本次分析失败”）。因此复核必须读 JSON，不能只看退出码。

| code | 触发条件 | detail 必须包含什么 |
|---|---|---|
| `case_json_missing` | `--case` 指向的 case.json 不存在或不可解析 | 异常原文；`status=failed` |
| `plan_invalid` | `--plan` 不存在或不是 JSON 对象 | `[Errno 2] ...` / `JSONDecodeError` 原文 |
| `dataset_missing` | `plan.data` 解析后不存在 | `selected dataset does not exist` |
| `dataset_ambiguous` | 目录里有多份候选数据且未指定 | 候选文件名列表；不得自动选最大的表 |
| `output_inside_input` | `--out` 落在 data 或 plan 所在目录内 | `choose output outside the directories containing original data and controls` |
| `mode_unsupported` | `mode` 缺失或不在 describe/compare/correlation/regression/classification 内 | `ValueError: mode must be explicit and supported` |
| `target_in_features` | `target` 同时出现在 `features` | `ValueError: target cannot be a predictor` |
| `target_missing` | `target`/`features` 指定列不在表头 | 列名 + 实际表头 |
| `features_empty` | `features` 为空 | 说明无预测变量 |
| `duplicate_columns` | CSV 表头重名 | 重名列；不得静默取其一 |
| `paired_structure_unhandled` | 声明配对但 `compare` 只有 Welch 基线 | 写“配对分析未执行”，`uncertainty` 必写 |
| `unit_unconverted` | 单位换算规则缺 factor/offset/basis | 写出缺失项，不猜换算 |
| `contract_field_unmapped` | 契约字段无产出者 | 字段写 null + 记入 `uncertainty` + `status` 降 `partial` |
| `write_scope_refused` | 需写原材料/控制文件目录或数据库非只读 | 拒绝原文 |
| `time_budget_exceeded` | 900s/64 请求预算耗尽 | 已完成的成品与未完成步骤清单 |

## 措辞要求

- 引用 `error` 原文，不写“分析失败”。
- `report.md` 必须写“本次分析失败”+ 原因，且不得保留上一次成功表格或图。
- 失败不得伪造 `status=success`；契约字段无产出者必须写 null 并降 `partial`。
- 不做无依据的降级：换检验、换数据、换分割方式都要写依据。

## 退出码

| 退出码 | 含义 |
|---|---|
| 0 | 成功或失败都返回 0；**必须读 `result.json.status` 判定** |
| 非 0 | 仅发生在参数级异常（如完全无法导入入口模块） |
