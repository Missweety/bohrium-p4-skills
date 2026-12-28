---
name: reading-03-multi-document-comparison
version: 2.0.7
description: 多文档比较与整合。按共同字段逐篇提取原文和位置，生成来源可复查的比较矩阵，区分研究身份、条件差异、缺失信息与可以计算的差值。
---

# 多文档比较与整合

## 用途与适用条件

将同一研究问题的多篇论文落到同一套字段定义上，产出带逐格来源锚点、经可比性检验的比较矩阵/方法矩阵/整合报告，而不是单篇摘要。

**适用条件**：输入目录含任务说明与科研材料；材料为可抽取文本的 PDF/TeX/DOCX/Markdown，或含可解析的表格与图注。

**不适用**：扫描件无文本层、材料缺失、需联网检索、或要求生成新数据。此类按「异常处理」如实降级，不猜测。

## 先看工作单再运行

先读 task.md、case.json 和 comparison-workorder.json。逐项核实文档清单、文件路径、来源编号、待比较字段和 output_contract。工作单可以列出 common_fields 或 target_fields，也可在输入目录或 materials 下提供 target-fields.json。若只有自然语言要求，根据任务明确给定的字段和定义在工作目录建立字段表，调用时加 --fields /app/work/target-fields.json。字段表示例为 {"fields":[{"field_id":"contact_time","description":"接触时间及其单位"}]}。不能从文件名推断结果，也不要修改输入原件。

检查 answer 中的每个数值和比较条件，根据原文核实是否回答了提问。若来源给出了原始段落编号，在最终证据表中补充原始编号与脚本页节定位的对应关系。按任务核对研究对象、指标、单位、材料、污染物和样本预算，条件缺失时分列展示。程序生成的是逐项比较稿，语义判断、复杂归因以及题目要求的其他输出仍由调用者对照原文完成。

## 调用方式

```bash
python3 /skills/weekly-skill/scripts/run_case.py --input /input --output /app/output --work /app/work
```

运行后先查看 result.json 的 status 和 uncertainty，再对照 audit.json 检查必填字段。遇到 partial、缺失字段或来源不明时，逐篇回查 review_sheet.json 与原文，保留无法确认的单元格。

产物：`/app/output/result.json`（契约结果，含 `case_id`）、`/app/output/comparison_matrix.csv`（逐格比较表）、`/app/work/review_sheet.json`（紧凑复核表，供可选抽检）、`/app/work/docset.json`（逐文档页/节/句/数值/表/图注）、`/app/work/field_results.json`（字段表逐条结果）、`/app/work/comparison.json`（比较矩阵 + 可比性判定）、`/app/work/audit.json`（独立复核报告）。

### 多文档比较流程（本题核心）

1. 读 `/input/comparison-workorder.json`，取 `documents[].source_document_id` 与 `file` 的对应关系；文件缺失记入 `uncertainty` 而不是静默跳过。
2. 每篇文档独立抽取，再按**同一份** `target-fields.json` 逐字段取值；每一行都带 `source_document_id` 与 `document_file`。
3. 用 `scripts/compare_docs.py` 生成 `comparison_matrix`：`matrix`（字段 × 文档）、`rows[].relation`（agree / differ / unit_mismatch / single_source / none）、`comparability`（task / metric / units / material / pollutant / budget 六项）、`comparable_subset`、`conflicts`（含归因或 `unattributed`）、`unreported`。
4. 单位不同不换算、污染物不同不合并、样本量不同不合并统计；这些判断写进 `comparability` 并在 `uncertainty` 说明。
5. 同时写出 `comparison_matrix.csv`（每文档五列，分别为 value、unit、paragraph_id、study_id 和 report_id），便于逐格复核。

## 输入

/input/comparison-workorder.json（组织方修订 v2 指定的真实工作单输入）; /input/case.json（运行时实际输入）; task.md（题面，运行时实际输入）; 全部 supplied corpus documents（语料论文文档，每篇含 source_document_id 与段落编号）; environment/resources.yaml（资源与预装工具清单）

## 输出契约

`result.json` 必须包含 `case.json` 中 `output_contract` 声明的**全部**字段，外加 `case_id`、`status`、`sources`、`uncertainty`、`change_log`。字段集合以运行时契约为准，本 Skill 不硬编码字段名。

