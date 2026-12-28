---
name: evidence-based-experiment-results
description: Interpret experimental measurements, compare computational estimators, and investigate anomalies using actual source files and reproducible calculations. 读取真实数据（弯曲曲线、Iris 五次划分/两估计器、Cefixime 多表工作簿），计算趋势与指标、定位离群点、给出候选原因与可执行验证步骤，并输出可复算的 result.json 与工表。
version: 2.0.4
---

# 基于真实数据的实验结果解读

## 触发场景

满足任一即触发：

- 给出原始测量文件（CSV/TSV/工作簿/MAT），要求解读趋势、指出异常、解释可能原因；
- 给出分类实验的固定配置（特征/标签/种子/划分/两模型），要求按该配置执行并比较；
- 给出多工作表工作簿与全文，要求把方法/阈值/结论映射到具体表与单元格；
- 要求"这份结果能不能支持结论""哪里需要复测"。

不触发：只要求把文件列成清单；要求编造未测得的数值、质控阈值、重复次数或原因；
要求替代统计建模/文献综述。**必须做科学解读，而不是交出材料目录。**

## 输入

| 输入 | 是否必需 | 说明 |
|---|---|---|
| `/input/case.json` | 必需 | `case_id`、`output_contract`、分析类型、阈值、指定列与分组 |
| `/input/task.md` | 可选 | 题面原文，用于确认口径 |
| 曲线/表格数据 | 必需（曲线路径） | `.csv/.tsv`，需 ≥2 数值列且 ≥3 完整行；列名或 case 指定 x/y |
| 工作簿 | 可选 | `.xlsx/.xlsm`，同时读 `data_only=False/True` 区分公式与缓存值 |
| 分类实验配置 | 可选 | 特征、标签、5 个种子、`test_size`、标准化、两模型与参数 |
| MAT 文件 | 可选 | v7 用 SciPy；v7.3 需 h5py，缺失则如实 `partial` |

缺字段时的行为：缺 `case.json` → `status=partial` 并在 `uncertainty` 写
"case.json 缺失：未读到任务要求与契约字段"，不得当 `ok`；材料目录为空 → `status=blocked`；
工作簿缺公式缓存 → 记"重算前未知"，**不填 0**；缺 `scikit-learn`/`openpyxl` → `partial` 并点名依赖。

## 输出

| 产物 | 是否必需 | 字段 | 生成条件 |
|---|---|---|---|
| `result.json` | 必需 | `case_id`、`status`、`analysis_type`、`trend`、`metrics`、`anomalies`、`causes`、`verification`、`next_experiments`、`classification`、`workbooks`、`tables`、`sources`、`inputs`、`uncertainty`、`limits`、`artifacts`、`validation.checks`、`output_contract_fields` | 任何运行路径都写；契约字段缺失时置 `null` 并写解释 |
| `curve_summary.csv` | 曲线路径必需 | 每条曲线的 first/last/peak/OLS 斜率/割线斜率/归一化面积 + 源文件与行号 | 解析到曲线后 |
| `anomaly_list.csv` | 曲线路径必需 | `source`/`row`/`type`/`value`/`robust_z`/`threshold`/`basis` | 检出离群点时 |
| `report.md` | 必需 | 观察、派生值、候选机制、缺失信息、建议检查，逐条带出处 | 任何路径 |

"哪个字段给谁看"：`result.json` 给评测方；`curve_summary.csv` 给复算的人；
`anomaly_list.csv` 给抽查"这个点为什么被判异常"；`report.md` 给读结论的人。

## 一条命令

```bash
python3 scripts/run_case.py --case /input/case.json --materials /input \
    --work /app/work --out /app/output
```

