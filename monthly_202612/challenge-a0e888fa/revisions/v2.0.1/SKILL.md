---
name: research-data-cleaner
description: 按数据字典与清洗工单逐字段清洗科研表格（缺失哨兵/近似重复/单位与编码/类型/异常值），每步写入规则表与变更日志并保留原始快照哈希，输出清洗表、可回滚副本、字段级质检报告与数字自洽自检。适用于带字段语义的聚合表或仪器导出表；不适用于统计建模、假设检验、缺失值插补或凭空补造数据。
version: 2.0.1
license: MIT
---

# 科研数据清洗与处理：给出结果，也保留每一步的计算依据

把"洗一遍表"拆成 **读字典/工单 → 快照 → 体检 → 规则表 → 分步执行（可回滚）→ 报告回读自检**。
核心主张：清洗后的每一行、每一个被改的单元格都能在 `change_log.csv` 里找到 before/after 与理由；
`dq_report.md` 里的每个数字都由脚本回读 `cleaned.csv` 重算，不手写。**异常值默认只标记不删除，
缺失值不插补**（除非题面规则明确要求且给出阈值）。

## 触发场景

触发：用户给出科研数据表（csv/tsv/仪器导出宽表/多表转录）并要求"清洗/整理/合并/去重/统一单位/
处理缺失与异常/出一份数据质量报告/给出可复核的清洗结果"，或题面带有数据字典、清洗工单、
字段级 QC 规则、output_contract。

不触发：只要求统计建模、假设检验、回归/方差分析；只要求画图（走图表 Skill）；只要求表格排版；
没有任何字段语义且用户拒绝提供字典时——此时只能做"结构画像"，先说明能力边界。

## 输入

执行时读取 `/input/case.json`（回退 `./case.json`、`/app/input/case.json`）与同目录 `task.md`。
数据文件、数据字典、清洗工单按 `case.json` 的 `materials`/`files`/`inputs` 或 `task.md` 定位，
**先打开真实文件看编码、分隔符、表头与前几行**，不按文件名猜内容。

开工前必须确认（找不到就写进 `uncertainty`，不许默认）：

1. **主键**：样品编号/时间戳/受试者 ID 中哪一列（或组合）唯一标识一条记录。
2. **字段字典**：每列的单位、量纲、合法范围、缺失与检出限约定（`-999`、`ND`、`<LOD`、空）。
3. **工单范围**：要求处理哪几类问题（缺失/异常/重复/格式/报告），以及明确禁止的动作（如"不得插补"）。
4. **输出契约**：`case.json.output_contract` 的字段名逐个记录，`result.json` 必须全部回填。

## 执行流程

1. **契约**：`python scripts/kernel.py init --case /input/case.json --out work`
   → `work/contract.json`（case_id、原始任务、output_contract）。契约字段一个都不能漏。
2. **材料索引**：`python scripts/kernel.py index --materials /input --out work`
   → `work/evidence.json` + `work/corpus.txt`；不可读文件如实标记，不猜内容。
3. **原始快照**：先算输入哈希并只读打开（脚本内完成），**任何后续步骤都不写回输入文件**。
4. **体检**：`python scripts/data_profile.py --input <数据文件> --out work`
   → `work/profile.json`：列类型、缺失率、唯一值、IQR 异常、整行重复。**只报告不处置**。
   同时人工核对：表头是否被编码破坏（`Î¼g/mL`、`Â`、`\ufeff`）、是否有脚注行/合并单元格残留、
   列数是否与字典一致（错列会让所有单位判断失效）。
5. **规则表**（决定"每个字段是否有依据"分）：把字典与工单落成 `work/cleaning_rules.json`，
   逐字段写 `field → rule → action → rationale`；无字典依据的字段只能 `keep` + 标记，
   并在 `uncertainty` 说明。规则模板与反例见 `references/cleaning-rulebook.md`。
6. **执行**：`python scripts/clean_pipeline.py --input <数据文件> --out work --key <主键> --rules work/cleaning_rules.json`
   → `cleaned.csv`、`rules_table.csv`、`change_log.csv`、`snapshot.json`、`clean_meta.json`。
   覆盖：表头与单位写法归一、缺失哨兵→空、主键归一化去重（保留首条并记录）、单位列归一。
7. **数值与异常**：`python scripts/flag_outliers.py --input work/cleaned.csv --out work --rules work/cleaning_rules.json`
   → 覆盖 `cleaned.csv` 并追加 `<col>_lod`（低于检出限）与 `<col>_flag`（异常方向）、
   保留 `cleaned_unflagged.csv` 回滚副本、追加规则与日志行、写 `outlier_meta.json`。
   `ND`/`<0.01` 只置空+标记，绝不并入缺失或写成 0；异常值**不改值、不删行**，物理上下限优先于 IQR。