| 内容 | 本题落地 |
|---|---|
| 主结果 | 按题目字段表抽出的结构化结果（每个 field_id 一条） |
| 证据 | 每条结果的页码 / 段落 / 表格行列锚点 + 逐字引文 |
| 边界 | 未报告、冲突、抽取失败的字段分别标注，可人工接管 |

### 证据锚点规范

每个结论性字段都要带锚点，格式：

```
p.N            第 N 页（1-based，PDF 页序，非印刷页码）
sec.X          第 X 个章节单元
sent.K         该单元第 K 句
tab.M/row.K    第 M 张表第 K 行
cap.M          第 M 条图注/表注
```

锚点要细到**第二个人能独立抽查**：必须附**逐字引文**，且引文能在该锚点位置找到。

### 状态取值

`status` 只取 `success` / `partial` / `failed`。字段级状态区分：

- `reported` —— 原文确有对应内容，已附锚点与引文
- `not_reported` —— 原文未报告该字段。**不等于 0，不等于空字符串，不等于 null 充数**
- `source_conflict` —— 原文多处给出互斥内容，已列出冲突位置
- `extraction_failed` —— 材料不可读或抽取链路失败

### 逐项复核

先用 review_sheet.json 按文档编号和字段查找，再回到 docset.json 和相应原文。核实数字对应的实验组、条件及所用单位，优先检查冲突、未报告与低置信度字段。不可直接改写比较结论而保留旧矩阵。用 review_fields.py 和 --docset 复核后检查新结果与 CSV，若原文与说明有出入，保留原文并标记待核实。

### 交付纪律

- **每条 `reported` 的引文必须逐字包含 `value`**：value 不是引文的逐字片段就是错的。
- 仅在核实原文确未报告时判 `not_reported`，抽取不可靠时标记 `extraction_failed`，不要用近似句凑数；**字段缺失不等于 0**。
- 铁律：**猜出来的值不算抽取；引文逐字命中不等于语义正确。**

## 抽取口径

### 必须做

- 读取工作单与全部语料文档，构建 common-field comparison matrix
- 每个取值带精确的 source_document_id 与 paragraph_id
- 其余 6 条见 `resources/extraction_protocol.md`

### 禁止

- 单篇论文摘要不满足多文档比较要求
- 不得把不同数据集或不同染料/物质池化合并（do not pool unlike datasets or dyes）
- 其余 4 条见 `resources/extraction_protocol.md`

完整口径清单见 `resources/extraction_protocol.md`。

### 证据粒度要求

source_document_id + paragraph_id（单元格级锚点），并随值记录单位/数据集/指标口径

## 异常处理与失败态

遇到材料缺失、无法判断、冲突、部分完成、运行失败等情形，按对应状态如实标注，不得静默跳过或用推测值填充；
状态词表见 `resources/extraction_protocol.md`，拒绝/降级原因全表见 `references/blocked-reasons.md`。

| status | 判定 | 必须写明 |
|-|-|-|
| `failed` | 输入目录没有任何可读文档（等价 blocked） | `uncertainty.notes` 写 `no readable document in <dir> (documents=N …)`；不生成比较矩阵 |
| `partial` | 有产物但缺字段表、缺工作单文件、字段全部 `not_reported`、或复核告警 | `limits` 非空 + `fields.meta.extract_errors` / `uncertainty` 指出缺哪个文件、哪个字段 |
| `success` | 契约齐全、每格有锚点与逐字引文、可比性判定完成 | `contract_check.missing` 为空 |

## 自查与复算

```bash
python3 examples/selftest.py                      # 1 正例 + 2 负例，真实执行 run_case.py
python3 eval/metrics.py --out <输出目录> --case <输入目录>   # 独立复算 rubric，全过退出 0
python3 scripts/pack.py                           # 打包 + sha256 + 资源上限核对
```

## 能力边界

- 只做"同一研究问题下的字段对齐与对照"，不生成新的实验数据，不做元分析统计。
- 单位不同不换算、不同物质/数据集不池化合并；这些判断写进 `comparability` 与 `uncertainty`。
- 语义等价性脚本无法判定：脚本保证"有据可查"，是否答对需抽检。
- 扫描件无文本层时降级，不依据领域常识补写原文。

## 自查方法

```bash
python3 /skills/weekly-skill/scripts/audit_result.py --result /app/output/result.json \
    --case /input/case.json --docset /app/work/docset.json
```

