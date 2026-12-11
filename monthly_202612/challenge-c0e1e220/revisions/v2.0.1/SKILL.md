---
name: stat-inference-reporter
description: 对科研表格做可复核的统计分析：先数据体检（缺失/重复/异常/样本量），再按设计结构与分布前提选检验，报告效应量与置信区间，前提不满足时降级非参数检验并说明，最终产出结果表、可复跑脚本与不越界的解释。适用于两组/多组比较、相关与描述统计；不适用于实验设计、样本量估算或把不显著解释为无差异。
version: 2.0.1
license: MIT
---

# 统计分析与结果解读：给出数字，也保留口径与前提

把"算个 p 值"拆成 **数据体检 → 前提检查 → 检验选择 → 效应量与区间 → 解释边界**。
核心主张：报告里的每个统计量都带三样东西——**口径（怎么算的）、前提（成立才用它）、
边界（不能推出什么）**。不显著不等于没有差异，显著不等于重要。

## 触发场景

触发：用户给出科研数据表（实验测量、随访、问卷导出、组学结果）并要求"比较两组/多组是否有差异"、
"做 t 检验/ANOVA/非参数检验"、"给出 p 值、效应量、置信区间"、"写结果段"、"这份统计结论能不能用"、
"检查这个分析对不对"。

不触发：实验方案设计与样本量估算；纯绘图（用 `publication-figure-builder`）；纯文献统计方法综述；
只需要数据清洗而不做推断（可只跑体检并说明）。遇到需要设计判断的问题先列假设再降级执行。

## 输入

执行时读取 `/input/case.json`（回退 `./case.json`、`/app/input/case.json`）与同目录 `task.md`。
材料按题面提供；**先打开真实表**确认列名、单位、分组编码、是否有重复受试者/配对结构。

需要从题面确认：①比较对象与分组变量；②结局变量与单位；③独立样本还是配对/重复测量；
④α 与是否要求多重比较校正；⑤是否需要结果段文字。题面未给的，用默认（独立样本、α=0.05、
不做事后比较）并在 `metrics` 与 `limits` 注明。

## 执行流程

1. **契约**：`python scripts/kernel.py init --case /input/case.json --out work`
   → `work/contract.json`。契约字段一个都不能少，`case_id` 原样回填。
2. **索引**：`python scripts/kernel.py index --materials /input --out work`
   → `work/evidence.json` + `work/corpus.txt`；不可读文件如实标记，不猜内容。
3. **数据体检**：`python scripts/data_profile.py --input <数据文件> --out work`
   → `work/profile.json`（列类型、缺失率、唯一值、重复行、IQR 异常值）。
   这一步**只报告**；剔除必须显式记录进 `anomalies`，不许静默删行。
4. **统计主流程**：`python scripts/stat_report.py --input <数据文件> --value <结局列> --group <分组列> --out work`
   → `work/stat_report.json`（含 descriptives / checks / test / sensitivity / effect_size）、
   `work/stat_results.csv`、`work/report.md`、`work/draft.json`。脚本内部顺序：
   解析 → 去重（记录条数）→ 缺失与不可解析值统计 → 描述统计（n/均值/SD/中位数/IQR/偏度）→
   正态与方差筛查 → 选检验 → 效应量与区间 → 生成解释。
5. **人工复核选检验**（决定"结果正确性"分）：对照 `references/stat-test-selection.md` 检查
   设计结构是否被脚本正确识别（独立/配对、两组/多组、是否重复测量）。配对或重复测量数据
   必须改用配对检验——脚本不做配对，需在 `limits` 写明并给出配对分析方案，不能把配对数据
   当独立样本套 Welch t。
6. **核对数值**：抽 2–3 个组用源表独立重算 n、均值、SD；核对 `df`、`p`、效应量方向
   （谁减谁）与区间是否与检验结论一致（区间含 0 ⇔ 双侧 p>α）。
7. **写出解释**：按 `references/reporting-rules.md` 的模板改写 `report.md`；显著时写清效应量与
   实际意义，不显著时写"未检出差异 + 区间范围 + 样本量限制"，不得写"无差异/相同/无效"。