8. **报告与自检**：`python scripts/make_dq_report.py --input <数据文件> --out work`
   → `dq_report.md`（字段级缺失前后/异常条数/动作/未决项）+ `draft.json`。
   脚本回读 `cleaned.csv` 重算行数守恒、缺失数、哈希，并额外核对：`change_log.csv` 里出现过的字段
   都有对应规则行、规则/日志里的字段都真实存在于输入表、`rules_table.affected` 是整数计数、
   每行日志都写了原因（`rules_cover_changed_fields` / `rule_log_fields_exist_in_input` /
   `rules_affected_is_count` / `change_log_has_reason`）。
   自检不过则 `status: partial` 并写 `limits`。
9. **产出**：把 `cleaned.csv`、`rules_table.csv`、`change_log.csv`、`dq_report.md`、`snapshot.json`、
   `cleaned_unflagged.csv` 复制到 `/app/output/`，再
   `python scripts/kernel.py emit --draft work/draft.json --contract-dir work --out /app/output`
   → `result.json`（回填契约全部字段 + case_id）。
10. **收尾**：`python scripts/kernel.py check --out /app/output --contract work/contract.json` 必须 PASS。
    门禁会核对：契约字段非空；`status=ok` 时五件套（`cleaned.csv`/`rules_table.csv`/`change_log.csv`/
    `dq_report.md`/`snapshot.json`）与回滚副本真实存在、`metrics.checks` 全为 true；`partial/blocked` 必写 `limits`。
    逐字段抽查 2 列以上：用源表独立复算缺失数/去重条数，与 `dq_report.md` 对齐；不一致回改脚本，
    **禁止改报告数字迁就结论**。

## 领域规则表

| 环节 | 默认规则 | 依据 | 反例（判为不合规） |
|-|-|-|-|
| 缺失识别 | 空、`NA/N/A/null/none`、`-`、`--`、`-999/-9999`、`ND`、`无` 统一为缺失；`<LOD` 单独标为"低于检出限"不并入缺失 | 字典/工单的缺失约定 | 把 `-999` 当真实浓度参与均值 |
| 缺失处置 | 默认**不填补**，只记录缺失率与位置；题面明确要求填补时才按字段语义选法并写理由 | "不插补"是本题硬约束 | 列均值填补，掩盖分组差异 |
| 零点语义 | 真 0（检出且为 0）与"未检测/低于检出限"分开保留 | 分析口径差异 | 把未检测写成 0 |
| 重复识别 | 按主键归一化（去空格、大小写、全半角、单位写法）后判重，保留首条并记录被删行号 | 主键即实体身份 | 只删整行完全相同的记录 |
| 单位统一 | 表头与单位列写法归一（`ug/mL`→`µg/mL`）；数值换算只在给出明确目标单位与因子时执行，保留 6 位有效数字并记录 | 量纲定义 | 混单位直接比较；换算后四舍五入到整数 |
| 类型/格式 | 数值列解析失败保留原值并标记，不猜；日期保留原格式并登记格式，不转文本丢信息 | 可逆性 | 把 `1.234` 转成 `1`；日期写成"第 N 天" |
| 编码 | 优先 UTF-8(BOM)，失败再 GB18030；替换字符 `�`/乱码列视为不可读，报告而不是猜 | 原始字节 | 强行按 UTF-8 解码导致列名乱码 |
| 异常值 | IQR(1.5) 或字典物理上下限，**标记不删除**；是否剔除由题面规则决定 | 高值可能是真实信号 | 静默删除 >3σ 的行 |
| 报告 | 数字由脚本回读结果表生成；含缺失前后、异常条数、重复组、动作、未决项 | 可核验性 | 手写"约 5% 缺失"与表不符 |
| 范围 | 只做清洗与质检，不做统计推断/总体推断/插值补点 | 本题边界 | 用样本均值推断总体并写进报告 |

## 硬性禁止

- 不修改、不覆盖输入文件；不删行、不改值而不留 `change_log` 记录。
- 不插补缺失值、不编造未提供字段的取值、不推算总体统计量（题面明确禁止）。
- 不把异常值直接剔除或盖帽；默认只加 flag，并在报告中说明影响。
- 不凭文件名或领域标签假设列含义；字段语义必须来自数据字典/工单/真实表头。
- 不手写报告数字；报告与结果表不一致时修脚本，不改数字。
- 不伪造运行状态、软件版本、行数或校验结果；无 pandas 也要能跑（脚本仅用标准库）。
- 不提交预制答案：所有产物必须由本次读取的输入推导。

## 输出