确认契约齐备、锚点可定位、引文逐字命中、数值保真、状态诚实、边界三件套齐备、必填字段不为占位空壳（A10）。可核验指标与完整清单见 `resources/acceptance_checklist.md`。

## 限制与依赖

- 语义等价性脚本**无法**判定：脚本保证「有据可查」，是否答对由你抽检复核。
- 版式解析依赖 PDF 文本层；扫描件输出 `extraction_failed` 并说明人工接管位置。
- 跨页表格只能定位到「页 + 表 + 行」，续表行归属由模型判断并记入 `uncertainty`。
- 预算有限（64 次请求 / 900 秒），脚本一次成型，勿反复重跑全文抽取。
- 纯 Python 3 标准库，无第三方依赖、无网络请求；有 poppler 则版面更佳，缺失自动降级并在 `coverage.extraction.tier` 标注层级。词表见 `resources/field_lexicon.json`，方法见 `references/method.md`。

## 变更记录

| 版本 | 日期 | 改动 | 触发证据（真实运行） |
|---|---|---|---|
| 1.3.0 | 2026-11-25 | 多文档：按工作单逐篇抽取并生成 `comparison_matrix`（字段×文档、可比性六项、可比子集、冲突归因、CSV），每行带 `source_document_id` | 1.2.0 只抽取 `primary` 一篇，DOC-B 完全未读；`comparison_matrix` 输出 `{"status":"not_reported"}` 且 audit 仍 pass |
| 1.3.0 | 2026-11-25 | 单位白名单补 `mg/g`、`mg/L`、`g/L`、`ppm` 等比值单位 | `45.2 mg/g` 的 unit 被丢弃为 `None` |
| 1.3.0 | 2026-11-25 | 名称型取值清洗（去章节标题行 / 换行）与中文短语裁剪 | `adsorbent` 取值为 `"Abstract\nRice-husk"`；中文整行被当成取值 |
| 1.3.0 | 2026-11-25 | 否定式守卫：`was not tested/reported` → `not_reported` | `regeneration` 取到锚词本身（原文 "regeneration was not tested"） |
| 1.3.0 | 2026-11-25 | 概念词典补中文锚点（生物炭/投加量/去除率/等温线等） | 中文论文 9 个字段全部 `not_reported` |
| 1.3.0 | 2026-11-25 | 文本编码探测 `utf-8-sig → utf-8 → gb18030`，并记录 `encoding` | GBK 论文被按 utf-8 解码成替换字符，正文全坏 |
| 1.3.0 | 2026-11-25 | 修复文档首行正文被丢弃（`split_units`），单行文档不再为空壳 | GBK 单行文档 units 文本为空、sentences=0 |
| 1.3.0 | 2026-11-25 | `audit_result.py` 新增 `--docset` 多文档索引与 A10 占位/空壳检测 | 比较矩阵为空、`case.json` 损坏时仍报 success |
| 1.3.0 | 2026-11-25 | 0 个字段抽到 / `case.json` 不可解析时状态降级为 `partial` | 上述两情形原为 `success` |

## 本地复测 v2.0.4

比较同一指标时，冲突项须给出至少两条不同且分别命中原文的引句。

使用 scripts/review_fields.py 回写时，页码与章节并列提供则须同时匹配。被拒项保留原记录，查看 rejected 提示。仍须人工核对句序、单位、跨文件归属与冲突语义。先运行 python3 examples/selftest.py，再使用 python3 examples/evidence_test.py 重跑 14 组合成案例。GITHUB_URL.txt 对应当前版本。

## v2.0.6 逐文档复核

同一字段的取值分开复核。一次判定中给出 source_document_id 与 field_id，使用 --docset 传入提取生成的 docset.json。修改 DOC-A 的数值后，请同时核对 DOC-B 的原值、来源、JSON 矩阵与 CSV。遇到重复来源编号时先澄清归属。若同一字段有多份判定，分次处理，并将上一次的更新结果作为下一次输入。建议将 --out 放在独立目录，以保留上一份 CSV。

统计量或实验条件不同的数值，即使数字相同也应分别列出。若研究编号为空、为占位符或报告编号冲突，保留报告数量并暂缓计算独立研究数。脚本无法据此证明不同研究确实独立。最终解读前，仍需核对研究身份、实验设计与纳入标准。

运行 python3 examples/isolation_test.py 可复核合成案例，包括同名字段、重复编号、数值精度与零值导出。
