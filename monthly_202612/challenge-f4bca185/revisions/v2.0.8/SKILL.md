---
name: literature-table-cleaner
description: "把一批文献抽取记录清洗成可统计的数据表，同时交出行级变更记录（带规则编号与换算公式）与待人工确认清单。用于字段映射、单位/格式标准化、重复与冲突识别；任何无法确认的值留空并列入待确认，不插值、不猜值、不跨来源合并。"
version: 2.0.8
---

# 文献数据清洗与标准化

把"一张脏的抽取表"变成"可统计、可回查、可维护"的三件产物：清洗表 + 行级变更记录 + 待确认清单。
核心主张：**每一个被改动的值都要能沿 `row_id` + `rule_id` 回到输入行**；工具不敢确认的值单独列出，
不写进统计表冒充已确认数据。

## 触发场景

- 用户给出文献抽取结果（`case.json` 的 `rows` / 多来源表）并要求"统一字段名"、"换算单位"、
  "合并重复记录"、"标出缺失与异常"、"导出可统计的表 + 变更记录"。
- 用户要检查一批表里的复合单位（`mAh g-1`、`mA cm-2`、`Wh kg-1`）、数量级前缀（`mS/cm`）、
  区间值（`180 to 200`）、带不确定度值（`12.4 ± 0.3`）有没有被正确换算且原值可查。
- 用户要区分"重复记录"与"重复实验"，要一份可解释的合并建议与待人工确认清单。

不触发：需要从 PDF/图片里第一次抽数（本包只清洗已有抽取记录）；需要判断数值的科学合理性
（只做物理范围越界提示）；需要联网补数据。

## 输入

输入是**一个目录**，目录下必须有 `case.json`：

| 键 | 必需 | 说明 |
|-|-|-|
| `case_id` | 是 | 原样回填到所有产物 |
| `fields[]` | 是 | 字段定义：`name`、`value_from`（取哪一列）、`unit`（目标单位）、`precision`、`range`、`unit_from` |
| `rows[]` | 是 | 抽取记录，每行必须有 `row_id`、`source_id`（来源文献标识） |
| `key_fields[]` | 否 | 判断"同一对象"的键（如 `material`），缺失时只做整行去重 |
| `field_map{}` | 否 | 原始列名 → 规范字段名，未列出的列不猜映射，进 `unmapped_fields` |
| `dedupe_on[]` | 否 | 去重比较用的字段，默认全部字段 |
| `disable_rules[]` | 否 | 停用某些规则编号，用于复现/对照 |

字段缺失或非法时**直接 blocked**，并在 `reason.code` + `missing_keys`/`invalid_keys` 里写明缺哪个键
（例如 `missing_keys: ["fields"]`、`invalid_keys: ["fields[0].unit='furlong per fortnight'"]`）。
不读 `case.json` 以外的任何隐含配置，不按列名猜单位。

## 输出

写到第二个参数指定的输出目录：

| 产物 | 字段 | 给谁看 |
|-|-|-|
| `clean_table.json` | `columns`、`units`、`rows[]`（每格 `kind/value/low/high/uncertainty/unit/raw`）、`unmapped_fields`、`summary` | 直接拿去统计的人：列名与数据类型已统一 |
| `changes.jsonl` | 每行 `{row_id, field, rule_id, before, after, formula, note}` | 复核者：任何一个被改的值都能回到输入行与规则 |
| `pending.json` | `count`、`by_code`、`items[{row_id, field, code, detail, action}]` | 需要人工裁决的人：缺什么、为什么不敢确认、下一步做什么 |
| `report.md` | 规则命中统计、待确认表、未映射字段、口径说明 | 读报告的人 |
| `result.json` | `case_id`、`status`、`outputs`、`summary`、`rules_applied`、`issues`、`limits` | 平台与调用方：状态、产物清单、边界 |

`clean_table.json` 的每一格保留 `raw`（输入原文），换算后的值另存 `value`，原始记录不被覆盖。

## 一条命令