`/app/output/`：`result.json`（契约字段全回填 + case_id）+ `cleaned.csv` + `rules_table.csv` +
`change_log.csv` + `dq_report.md` + `snapshot.json`（原始哈希/编码/行数）+ `cleaned_unflagged.csv`
（回滚副本）。字段定义见 `references/output-contract.md`；无法确认项进 `uncertainty`，
未完成部分在 `limits` 说明。报告中的"未决"必须与 `uncertainty` 一致。

| 产物 | 哪个字段给谁看 |
|---|---|
| `result.json` | 平台：`case_id`/`status`/`limits`/`uncertainty`；下游：`result_table`/`rules_file`/`change_log`/`dq_report`/`data_snapshot` |
| `cleaned.csv` | 下游分析：清洗后的表（含 `_lod`/`_flag` 列，值未被删改） |
| `rules_table.csv` | 复核人：`field→rule→action→rationale→affected`，判断每条清洗是否有字典依据 |
| `change_log.csv` | 复核人：`row→before→after→reason`，逐单元格回滚 |
| `dq_report.md` | 作者/数据管理员：字段级缺失前后、异常条数、动作、未决项 |
| `snapshot.json` | 复核人：输入 `sha256`、编码、分隔符、行列数、主键 |
| `cleaned_unflagged.csv` | 复核人：异常标记前的可回滚副本 |

## 失败态

`status=blocked` 表示**没有产出可用清洗表**（空表、读不出、case.json 缺失）；`status=partial` 表示表已产出但有未决项（自检未全过、单位不明、疑似主键冲突）。两者都必须在 `limits` 写明缺哪个文件、哪个字段、哪条自检为 false。逐条见 `references/blocked-reasons.md`。

| 情况 | 处理 |
|-|-|
| case.json 缺失/字段无法识别 | `status: blocked`，列出缺失字段，不猜任务 |
| 数据文件为空/只有表头 | `status: blocked`，写明文件与原因，不生成空表冒充结果 |
| 编码乱码（`�`、`Î¼`）或多字节截断 | 依次尝试 UTF-8/GB18030；仍失败则标记该列不可读，报告不猜 |
| 全列缺失 / 单列全空 | 保留列并标 `empty`，不删列、不填 0；报告计入问题清单 |
| 主键缺失或主键冲突无法判定 | 退回整行精确去重，冲突样例入 `uncertainty`，请人工确认 |
| 单位不明 / 字典缺失 | 只做写法归一，不做数值换算；换算需求进 `uncertainty` |
| 数值列解析失败 | 保留原字符串并计数，不猜测替换 |
| 无 pandas/numpy | 全部脚本仅用标准库，功能不降级 |
| 超预算（900s / 64 请求） | 先落盘已完成的表与日志，`status: partial` + `limits` |
| output_contract 字段未知 | 按 `references/output-contract.md` 输出通用字段，并在 `limits` 注明契约缺失 |

## 能力边界

- 不做统计推断、回归、假设检验、缺失插补；不推算总体统计量。
- 不做图表；只产出清洗表、规则表、变更日志与质检报告。
- 不做跨表合并/主外键对齐（题面若要求多表，由 Agent 另写代码并保留连接前后计数）。
- 不解析二进制专有格式；无 pandas 也能跑（脚本仅标准库）。
- 不判断业务语义上的“对错”，只按字典/工单执行可回滚的机械清洗。

## 自检

```bash
python3 examples/selftest.py   # 1 正例（init→…→check 全链路）+ 2 负例，打印“N 项断言，M 项失败”
python3 eval/metrics.py        # 独立复算正例产物，全过退出码 0
```

## 文件说明

- `scripts/kernel.py`：init / index / verify / emit / check，仅标准库。
- `scripts/data_profile.py`：列类型/缺失/唯一值/重复行/IQR 异常画像，只报告不处置。
- `scripts/clean_pipeline.py`：表头与单位归一、缺失哨兵、主键去重；产出清洗表与两份日志。
- `scripts/flag_outliers.py`：数值解析、低于检出限标记、按规则换算单位、异常值标记；保留回滚副本。
- `scripts/make_dq_report.py`：回读清洗表重算并生成质检报告与 `draft.json`。
- `references/cleaning-rulebook.md`：字段级规则模板、判定顺序与反例。
- `references/output-contract.md`：默认输出字段；题面 `output_contract` 优先。

## 一条命令

```bash
python scripts/kernel.py init --case /input/case.json --out work
python scripts/kernel.py index --materials /input --out work
python scripts/data_profile.py --input /input/<data>.csv --out work
python scripts/clean_pipeline.py --input /input/<data>.csv --out work --key sample_id --rules work/cleaning_rules.json
python scripts/flag_outliers.py --input work/cleaned.csv --out work --rules work/cleaning_rules.json
python scripts/make_dq_report.py --input /input/<data>.csv --out work
cp work/cleaned.csv work/rules_table.csv work/change_log.csv work/dq_report.md work/snapshot.json work/cleaned_unflagged.csv /app/output/
python scripts/kernel.py emit --draft work/draft.json --contract-dir work --out /app/output
python scripts/kernel.py check --out /app/output
```

