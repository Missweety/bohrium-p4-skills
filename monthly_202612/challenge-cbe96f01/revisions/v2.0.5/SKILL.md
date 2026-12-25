---
name: citation-fact-audit
description: 逐条核验论文事实与引用支持，绑定稿件和来源原句、版本与页段定位，生成有严重度及修订建议的审查报告。
version: 2.0.5
---

# 引用与事实核验

版本 2.0.0

## 触发场景

- “核对稿件里数值和引用” → 双侧证据、数值与单位对照、问题清单。
- “这条引用支持因果结论吗” → 拆分论断，核对原研究设计和适用对象，给支持程度与修改句。
- “来源拿不到，能先审吗” → 交可核部分、缺材料清单及待核边界。

输入为稿件与可取得的引用原文、元数据或数据库记录。输出直接给逐项审查单，示例是“稿件称干预导致改善；被引文献为横断观察。建议改为关联表述并列明证据条件”。

## 输入

- 运行时目录：`/input/case.json`（键名支持 `case_id`/`caseId`/`id`）、`/input/task.md`、素材目录内的稿件与被引原文（`.pdf`/`.docx`/`.txt`/`.md`/`.tex`/`.csv`/`.bib`/`.ris`）。
- 只读真实文件：PDF 用 `pdftotext -layout` 分页，DOCX 读段落，纯文本按段落切分；`case.json` 缺失时 `case_id` 只能为 `null`。
- 缺字段的行为：无 `output_contract` 时按本包默认字段输出，并在 `limits` 注明“契约缺失”；缺素材时**不猜内容**，走 `input_no_readable_material` 拒绝路径。

## 输出

| 产物 | 给谁看 |
|---|---|
| `result.json` | 平台：`status`/`uncertainty`/契约字段；作者：`findings` 逐条可回复 |
| `validation.json` | 复核人：哪些 finding 被拒、为什么 |
| `review-report.md` | 作者与编辑：优先序、原句、严重度、可直接替换的修订句 |
| `evidence.json` | 复核人：段落级定位 + `sha256`，用于独立重跑 |
| `preparation.json` / `review-template.json` | Agent 自己：候选线索与待填模板 |
| `selfcheck.json` | 交付前门禁结果 |

字段与生成条件见 `references/output-contract.md`；拒绝码见 `references/blocked-reasons.md`。

## 一条命令

```bash
python3 scripts/audit.py prepare --input /input --out /app/work/audit
```

完整三段（prepare → 人工填写 reviewed.json → render → selfcheck）见 README。

## 同稿对照增益（v2.0.3）

```bash
python3 scripts/gain_tool.py compare base.json cand.json [--gold gold.json] --out gain.json
python3 scripts/gain_tool.py inject result.json --gain gain.json
python3 scripts/gain_tool.py verify result.json --base base.json --cand cand.json [--gold gold.json]
```

- `compare`：按 facet + 证据引文对 findings 求 new / lost / shared；有 gold（平台提供的期望问题列表）时实算
  hit_rate / precision / recall / fpr，**无 gold 一律 null**；不同 case_id 判 `input_mismatch`。
- `inject`：把 gain 块与计算命令写入 result.json；`verify`：重算并与 result.json.gain 逐项比对，
  不一致返回 `gain_fabricated`（退出码 1）。

## 失败态

- `failed`：没有任何可读材料、`evidence`/`review` 读不出、或素材在 render 前被改写（`source_changed`）。必须写明缺哪个文件、哪个路径、哪条异常原文，并留下 `preparation.json`/`failure.json`。
- `partial`：结构已成立但有未完成项——facet 为 `not_checked`/`unable_to_determine`、有 finding 被 `validation.rejected`、或契约字段被保留为 `null`。必须逐条写出未完成原因。
- 判定依据只有证据：引文不是所引段落原文即进 `rejected`，不得降级成“大致相同”。

## 能力边界

- 不做文献检索、不做数据库/出版商在线核验、不判断研究结论的学术价值。
- 不替代作者对结论的判断；脚本只验证“引文逐字存在 + 来源版本一致”，语义是否成立由 Agent 负责。
- 不解析扫描页文字（无 OCR 回退）；图片、公式、版式只标记“需视觉核验”。
- 不润色全文、不代写审稿意见、不做投稿决策。

## 自检

```bash
python3 examples/selftest.py   # 1 正例 + 2 负例，真实调用入口，打印“N 项断言，M 项失败”
python3 eval/metrics.py        # 按 eval/rubric.json 独立复算，全过退出码 0
```