确定性的（无时间戳/随机种子），仅曲线与表格需标准库；工作簿用 `openpyxl`，
分类实验用 `scikit-learn`。它会：清点材料（sha256/大小/后缀，排除自己的 `--work`/`--out`
与已写出的工件名，避免重跑自我吞入）→ 解析 CSV/TSV（分隔符嗅探、保留真实行号、识别或遵循
x/y 列、可按分组列拆成多条曲线）→ 计算指标 → 用**邻域二次拟合残差**（robust z 且 ≥5% 量程）
标单点偏离、仅当 |robust z| ≥ 3.5 **且**相对偏离 ≥ 10% 才标队列离群 → 双模式检查工作簿 →
读取分类配置并交给 `classify.py`（其数据文件不参与曲线统计）→ 写出数据表、报告与代表曲线图。

## 失败态

| 情形 | status | 必须写明 |
|-|-|-|
| 无任何可用输入（目录空/无 ≥2 数值列） | `blocked` | `uncertainty` 写"未识别出可计算的数值曲线（需 ≥2 数值列且 ≥3 完整行）"，`trend` 不给数值结论 |
| 缺/非法 `case.json` | `partial` | "case.json 缺失：未读到任务要求与契约字段" |
| 工作簿含公式但无缓存值 | `partial` | 标"重算前未知"，不当 0 |
| 缺 `scikit-learn`/`openpyxl`/`h5py` | `partial` | 点名依赖，不给编造指标 |
| 分类配置不完整 | `partial` | 区分"明确标注的探索性配置"与"缺失必需设置" |
| 有文件解析失败 | `partial` | 文件名 + 异常类型，进 `limits` |

`ok` 仅当所有请求的分析都在真实解析的数据上跑通。入口恒退出 0；拒绝证据是
`status`/`uncertainty`/`limits`。15 个拒绝码与 detail 要求见 `references/blocked-reasons.md`。

## 能力边界

- 不编造观测值、单位、质控阈值、重复次数、数值结果或原因；缺失写 `None`/`partial`。
- 不把机器位移当应变、不把力的斜率当模量（缺几何/标距/校准时明确说缺）。
- 不把上升曲线的全局 MAD 当离群证据；跨批比较需同批/同对照。
- 不把五次划分说成五个独立生物学重复；明确是计算重复。
- 工作簿里公式缓存缺失一律"未知"，只有合法重算后才给值。
- 不用生成文件当新输入；命令统一 `python3`。
- 不声称平台分数或隐藏用例验证结论。
- SciPy/h5py/sklearn 缺失时降级并点名，不假装已算。

## 三条分析路径要点

**弯曲曲线**：每条 trace 对回真实工作簿行与脚本；保留未匹配/重复/缺失/冲突记录；
用规定的原始方法算力、位移、应力应变或派生指标；异常须相对控制组、批次与文档阈值；
检查漂移、饱和、断裂/滑移、缺失通道与转置等竞争假设；输出逐样本可复算指标 CSV
（带源文件与工作簿行）与代表性原曲线图（带轴与单位）；至少独立复算一处（含单位系数）。

**Iris 分类实验**：按题面给定的划分、种子、比例与模型参数执行；用 pipeline 只在训练子集
拟合插补/缩放；记录每次划分与模型的训练/测试行号、类别计数、预测、混淆矩阵与逐类/宏/总体
准确率；五次划分算均值与波动；跨模型比较同一划分；检查泄漏、缺失、标签与分层。

**Cefixime 工作簿**：枚举全部工作表并分类（原始/计算/元数据/标准品/汇总）；保留
sheet/cell/row 引用、单位、处理、时间、重复、空白与"公式 vs 缓存值"的区别；
把方法、校准、阈值、表图结论映射回工作簿；仅当单位/系数/分母齐全时才独立重算。

## 文件说明

- `scripts/run_case.py`：一键编排（清点 → 解析 → 指标/异常 → 原因/验证 → 写产物）。
- `scripts/inspect_data.py`：材料清点（sha256、工作表名/形状/预览、CSV 表头、MAT 变量），不解语义。
- `scripts/curve_stats.py`：指定 x/y 列输出源绑定的 first/last/回归斜率/峰值。
- `scripts/classify.py`：五次划分 × 两估计器的执行器（仅适用题面所述设计）。
- `scripts/pack.py`：打包 + sha256 + 资源上限核对。
- `references/output-contract.md`：字段定义与未确认项。
- `references/blocked-reasons.md`：15 个拒绝码与 detail 要求。