```bash
python3 scripts/main.py <case_dir> <out_dir>
python3 scripts/audit.py --case <case_dir> --out <out_dir> --json audit.json   # 独立一致性机检
python3 scripts/gain_tool.py measure <result.json> --case <case_dir> --out metrics.json
python3 scripts/gain_tool.py compare base_metrics.json cand_metrics.json --out gain.json
python3 scripts/gain_tool.py inject <result.json> --gain gain.json
```

退出码：`0` 全部字段成功、无待确认；`1` 已产出但有待确认项（`status=partial`）；
`2` 无法清洗（`status=blocked`，`result.json` 已写出，`outputs` 为空）。

## 失败态

| status | 判定 | 必须写明 |
|-|-|-|
| `blocked` | `case.json` 缺失/不可解析；缺 `case_id`/`fields`/`rows`；字段定义非法（单位解析不了、`range` 不是数字对、`precision` 越界）；目标列在一行里都找不到 | `reason.code` + `missing_keys` 或 `invalid_keys` + 具体键名；不产出 `clean_table.json` |
| `partial` | 有任何一个格子进待确认清单：缺失值、非数值、单位无法解析/量纲不符、同键不同来源、同键不同值、越界 | `issues[]` 每条含 `code`、`detail`（原文与字段）、`action` |
| `success` | 全部格子清洗完成且 `pending.count == 0` | `summary` 与 `changes` 计数 |

拒绝码全表见 `references/blocked-reasons.md`。**禁止**在 blocked 时补一张近似表，
也禁止把待确认值填成 0、均值或上一行的值。

## 能力边界

- 只处理 `case.json` 声明的字段；未映射列只上报，不改写、不丢弃原始数据。
- 不做插值、不做单位猜测、不做同义词的语义合并（同义名只在 `field_map` 里显式给出时归一）。
- 不跨 `source_id` 合并：同键同值但来源不同时只标记 `same_key_different_source` 并进待确认。
- 不判断数值的科学合理性；物理范围越界只上报，不删行。
- 不生成"最终统计结论"（均值/显著性），只保证表可用。

## 自检

```bash
python3 examples/selftest.py                 # 1 正例 + 2 负例，真实调用 scripts/main.py
python3 eval/metrics.py --case <case_dir> --out <out_dir>
python3 scripts/pack.py                      # 打包 + sha256 + 资源上限核对
```

`examples/selftest.py` 用合成夹具（非正式案例），在正例输出目录写 `run.log`、`journal.jsonl`、
`result_snapshot.sha` 三件证据；负例断言 `status=blocked` 且拒绝码正确。

## 复核范围

区间下限大于上限或不确定度为负时，原文保留在待核对清单，不自动交换端点或去掉负号。支持 +/- 记法，明确报告的零不确定度可保留。复杂跨单位区间仍需人工核查。

运行 python3 examples/boundary_test.py 复测合成输入。GITHUB_URL.txt 指向当前版本。


## v2.0.8 复核说明

去重、冲突比较和单值越界判断使用换算后、显示舍入前的数值。不同来源的相同读数保留并提示复核，同一来源内独立找重复。分组字段缺失时标记 incomplete_identity。请结合原始精度、重复实验条件和来源判断是否合并。

### 数值边界核验
数值前的约数、上限和下限必须保留。若字段给出物理范围，先按未舍入的换算结果核查上下端点，再输出指定显示精度。对带 ± 的量，检查中心值加减报告误差是否越界，保留原值并列入待复核表，不推断误差是标准差、标准误或置信区间。

### 复核同源重复项
同一来源出现三条及以上等价记录时，各副本的 duplicate_of 应直接指向首条，首条的 merged_row_ids 列出全部副本。单位冲突、缺失或无法解析的记录保留原行，补齐证据前不参与数值合并。核对示例见 examples/chain_test.py。

来源或分组字段中的 N/A、unknown、未知、未提供等占位符无法证明两条记录相同。此时保留两行并记录 incomplete_identity，待核对原始资料。材料符号 Na 和字符串编号 0 仍有效。运行 python3 examples/identity_test.py 可复核。ITERATION_REPORT.md 与 iteration_results.json 仅记录 v2.0.6 的历史测试。