## 核验次序与误报控制

1. 先通读真实全文与图表，拆出原子论断。每条记录对象/干预或暴露/比较/结局/方向/幅度/时间/适用范围及所引编号。保留原句与句内位置。用 citation ledger 记录哪些已核、缺原文、未查，避免只查摘要。
2. 用正文引用、文末书目和原始文件绑定被引条目。DOI、题名、作者、年份逐字核对；唯一 DOI 不证明当前作者题名正确。材料有多个版本时列版本日期和差异。网络可用且任务许可时查询出版商、更正或撤稿权威记录并保存访问日期与结果。查不到状态写未核验。
3. 将稿件句与所引来源中的真实主张逐分句比较。全文、摘要、题名的证据粒度分别记录。来源支持对象但未支持数字、因果或外推条件时是 partial_support。已有明确相反证据才判 unsupported；缺全文用 unable_to_determine。unsupported/partial_support 必须提供稿件与被引来源两侧证据，修订建议给出不超出原文的新句。
4. 做摘要—正文—图注—表格的数字对照，统一单位前保留原单位。相同数字但分母、亚组、时间点不同不判冲突。样本量、效应量、区间、显著性分别核对，不用关键词相似度代替语义支持。
5. 对方法、逻辑、规范补六类覆盖记录。缺声明只报报告缺失，不能推定伦理违规、造假或未开展实验。保留已支持的论断作为误报控制检查。

## 验收

- 每个关键结论回到原稿原句及被引来源的具体段/图表。
- 支持程度、问题类型和严重度分别给出，建议含可直接编辑的修订句。
- 文献版本、来源可用性及未完成检查有记录。

## 执行与交付

Python 3.10+，无必装 Python 第三方包。PDF 文本抽取使用已有 pdftotext，DOCX 用标准库，扫描页按现场工具渲染或 OCR 并核对数字。依赖不可用时记录具体文件、页和限制。读完整 /input/case.json、任务和 environment/resources.yaml（存在时），从实际声明找到稿件、被引原文、补充材料和数据。清单相对路径从清单目录解析。正式案例只在运行时取得。

用实际材料目录生成证据索引与待填审查单。`prepare` 把机器线索单独写入 `review-template.json` 的 `candidates`，**不会**写入 `findings`；候选只是定位提示，不是结论，也不得原样提交：

- 引用类：仅在书目编号可机械解析时列未匹配编号（最多 5 条）；书目为作者-年份或非方括号编号时只给一条 informational 提示，不得据此判条目缺失；材料无参考文献区（可能为节选）时同样只提示，不定性。
- 数值类：同句自称显著但 p>0.05；同一来源出现多个样本量 n；同一句三个以上百分比合计超过 100%。
- 来源类：正文（不含书目）出现撤稿、勘误/更正或预印本标识，需核对出版状态与版本差异。

Agent 核对原文后，把确认成立的线索改写为新 id 和自有 basis 再放进 `findings`，不采纳的线索丢弃；保留“需语义确认”字样或 AUTO-CIT-/CIT-/NUM-/SOURCE-META- 前缀的条目会被 render 和 selfcheck 拒绝。命令在任意 cwd 可用；本地运行时把 `/skills/weekly-skill` 换成 `$SKILL_DIR`：

```sh
python3 /skills/weekly-skill/scripts/audit.py prepare --input /input --out /app/work/audit
# 阅读 source-index.md 与原图，核对 candidates，填写 review-template.json 为 /app/work/reviewed.json
python3 /skills/weekly-skill/scripts/audit.py render --evidence /app/work/audit/evidence.json --review /app/work/reviewed.json --case /input/case.json --out /app/output
python3 /skills/weekly-skill/scripts/audit.py selfcheck --result /app/output/result.json --case /input/case.json --evidence /app/work/audit/evidence.json --out /app/work
```

`prepare`/`render` 在状态为 `failed` 时退出码 1，其余为 0；`selfcheck` 不通过退出码 1。`render --case` 会把运行时 `output_contract` 中脚本原生未映射的字段保留为 `null` 并记入 `uncertainty`，避免字段被静默丢弃，交付前须由 Agent 补全。