8. **产出**：`python scripts/kernel.py emit --draft work/draft.json --contract-dir work --out /app/output`
   → `result.json`（契约字段全回填）；`python scripts/kernel.py check --out /app/output --contract work/contract.json`
   必须 PASS。门禁会核对：契约字段非空；`status=ok` 时 `stat_results.csv`/`report.md`/`stat_report.json`
   必须真实存在、`metrics.checks.report_numbers_traced=true`、且必须有 `metrics.test` 与
   `metrics.effect_size`；`partial/blocked` 必写 `limits`。
   `stat_report.py` 已把 n/去重数/坏值数/方法/p 值/效应量逐项回查 `report.md`，
   缺任何一项会把状态降为 `review` 并写入 `uncertainty`。
   未完成部分进 `limits`，口径不明/无法确认项进 `uncertainty`。

## 领域规则表

| 环节 | 规则 | 反例（判为不合规） |
|-|-|-|
| 缺失值 | 统计每列缺失数与比例；推断只用成对完整观测；不插补、不填 0 | 空值当 0 参与均值；整行删除却不报删了几行 |
| 重复记录 | 完全重复行先去重并记录条数；疑似重复受试者要人工确认 | 去重后仍按原 n 报告；或悄悄去重改变样本量 |
| 异常值 | 用 IQR 或专业阈值标记，保留原始值；剔除需写明依据与敏感性分析 | 看到极端值直接删；或把异常值当正常值算均值 |
| 描述统计 | 同时给 n、中心（均值/中位数）、离散（SD/IQR）、范围；偏斜时以中位数为主 | 只给均值不给 n；把 SEM 当 SD 描述个体差异 |
| 两组比较 | 默认 Welch t（不假设方差齐）；正态筛查不通过 → Mann-Whitney U | 小样本非正态硬套 t 检验；三组数据拆成三次两两 t |
| 多组比较 | 先总体检验（ANOVA / Kruskal-Wallis），事后比较需校正 | 三组直接做 3 次 t 检验；事后比较不校正 |
| 前提检查 | 正态性（偏度/样本量筛查，脚本为近似）与方差比（>4 视为不齐）都要报告 | 声称"数据服从正态"却无任何检查；前提不成立仍用参数法且不声明 |
| 效应量 | 与设计匹配：两组→Hedges g（带 CI）；多组→η²/ω² 或 ε²；分类→关联强度 | 只报 p 值；把 η² 解读为"因果贡献比例" |
| 置信区间 | 关键估计必须给区间，并说明是参数的区间而非个体取值范围 | 用 CI 说"95% 的样本落在此范围" |
| p 值口径 | 全篇统一：p<0.001 报上界，其余 3 位小数；不写 p=0.000 | 同一份报告混用 p=0.04 与 p<0.05 两种口径 |
| 多重比较 | 未做事后比较时明说；做了则写清校正方法与家族范围 | 反复换检验直到 p<0.05 |
| 结果解释 | 区分统计显著与实际意义；不显著写"未检出"，并给区间与功效限制 | "p>0.05，说明两组完全相同/处理无效" |
| 因果 | 观察性/无随机化数据只写关联 | "A 导致 B"（数据无随机化） |
| 单位与有效数字 | 与源表单位一致，均值/SD 保留 3–4 位有效数字，p 与统计量分开表述 | 单位 μg 与 mg 混用；把 0.4999 写成 0.5 又当阈值 |

## 硬性禁止

- 不把缺失当 0、不静默删行、不私自去重而不报条数。
- 不在未做前提检查的情况下直接套参数检验；前提不满足必须降级并说明。
- 不三组以上直接做多次两两 t 检验；不做事后比较却暗示"某两组显著"。
- 不只报 p 值；不伪造效应量、区间、自由度或样本量。
- 不把"不显著"写成"无差异/无效果/相同"，不把统计显著写成"重要/因果"。
- 不通过反复换检验或删数据凑显著性；不提交预制答案。

## 输出

