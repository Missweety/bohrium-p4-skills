# README（challenge-f4bca185 文献数据清洗与标准化）

本包只交 Skill 与脚本，不含任何预制的清洗结果；`clean_table.json`、`changes.jsonl`、`pending.json`
必须由运行时执行 `scripts/main.py` 生成。

版本 v2.0.0。入口 `scripts/main.py`（题面未指定脚本名，按约定取 `main.py`）。

## 怎么跑

```bash
python3 scripts/main.py <case_dir> <out_dir>       # 入口：清洗一批抽取记录
python3 examples/selftest.py                       # 1 正例 + 2 负例，真实执行
python3 eval/metrics.py --case <case_dir> --out <out_dir>
python3 scripts/pack.py                            # 打包 + sha256 + 上限核对
```

依赖：Python 3.9+ 标准库（`decimal`、`re`、`json`）。不联网、不读包外配置、无第三方包。

## 复用

以下部分沿用本包既有实现，未重写；本轮只在缺口处做最小修改（见 `WORKLOG.md`）：

| 模块 | 内容 |
|-|-|
| 规则库 | `R-001`…`R-014`，带 `priority`、`name`、`desc`，可用 `disable_rules` 单独停用 |
| 单位引擎 | 量纲表 + 数量级前缀 + 仿射温度换算；解析不了返回 `None`，不猜 |
| 清洗核心 | `clean_cell` 产 `Cell` + 变更记录 + 待确认项，原值存 `raw` |
| 去重/冲突 | 同源同值合并为 `duplicate_record`，跨来源只标 `same_key_different_source` |
| 产物 | `clean_table.json` / `changes.jsonl` / `pending.json` / `report.md` / `result.json` |

## 新写

- `SKILL.md`：契约入口（触发场景、输入、输出、一条命令、失败态、边界、自检）。
- `references/output-contract.md`、`references/blocked-reasons.md`：产物字段表与 17 个码的触发表。
- `eval/rubric.json`、`eval/metrics.py`：8 条可复算检查，独立重算，不 import 入口。
- `examples/selftest.py`：合成夹具 6 行，覆盖同源重复、跨来源同值、区间、科学记数、缺失、非数值、越界。
- `scripts/pack.py`、`templates/checklist.json`、本 README、`WORKLOG.md`。
- 入口最小修复：补 `cleaned.append(out)`（此前清洗行未落表，`rows_out` 恒为 0）；
  单位解析把空格当乘号（`mAh g-1`）、把指数与前缀一起解析（`mA cm-2`、`Wh kg-1`）；
  blocked 时补 `reason.code`。

## 未验证

1. **平台真实字段名未知**：只认 `case_id`/`fields`/`rows`/`key_fields`/`field_map`/`dedupe_on`/`disable_rules`；
   官方若用别的键名会直接走 `input_keys_missing`。
2. **未在平台 3 个固定案例上跑过**：本轮只在自造合成夹具上验证。
3. **`result.json` 字段集未与平台对齐**：本包为最小集，可能少于官方 `output_contract` 要求。
4. **同义物质名不自动归并**：只按 `key_fields` 精确匹配；"LiFePO4"/"LFP" 视为不同对象，需人工给映射。
5. **电导率单位量纲标注不精确**：`S cm-1` 的换算因子正确，但量纲标签沿用了 `s`（时间），
   只影响 `canonical` 字符串，不影响换算值；未做西门子特判。
6. **百分比与无量纲单位**：`%` 换算到 `1` 时保留 `unit` 为字段目标单位，未强制改写数值量级。
7. **多值单元格**（`12.4; 13.1`）只进待确认，不拆分、不取首个值。
8. **有效数字**只按 `fields[].precision` 量化，未按原文有效位推断。
9. **不做原始抽取**：PDF/图片里第一次抽数不在本包范围。

## 本轮可复核迭代（2.0.5）

去重键包含 raw 排版差异，1.0 与 1 不能按清洗后数值识别为同值。

已新增 1 个确定性探针，并保留原始回归。测试均为本地合成输入对照，不是官方评分或名次预测。

复现命令：

```bash
SKILL_ROOT=../../baselines/challenge-f4bca185 python3 examples/dedupe_identity_test.py
python3 examples/dedupe_identity_test.py
python3 examples/selftest.py
```


## 本轮可复核迭代（2.0.6）

- 新增 `scripts/audit.py`（独立一致性机检：行闭包/列名/规则编号/换算公式/pending 计数/状态一致）。
- 新增 `scripts/gain_tool.py`（measure/compare/inject，同 case_id + 同 input_fingerprint 才比较）。
- 新增 `examples/audit_gain_test.py`（10 项本地检查，非官方评分）。

```bash
python3 examples/audit_gain_test.py
python3 examples/selftest.py
```


## v2.0.8 复核说明

去重、冲突比较和单值越界判断使用换算后、显示舍入前的数值。不同来源的相同读数保留并提示复核，同一来源内独立找重复。分组字段缺失时标记 incomplete_identity。请结合原始精度、重复实验条件和来源判断是否合并。

来源或分组字段中的 N/A、unknown、未知、未提供等占位符无法证明两条记录相同。此时保留两行并记录 incomplete_identity，待核对原始资料。材料符号 Na 和字符串编号 0 仍有效。运行 python3 examples/identity_test.py 可复核。ITERATION_REPORT.md 与 iteration_results.json 仅记录 v2.0.6 的历史测试。