`selfcheck` 核验五件事：`result.json` 是否满足当前 `case.json` 的 `output_contract` 字段（含嵌套 `fields`/`required` 与列表写法）、每条 finding 的引文是否仍逐字存在于所引段落、六个 facet 是否都有覆盖记录、至少一个 facet 是否真的 `checked`、以及 `findings` 中是否残留未做语义确认的自动候选；`status=success` 时不允许仍有未查 facet。不通过时逐条列出原因。

交付前做完整性自检：六个 facet 都要有 `checked`（带真实证据）或写明原因的 `not_checked` / `not_applicable` / `unable_to_determine`；每条 finding 的 quote 必须逐字出现在所引段落；`validation.json` 的 rejected 要逐条修正后再交。若案例材料只有摘要或缺正文，明确写缺哪一文件、哪一页，不能把未读内容标成 checked。

每条 findings 包含 id、facet、judgment、severity、basis、action 和 evidence。每项证据包括 source_id、locator、quote、sha256，直接从 evidence.json 复制定位和哈希，摘录实际原文。quote 必须来自该文件该段，改变材料后重新建索引。judgment 可为 confirmed_error、evidence_gap、recommendation、supported、partial_support、unsupported、unable_to_determine；严重度 major/minor/informational。重要结论缺证据或影响核心结果为 major，局部可修报告问题为 minor，建议为 informational。具体解释后果，避免仅靠关键词或未发现某词就推定研究未执行该步骤。

checks 逐项覆盖 facts、citation_support、methods、statistics、logic、academic_norms。完成项用 checked 并带真实证据，not_applicable 写适用性原因；未读、资料缺失和无法判断分别用 not_checked 或 unable_to_determine 并说明。找不到问题时可 findings=[]，同时交有依据的检查覆盖记录。

第一成品为 /app/output/review-report.md 的可交办审查报告，并保存结构化 result.json 和实际引用的附件。核对 validation.json 的拒绝条目，修正来源绑定后再交。脚本原生 JSON 是通用审查格式；按当前 output_contract 调整所有字段、嵌套、枚举、指定文件名和 case_id，保留真实来源、状态、不确定性及修改记录。先保存诚实的部分结果，在 900 秒/64 请求内留时间完成成稿。遇到无正文、坏文件、缺引文或网络失败，用真实失败与待核项落盘。

references/output-contract.md 说明接口；references/example-output.md 给出合成示例，SMOKE.md 是已执行的本地回归。

## 改动记录

1.0.0 新建专项审查流程、双侧证据绑定、可读报告及异常回归。
1.1.0 增加基于真实段落的引用候选预填（缺书目/缺编号），并在 SKILL 中固化六 facet 完整性与逐字引用自检，降低“输出不完整”的风险；不改变人工语义判定边界。
1.2.0 增加数值一致性候选（显著性阈值、样本量冲突、互斥百分比超 100%）与来源状态候选（撤稿/勘误/预印本），新增 `selfcheck` 子命令按运行时 `output_contract`、逐字引文与六 facet 覆盖做交付前校验；所有自动候选仅作定位提示，语义判定仍由 Agent 完成。
1.3.0 修复 1.1/1.2 预填候选直接进入 `findings` 导致的假阳性：`prepare` 改写到独立 `candidates`，书目改为整段/多行解析并识别作者-年份与非编号著录（缺编号不再报“条目缺失”），p 值按比较符判断（p<0.05 不误报），百分比限定同句三条以上；render/selfcheck 拒绝未确认候选；新增 GBK 兜底解码、嵌套 `output_contract` 识别、按契约保留未映射字段、失败退出码 1 与“至少一个 facet 真检查”校验。
2.0.0 补统一规范：SKILL 增加触发场景/输入/输出/一条命令/失败态/能力边界/自检；新增 `examples/selftest.py`（1 正例 + 2 负例，30 项断言）、合成夹具、`eval/rubric.json` + `eval/metrics.py`、`references/blocked-reasons.md`、`templates/checklist.json`、`scripts/pack.py`、README 与 WORKLOG。`scripts/audit.py` 逻辑未改。


## v2.0.4 复核说明

显著性核查按句和分号分隔的分句匹配，支持科学计数法。每条提示保留原段落，供复核者确认具体结局和预设阈值。同一句含多种结局时仍需逐项核对。


## v2.0.5 复核说明

同一分句明确给出 α、alpha 或显著性水平时，优先使用该阈值。未声明时仅以 0.05 提示复核。对多个阈值、跨句限定、不同结局或多重比较，须人工回查分析计划。提示不等于统计错误。