`work/cleaning_rules.json` 示例（示意，非案例答案）：

```json
{"key": ["sample_id"], "unit_column": "unit",
 "iqr_factor": 1.5,
 "unit_conversion": {"column": "value", "unit_column": "unit", "target": "mg/L"},
 "physical_bounds": {"value": [0, 100000]}}
```

示意输出：20 行 6 列输入 → 18 行（2 条同键重复删除）、`-999` 8 处转空、
`value_flag` 1 条 high，`dq_report.md` 行数守恒=True。

## 改动记录

- **v2.0.0**（2026-12-04，统一规范补齐）
  - SKILL 结构与段落补齐：`何时使用`→`触发场景`、`异常与降级`→`失败态`、`最小调用示例`→`一条命令`，
    新增输出字段归属表、能力边界、自检三段。
  - 新增 `examples/selftest.py`：真实跑 init→index→profile→clean→flag→report→emit→check 全链路，
    1 正例 + 2 负例（空表 blocked、门禁 artifact_missing），共 32 项断言。
  - 新增合成夹具 `examples/fixtures/`（10 行 5 列，含 `-999`/`NA`/重复主键/超物理上限值）。
  - 新增 `eval/rubric.json` + `eval/metrics.py`（13 条独立复算）、`references/blocked-reasons.md`（14 码）、
    `templates/checklist.json`（14 项）、`scripts/pack.py`、README 与 WORKLOG。
  - `scripts/*.py` 逻辑一行未改。
- **v1.1.1**（2026-11-23，iter1 实跑修复）
  - **报告数字与自身定义矛盾**：`make_dq_report.py` 的 `MISSING` 含 `nd`/`n.d.`，
    使 `missing_before` 把 `ND` 计入缺失，与本文档“`ND`/`<LOD` 单独标记、不并入缺失”矛盾；
    实测 `-999`+`ND`+`<0.01` 的列报 `缺失(前)=2`，而 `lod_counts=2`、`缺失(后)=1`。
    新增 `LOD`/`is_lod()`，缺失前计数排除低于检出限标记。
  - **短行 CSV 在报告阶段崩溃**：`clean_pipeline.py` 会把短行补到表头长度并成功清洗，
    `make_dq_report.py` 的 `read_table` 不补，逐列缺失统计 `r[i]` 直接 `IndexError`
    （同一文件“清洗成功、报告崩溃”）。改为与 `clean_pipeline` 一致补空字段。
  - **契约包装层导致字段全丢 + emit 假成功**：`output_contract` 为列表或 `{"fields":[...]}` 时，
    `kernel.py emit` 把包装层当字段名，`result.json` 没有 `cleaned_table/report/metrics` 等字段
    （`fields` 键里塞整块 draft），却打印 `missing_contract_fields=none`，`check` 随之报
    `status=ok without metrics.checks`。新增 `contract_fields()` 统一解包，emit/check 共用；
    空 `anomalies` 数组视为“无异常”的有效回答。
  - **去重日志 before/after 语义颠倒**：`change_log.csv` 的 dedupe 行原为
    `before="与 src_row_N 同键"`、`after="删除"`；改为 `before=key 值`、`after=已删除（保留 src_row_N）`，
    便于逐行回溯。
  - **干净表被误判 partial**：`rules_table_present` 用 `bool(rules)`，当输入无需任何改动时
    `rules_table.csv` 只有表头，自检判 False → `status=partial` 并写入 limits（实测 10 行干净表
    “rows 10->10 consistent=False”）。改为检查规则表文件存在（表头即有效产物），
    无改动的表可正常 `ok`。
- **v1.1.0**（复核 65 分反馈后的迭代）
  - 失分点「报告数字与结果表对得上 / 可核验性」：原自检只核对行数守恒，规则表与变更日志是否
    真的对应表和输入没有校验。`make_dq_report.py` 新增 4 项检查：规则表存在且覆盖每个原始字段、
    `change_log.before` 必须来自输入表、`change_log.after` 必须出现在清洗表；结果写入
    `metrics.checks` 与报告「规则/日志自检」行，任一不通过即 `status=partial`。
  - 失分点「交付完整性」：`kernel.py check` 升级为全量门禁——契约字段非空、`status=ok` 时
    五件套 + 回滚副本必须真实存在且 `metrics.checks` 全 true、`partial/blocked` 必写 `limits`；
    并修复 `fields.limits` 被空值覆盖的缺陷。
