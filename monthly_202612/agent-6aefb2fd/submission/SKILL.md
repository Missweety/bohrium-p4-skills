---
name: multistep-analysis-evidence
description: 将实际科研表格按明确变量、单位与设计串成清洗、统计或预测、图表和可复算报告，保留原始行、规则、训练测试边界与异常。
version: 2.0.0
---

# 多步骤科研数据分析

版本 2.0.0

## 触发场景

- “从原始数据清洗到组会报告” → 清洗表、统计结果、真实图表、可读报告和规则日志。
- “比较两组或两变量关系” → 明确分析单位的Welch差值/区间，或Pearson/Spearman相关及原始作图数据。
- “做分类/回归并检查泄漏” → 训练集内拟合插补与标准化，独立测试指标、逐条预测和模型参数。

首先读取完整 /input/case.json、task.md、数据字典及 environment/resources.yaml（存在时）。按声明路径找到实际数据和单位/字段含义，资源相对路径从清单目录解析。不要按题目标签假定是哪份Iris/Concrete/Wine，更不能把类别数字当连续响应或按最后一列猜目标。


## 输入

- `/input/case.json`（键名兼容 `case_id`/`caseId`/`id`）、`/input/task.md`、数据字典、`environment/resources.yaml`（存在时）、实际数据表（CSV/TSV/XLSX/SQLite）。
- `plan.json` 由 Agent 按字典填写：`data`/`mode`/`features`/`target`/`basis`/`missing_values`/`drop_exact_duplicates`/`conversions`/`seed`；`compare` 另需 `independent_units=true`，重复单位用 `group_id` 标识。
- 缺字段的行为：`mode` 必须显式且受支持，否则 preflight 直接 failed；`target` 不得出现在 `features`；`data` 找不到即 failed；路径相对 `case.json` 目录解析。**不按题目标签猜数据集**，也不按最后一列猜目标。

## 输出

| 产物 | 给谁看 |
|---|---|
| `result.json` | 平台：`status`/`uncertainty`/按 `output_contract` 映射的全部字段 |
| `report.md` | 作者：结果、方法选择依据、适用边界、未决项 |
| `figure.png` | 汇报/投稿：由 `plot-data.csv` 同源生成的真实图 |
| `results-table.csv` / `statistics.json` | 复核人：关键统计量可逐项回查 |
| `cleaned.csv` / `change-log.json` | 复核人：清洗后表与逐步变更日志（含行数守恒） |
| `snapshot.json` / `environment.json` | 复核人：源 SHA-256 与运行环境，用于复算 |
| `model.json`（预测模式） | 复核人：模型参数与训练/测试边界 |

字段与生成条件见 `references/output-contract.md`；拒绝码见 `references/blocked-reasons.md`。

## 失败态

preflight 或分析阶段失败时，进程仍以 0 退出，但必须写出 `result.json`（`status=failed` + `error` + `uncertainty`）与 `report.md`（写明失败原因），且**不得**留下 `results-table.csv`/`figure.png` 冒充结果。`partial` 表示 `output_contract` 有字段确实无产出者（写 null 并记入 `uncertainty`）。**只能从 JSON 读拒绝态，不能依赖退出码**，逐条见 `references/blocked-reasons.md`。

## 五段实际执行

1. 确认案例指定的数据表/版本、连接键、观测单位、响应、预测变量、分组和要回答的科学问题。先列字段映射、单位和口径，遇到多表先按真实主外键对齐并记录连接前后计数，不能自动选最大的表替代。
2. 按实际案例填写plan.json，明确data、mode、features、target、basis、missing_values、drop_exact_duplicates、conversions与seed。重复记录默认只标记，只有任务要求且有依据才删除。异常按IQR仅标记。单位换算规则必须含factor/offset/basis，保留原始文件。
3. 执行可用基线，随后按实际任务补充或替换必要方法。helper支持describe、compare、correlation、regression、classification。compare仅支持两独立组Welch，重复/配对/多层结构用适当模型另写代码，不能强行改成独立。多重比较声明检验族并执行校正。分类helper支持显式指定标准化最近质心或k近邻基线；回归为OLS训练/留出评估。遇到交叉验证、指定模型、超参调优和时序任务，Agent须按要求实现，不能用一次holdout冒充。
4. 审核statistics.json、plot-data.csv和figure.png。核对缺失数、去重数、有效n、分组/配对数、指标尺度和独立性。预测时按实体分组或时间切分，插补/标准化仅在训练集拟合，目标不进特征。独立重算关键均值、方差、差值、预测指标；用第二次运行检查确定性。
5. 第一交付为report.md和真实图表，解释结果、方法选择依据与适用边界。最终按现场output_contract保留全部字段、类型、指定文件与case_id，附sources、uncertainty、change_log和实际成品。先保存诚实部分结果，900秒/64请求内留定稿时间。

## 一条命令

Python 3.10+，需要运行时numpy、pandas、scipy、matplotlib。Excel读取另需适用引擎，若现场缺失用已安装工具导出可追溯CSV。其他依赖缺失记录错误，Agent使用现场工具作必要降级并保留实际命令。

