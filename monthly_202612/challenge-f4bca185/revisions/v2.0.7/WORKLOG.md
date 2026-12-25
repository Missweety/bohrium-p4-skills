# WORKLOG（challenge-f4bca185 文献数据清洗与标准化）

本轮目标：把一个只有入口脚本的目录补成完整可交付 Skill 包，并让入口在真实执行下产出
"清洗表 + 变更记录 + 待确认清单"三件产物，同时把拒绝路径写清。

## 1 现状盘点

- 原始目录只有 `scripts/main.py`（约 950 行）：规则库、单位引擎、清洗核心、去重/冲突、报告齐备。
- 缺 `SKILL.md`、`README.md`、`WORKLOG.md`、`GITHUB_URL.txt`、`references/blocked-reasons.md`、
  `eval/`、`examples/`、`templates/`、`scripts/pack.py`。

## 2 实测发现的入口缺陷（先跑再改）

用 5 行合成记录直接跑入口，得到 `rows_out=0`、`pending_by_code` 里 3 条 `value_not_numeric`：

| 现象 | 根因 | 处理 |
|-|-|-|
| 清洗后一行都没有（`rows_out=0`），但 `changes` 有 8 条 | 逐行清洗循环构造了 `out` 却从未 `cleaned.append(out)` | 补一行 `cleaned.append(out)`（最小修复，不动清洗逻辑） |
| `158.3 mAh g-1` 被判 `value_not_numeric` | `parse_cell` 把单位里的指数 `-1` 当成第二个读数 | 新增 `_is_unit_exponent`，前一个字符是字母或 `^_]}/·*` 时不当读数 |
| `mA cm-2`、`Wh kg-1` 单位解析为 `None` | `_resolve_symbol` 拿带指数的 token 去做前缀匹配（`m-2` 不在符号表） | 前缀匹配改用去掉指数后缀的 `stem` |
| `mAh g-1`（空格分隔复合单位）解析失败 | 解析前把空格直接删掉，`mAhg-1` 无法拆项 | 空格按乘号处理（`\s+ -> *`），与 `mAh/g`、`mAh·g⁻¹` 等价 |
| blocked 只有 `missing_keys`/`invalid_keys`，没有统一拒绝码 | `blocked()` 未写 `reason.code` | 新增 `reason.code`，并区分 `case_dir_missing`/`case_json_missing`/`case_json_unparsable`/`input_keys_missing`/`field_spec_invalid`/`target_column_absent` |

修复后同一夹具：`rows_out=5`、`duplicates_merged=1`、区间两端保留、缺失不插值、文本列进待确认。

## 3 本轮新增

1. `SKILL.md` v2.0.0：七段契约（触发/输入/输出/一条命令/失败态/边界/自检），写明缺键即 blocked 且列出键名。
2. `references/output-contract.md`：5 个产物的字段表 + 一致性要求 + "以下字段未经官方样例确认"。
3. `references/blocked-reasons.md`：7 个拒绝码 + 12 个待确认码，逐行写触发条件与 detail 必须包含什么。
4. `eval/rubric.json` + `eval/metrics.py`：8 条检查（产物存在、表结构、原文保留、变更可追溯、待确认良构、
   单位归一、不跨来源合并、状态诚实），`metrics.py` 独立重算不 import 入口，全过退出 0。
5. `examples/selftest.py`：合成夹具 6 行（标注"合成"），正例 25 项断言 + 2 负例各 7 项断言，
   正例输出目录写 `run.log`、`journal.jsonl`、`result_snapshot.sha`。
6. `scripts/pack.py`（zip + sha256 + 文件数/单文件/总量核对）、`templates/checklist.json`（14 项）、
   `README.md`（复用/新写/未验证）、`GITHUB_URL.txt`。

## 4 本轮实测结果

| 步骤 | 命令 | 结果 |
|-|-|-|
| 语法 | `python3 -m py_compile scripts/main.py eval/metrics.py examples/selftest.py` | 通过 |
| 自测 | `python3 examples/selftest.py` | 39 项断言，0 项失败（正例 partial + 2 负例 blocked） |
| 复算 | `python3 eval/metrics.py --case … --out …` | 8/8 通过 |
| 打包 | `python3 scripts/pack.py` | 见 `dist/*.manifest.json` 的 `pass` 字段 |

## 5 已知边界（不在本轮解决）

- 语义级同义词归并（`LFP` vs `LiFePO4`）没做，只按 `key_fields` 精确判重。
- 电导率 `S cm-1` 的换算因子正确，但量纲标签沿用 `s`（时间），只影响 `canonical` 字符串。
- 平台真实 `case.json`/`result.json` 字段未与官方样例逐字对齐，已在 output-contract 末尾列出待确认项。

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

对照公开同类仓库（henrypoter/bohrium-skills 的 f4bca185-：audit 独立机检 + gain 对照）补强：

- 新增 `scripts/audit.py`：独立核对输入 sha256、产物齐全、行级闭包、列名与字段一致、changes 的 rule_id/row_id/换算公式、
  pending 计数与 by_code 求和、status 与 pending 一致性；发现篡改即退出码 1。
- 新增 `scripts/gain_tool.py`（measure/compare/inject）：同 case_id 且同 input_fingerprint（case.json 哈希）才比较，
  支持 claim 一致性校验。
- 新增 `examples/audit_gain_test.py`（10 项检查，含 3 种篡改）。

范围：仅修改隔离候选副本；未上传、未送评、未修改历史 ZIP。证据性质：本地合成对照与原始回归，不是官方成绩。

复现命令：

```bash
python3 examples/audit_gain_test.py
python3 examples/dedupe_identity_test.py
python3 examples/boundary_test.py
python3 examples/selftest.py
```