## 自检

```bash
python3 examples/selftest.py     # 1 正例 + 2 负例，打印「N 项断言，M 项失败」
python3 eval/metrics.py          # 按 eval/rubric.json 独立复算 13 项，全过退出 0
python3 scripts/pack.py          # 打包 + sha256 + 文件数/单文件/总量核对
```

`selftest.py` 在 `examples/_out/` 下现场生成**合成**弯曲曲线（60 点上升 + 1 个单点偏离，
非官方样例），真实跑 `run_case.py` 并断言趋势带数字、指标可回查、离群点三段齐备、
候选原因有支持、验证 ≥2 步、四个产物落地；负例 1 缺 `case.json` 必须降级 `partial`，
负例 2 材料目录为空必须 `blocked` 且不给数值结论。
`templates/checklist.json` 是 14 项交付前清单。

## 改动记录

- v2.0.3：补 frontmatter `version` 与七段契约结构；缺 `case.json` 由"当 ok 继续"改为
  `partial` 并在 `uncertainty` 写明（合成夹具复现：此前 status=ok，修复后 partial）；
  新增 `examples/selftest.py`、`eval/rubric.json`、`eval/metrics.py`、
  `references/blocked-reasons.md`、`templates/checklist.json`、`scripts/pack.py`、README、WORKLOG。
- 更早版本：引入邻域二次拟合残差替代全局 MAD；工作簿双模式读取；分类实验独立执行器；
  编码显式记录；命令统一 `python3`。

### 交付前核查
若试样编号为数值型，使用 group_column 显式指定分组列，逐组核对有效点数、缺测行以及异常段起止行和代表点。横坐标发生折返时分段解释加载和卸载。
分类配置的 standardize 必须使用布尔值。查看 classification.run_details，逐种子核对两个模型的训练和测试行、类别数与缺失数。paired_comparison 按配置顺序计算第一个模型减第二个模型的准确率差，并给出样本标准差和胜平负。重复划分共享样本，不能作为独立实验计算显著性。

### 工作簿的扫描范围
逐表列出实际扫描范围、公式总数及缺失或出错的缓存数。每表最多展示十条公式样例，样例数不能当作公式总数。每张表最多扫描前 1024 列，全工作簿合计最多 200 万个矩形区域单元格。出现 truncated 请标注未覆盖部分，分表复核后再给出全表统计。公式缓存可能过期，不能替代重算。

工作簿按首行为表头处理。报告列出每张可见表前 3 个至少含 3 个有效数值的列，注明列名、扫描行范围、样本数、均值和极值。公式和布尔值不计入均值，隐藏表保留在明细中。没有表头时请先核实首行，以免漏计。运行 python3 examples/sheet_test.py 复核。

## v2.0.4 曲线可复核交付

在 case.json 同时写明 x_column、y_column，可用 group_column 区分试样。列名需和输入表头一致，建议包含原始单位。缺测点保留行号，曲线中间缺测时不跨缺口积分。仅在同一文件、相同坐标列内比较试样，须先按批次和对照条件分文件。不同文件若确属同批且单位已统一，可合并为带唯一试样编号的表再分析。

曲线模式新增 representative.svg 与 independent_check。优先选含异常候选的最长曲线，按原单位重读 CSV，核对有效点数、峰值、位置和 OLS 斜率。图中仅绘观测点，长序列等步抽取最多约两千点并保留峰值，计算保留全部有效点。此处复算检查数值与导出的一致性，不能判断仪器校准和量纲选择是否正确。输出契约的未实现必填字段会触发 partial。执行 python3 examples/physics_report_test.py 可复核。