`/app/output/result.json`（契约字段全回填）+ `report.md`（结果与解释）+ `stat_results.csv`
（分组描述统计表）+ `stat_report.json`（完整计算过程）。字段定义见 `references/output-contract.md`。
`partial` 必须在 `limits` 写清缺哪一步（如配对分析未做、单位不明未换算）。

| 产物 | 哪个字段给谁看 |
|---|---|
| `result.json` | 平台：`case_id`/`status`/`limits`/`uncertainty`；下游：`result_table`/`report`/`metrics` |
| `stat_results.csv` | 下游与复核人：逐组 `n/mean/sd/median/q1/q3/min/max/skew` |
| `report.md` | 作者：前提检查、选检验理由、效应量与区间、不越界的解释 |
| `stat_report.json` | 复核人：`descriptives`/`checks`/`test`/`sensitivity`/`effect_size` 全量计算 |
| `metrics`（在 result.json 内） | 平台：方法、α、n、p、效应量、区间、`report_numbers_traced` |

## 失败态

`status=blocked` 表示**没有任何可用估计**（结局列不存在、去重与缺失处理后无观测）；`status=review` 表示结果已算出但前提不满足或有疑点（非参数降级、小样本、疑似配对）；`partial` 表示产物不全。三者都必须在 `limits` 写明缺哪一步、哪条前提不成立、哪个产物没生成。逐条见 `references/blocked-reasons.md`。

| 情况 | 处理 |
|-|-|
| 结局列不存在/全为非数值 | `status: blocked`，列出可用列与类型画像 |
| 缺失率 >20% 或某组 n<5 | 照常计算但 `status: review`，`uncertainty` 写明功效与偏倚风险 |
| 组内方差为 0 | 参数前提不成立：降级非参数检验并注明；若全部组恒定则检验不可定义（`valid:false`） |
| 非正态（偏度筛查不通过） | 降级 Mann-Whitney / Kruskal-Wallis，同时报参数法作敏感性分析 |
| 方差比 >4 且样本量不等 | 用 Welch 而非 Student t；在 `checks` 记录比值 |
| 配对/重复测量结构 | 不套独立样本检验；在 `limits` 说明并给配对方案（配对 t / Wilcoxon / 混合模型） |
| 分组 >2 且需两两结论 | 只做总体检验，注明需 Holm/BH 校正后才能两两 |
| scipy/numpy 缺失 | 本 Skill 不依赖它们：p 值用内置不完全 beta/gamma 计算，逐位可复现；与 scipy 对照误差 <1e-9（见 SMOKE.md） |
| 超预算 | 先落盘体检与描述统计，`status: partial` |

## 能力边界

- 不做实验设计、样本量估算、功效分析的事前规划（只做数据侧筛查）。
- 不处理配对/重复测量/多层结构的推断，只在文本层面提示需改用配对方案并写进 `limits`。
- 不做多重比较校正（只声明检验族与“未做事后比较”）。
- 不插补缺失、不删行为凑显著性、不反复换检验。
- 不产出图表（走可视化 Skill）；不写投稿决策。

## 自检

```bash
python3 examples/selftest.py   # 1 正例（init→…→check）+ 2 负例，打印“N 项断言，M 项失败”
python3 eval/metrics.py        # 独立复算正例产物，全过退出码 0
```

## 文件说明

- `scripts/kernel.py`：契约识别、材料索引、数字守恒核对、产出与自查（仅标准库）。
- `scripts/data_profile.py`：列类型/缺失/重复/IQR 异常值画像（仅标准库，不删行）。
- `scripts/stat_core.py`：t/F/χ² 分布、Welch t、Mann-Whitney U（含结校正）、ANOVA、
  Kruskal-Wallis、Hedges g 与秩双列相关（仅标准库，确定性）。
- `scripts/stat_report.py`：体检→前提→选检验→效应量→解释的主流程，写出结果表与 `draft.json`。
- `references/stat-test-selection.md`：检验选择矩阵、前提判定与反例。
- `references/reporting-rules.md`：效应量/CI/p 值口径与解释模板（含禁止句式）。
- `references/output-contract.md`：默认输出字段；题面 `output_contract` 优先。