~~~sh
python3 /skills/weekly-skill/scripts/pipeline.py --case /input/case.json --plan /app/work/plan.json --out /app/output
~~~

plan示例（字段必须按实际字典改）
~~~json
{"data":"measurements.csv","mode":"classification","features":["length","width"],"target":"class","basis":"指定结局为类别，变量按本案例字典；独立样本分层留出基线","classifier":"knn","neighbors":5,"seed":17,"test_fraction":0.2,"drop_exact_duplicates":false,"missing_values":[""]}
~~~

data相对于case.json目录，也可用声明的绝对路径。compare另需independent_units=true；重复单位通过group_id明确标识。classification/regression有group_id时按实体整组留出。SQLite需明确sql，数据库只读模式并拒绝写操作；CSV/TSV使用明确delimiter与encoding。XLSX需明确sheet。
输出有cleaned.csv、statistics.json、plot-data.csv、figure.png、model.json（预测模式）、snapshot.json、environment.json、change-log.json、result.json和report.md。源SHA-256在前后核对。坏输入输出failed，重复运行先替换旧成功状态。原材料及控制文件目录禁止作为输出。

## 能力边界

验收要点：字段/单位符合字典；缺失、异常、重复和剔除行可逐条核查；图表与正文同源；假设与评估分割说明齐全；结果可由真实代码与环境复算。

- 一次 holdout 只是基线，不代表跨数据集泛化；p 值不证明效应大小或因果。
- 不做文献检索、不做领域知识断言；所有无依据解释标待核。
- 配对/重复测量/多层结构不硬套独立样本，需另写模型或降级并写 `limits`/`uncertainty`。
- 不把原材料目录或控制文件目录当作输出目录（入口会拒绝）。

## 自检

```bash
python3 examples/selftest.py   # 1 正例全流程 + 2 负例，打印“N 项断言，M 项失败”
python3 eval/metrics.py        # 独立复算（含用源表重算 Welch t），全过退出码 0
```

一次holdout只是基线，不代表跨数据集泛化；p值不证明效应大小或因果。所有无依据解释标待核。references/example-output.md保存已跑的公共数据示例和本地边界测试，references/output-contract.md给接口口径。

## 改动记录

2.0.0（2026-12-04，统一规范补齐）
- SKILL 结构补齐：`三种请求与首要成品`→`触发场景`、`一键执行`→`一条命令`、`验收与边界`→`能力边界`；
  新增 `输入`、`输出`（含字段归属表）、`失败态`、`自检`；frontmatter 增加 `version: 2.0.0`。
- 新增 `examples/selftest.py`：真实跑 `pipeline.py` 全流程，34 项断言；负例为数据集缺失
  （`dataset_missing`）与目标列混入预测子（`target_in_features`），两者都必须写 `status=failed`
  且不留下 `results-table.csv`/`figure.png`。
- 新增合成夹具 `examples/fixtures/`（2 组 × 12 行 + `plan.json`）。
- 新增 `eval/rubric.json` + `eval/metrics.py`（12 条，differences/se/df/t 由 metrics 用源表重算）、
  `references/blocked-reasons.md`、`templates/checklist.json`、`scripts/pack.py`、README 与 WORKLOG。
- `scripts/pipeline.py` 逻辑一行未改。


1.0.1（2026-11-23，iter1 实跑修复）
- **未兑现 output_contract 承诺**：本文档第 5 步与 references/output-contract.md 都要求
  “按现场 output_contract 保留全部字段、类型、指定文件”，但 `pipeline.py` 从未读取
  `case['output_contract']`；实测契约含 `metrics/report/figure/results_table` 时，result.json
  只固定输出 `statistics/artifacts/...`，四个字段缺位且仍报 `status=success`（假成功）。
  新增 `contract_field_names()/apply_contract()`：按别名映射到真实结果（`metrics→statistics`、
  `report→report.md`、`figure→figure.png`、`cleaned_table→cleaned.csv`…），并新增真实产物
  `results-table.csv`；确实无产出者的字段写 null、记入 uncertainty 并把 success 降为 partial。
- **小型类别被整单判 failed**：分类分层留出把“每类至少 3 行”当硬门槛，2 行的类别直接
  `ValueError: too few rows in a class for stratified holdout`，全流程 failed、不出图不落统计；
  而 2 行完全可做 1 训练/1 测试的分层切分。门槛改为 `<2`（每类至少 2 行），2 行类别取 1 行入测试。
- **产物清单漏报**：`result.artifacts` 未包含 `model.json`（预测模式）、`report.md` 与新增
  `results-table.csv`；已补齐，避免交付清单与实际文件不一致。

1.0.0 新建显式计划、多步骤落盘、训练集内处理、真实PNG与失败恢复。

分类plan可选classifier=nearest_centroid或knn，k用neighbors显式固定；参数选择若需要调优应只使用训练集内验证，不能看测试集选参数。