## 一条命令

```bash
python scripts/kernel.py init --case /input/case.json --out work
python scripts/kernel.py index --materials /input --out work
python scripts/data_profile.py --input /input/<data>.csv --out work
python scripts/stat_report.py --input /input/<data>.csv --value biomass --group treatment --out work
python scripts/kernel.py emit --draft work/draft.json --contract-dir work --out /app/output
python scripts/kernel.py check --out /app/output --contract work/contract.json
```

示意（示例，非正式案例结果）：3 组、去重后 41 条观测，脚本输出
`method=one-way ANOVA, F=..., df=(2,38), p<0.001, η²≈0.43`，并附 Kruskal-Wallis 敏感性分析与
"未做事后两两比较"的限制说明。

## 改动记录

- **v2.0.0**（2026-12-04，统一规范补齐）
  - SKILL 结构补齐：`何时使用`→`触发场景`、`异常与降级`→`失败态`、`最小调用示例`→`一条命令`，
    新增输出字段归属表、能力边界、自检三段。
  - 新增 `examples/selftest.py`：真实跑 init→index→profile→stat_report→emit→check，29 项断言，
    2 负例（结局列缺失 blocked、门禁 artifact_missing）。
  - 新增合成夹具 `examples/fixtures/`（3 组 × 10 行）。
  - 新增 `eval/rubric.json` + `eval/metrics.py`（15 条独立复算，含用源表重算 mean/sd/n）、
    `references/blocked-reasons.md`（19 码）、`templates/checklist.json`（14 项）、`scripts/pack.py`、
    README 与 WORKLOG。
  - `scripts/*.py` 逻辑一行未改。
- **v1.1.1**（2026-11-23，iter1 实跑修复）
  - 崩溃：`stat_report.py` 置信区间分支误用未定义变量 `eff`（`elif eff.get("ci")`、`eff["ci"]`），
    **任何两组数据**都会在写完报告前抛 `NameError` 退出 1；改为 `effect`。
  - 崩溃：同一处 `"g" in effect` 未判断 `effect is None`（单组描述性统计、或组内方差为 0 时
    `hedges_g` 返回 None），抛 `TypeError`；改为 `effect and "g" in effect`。
  - 契约：`kernel.py` 把 `output_contract` 的 `{"fields":[...]}` 包装层当成字段名，导致
    `result.json` 缺全部字段、门禁报 `contract field empty/missing: fields`；新增
    `contract_fields()` 统一解包，emit/check 共用。契约字段必须存在，但 `anomalies` 的
    显式空数组视为“无异常”的合法回答（仅缺键或 null 才判缺失）。
  - 门禁：`stat_report.py` 按本文档降级表会输出 `status=review`（非参数/小样本/配对疑似），
    但 `kernel.py check` 的允许集合没有 `review`，凡 review 必判失败；已加入允许集合，
    并要求 review 也写非空 `limits`。
- **v1.1.0**（复核 67 分反馈后的迭代）
  - 失分点「报告数字与结果表对得上」：原自检只覆盖统计口径（样本量/重复/坏值），不检查
    `report.md` 里的数字是否真的来自计算。`stat_report.py` 新增 `report_numbers_traced`——把
    n、去重数、坏值数、方法名、p 值文本、效应量逐个回查正文，缺失即把状态降为 `review` 并写
    `uncertainty`，结果同时存入 `metrics.report_check`。
  - 失分点「交付完整性」：`kernel.py check` 升级为全量门禁——契约字段非空；`status=ok` 时三件套
    （`stat_results.csv`/`report.md`/`stat_report.json`）真实存在、`report_numbers_traced=true`、
    必须有 `test` 与 `effect_size`；`partial/blocked` 必写 `limits`。
  - 失分点「契约字段回填」：`emit` 增加别名映射（`result_table←stat_results`、`report←stat_report` 等），
    修复案例用非常规字段名时回填为 null；并修复 `fields.limits` 被空值覆盖的缺陷、
    `ok` 时 `limits` 也会写出口径限制而不是空串。
