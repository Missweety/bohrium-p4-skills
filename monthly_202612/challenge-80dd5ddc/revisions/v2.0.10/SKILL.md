---
name: cited-kb-qa
description: 在本地科研资料库（多目录、多格式、含重复副本与历史版本）上做可复核的问答：先盘点文件与版本关系，再按段落粒度多轮检索，答案里每条关键论断都绑定文件+版本+行号区间+逐字原文，冲突并列保留，知识库无覆盖时明确回答 not covered 并说明检索过什么、缺什么。用于科研知识库问答、资料核对、跨文档求证；不用于联网检索、凭题名补内容或生成预制答案。
version: 2.0.10
license: MIT
---

# 科研知识库问答：每个论断都能翻回具体文件、版本与段落

把一次问答拆成 **盘点 → 版本裁决 → 多轮检索 → 证据绑定 → 逐字核验 → 合成与缺证声明**。
核心主张：答案的正确性不取决于检索了多少文件，而取决于每个关键论断能否落到
`文件 + 版本 + 行号区间 + 原文片段`；库内没有依据时，必须说 not covered，而不是用常识补。

## 何时使用

触发：用户给出本地资料库（目录、若干 pdf/docx/md/csv/表格、Zotero 导出、含副本与 v1/v2），
要求"回答这个问题并给出处"、"这几个文件里怎么说的"、"哪一版是最新的"、"把依据列出来"、
"库里有没有提到 X"、"两份材料的说法对不上，按原文核对"。

不触发：需要联网检索或补充外部文献（本 Skill 只用给定材料，**执行期不联网**）；
只要一篇论文的章节笔记（走结构化笔记类 Skill）；只要文档解析版面（走解析类 Skill）；
要求"没有资料也能写出综述"。遇到这类请求先说明边界，再决定只做其中可做的部分。

## 输入

`/input/case.json`（回退 `./case.json`、`/app/input/case.json`）与同目录 `task.md`；材料在题面给定路径
（常见 `materials/`、`/input/files/`），可能含子目录、`metadata.csv`、`README`、版本说明与重复副本。
字段名不固定，**先读真实文件**：

| 语义 | 常见字段/文件 |
|-|-|
| 待答问题 | `question`, `task`, `query`, `questions[]` |
| 材料路径 | `materials`, `files`, `documents`, `corpus_dir` |
| 输出契约 | `output_contract`（字段全部回填，一个不能少） |
| 案例标识 | `case_id` |
| 元数据/版本说明 | `metadata.csv`、`versions.json`、`README*`、文件名中的 `v1/v2/final/日期` |

题面若限定范围（如"只用 2023 年后的版本"、"忽略草稿"），检索与引用都要遵守，并在 `limits` 说明。

## 执行流程（严格按序）

1. **契约**：`python scripts/kernel.py init --case /input/case.json --out work`
   → `work/contract.json`。抄下 `output_contract` 的全部字段与 `case_id`。
2. **文本索引**：`python scripts/kernel.py index --materials <材料路径...> --out work`
   → `work/evidence.json`（文件、sha1、可读性）+ `work/corpus.txt`。
   不可读（扫描件无文字层、加密、权限拒绝、二进制）标 `readable: false`，**不猜内容**。
3. **盘点与版本裁决**：`python scripts/kb_map.py --materials <材料路径...> --out work/kb`
   → `files.csv`（类型/大小/sha1/可读/时间/版本标记/重复组）、`versions.json`
   （字节重复组 + 同名变体组，含 `latest` / `superseded` / `basis`）、`chunks.json`（段落级，含行号区间）、
   `summary.json`。版本判定只依据文件名版本号/日期与 mtime，**不推测"谁改了什么"**。
4. **问题解析与检索计划**：把问题拆成 facets（对象 / 属性 / 时间或版本 / 比较关系 / 证据要求），
   每个 facet 写 2–4 个检索式（含同义词、缩写、单位写法、旧称），记入 `work/queries.json`：
   `[{"facet":"F1","terms":["去除率","removal efficiency"],"why":"..."}]`。
   检索式来自问题与库内实际用词（先看 `chunks.json` 的词形），不要凭领域常识造术语。
5. **多轮检索（多文档、多粒度）**：对每个检索式执行
   `python scripts/kb_search.py --index work/kb/chunks.json --query "<terms>" --out work/kb/hits_<n>.json --topk 8`
   → 命中带 `file` + `locator(L起-止)` + `snippet`。合并去重后登记 `work/search_log.json`：
   `{"facet":"F1","query":"...","matches":7,"kept":["C0031","C0042"],"empty":false}`。
   零命中也要记录（`empty: true`），它是"库内无覆盖"的唯一依据。命中不足时换同义词再检索，
   但**不得**为了凑数把无关段落当证据。跨文档至少覆盖：正文段落、表格/CSV 行、图注、脚注、
   README/版本说明（若问题涉及数据或版本）。
6. **证据表（留得住）**：写 `work/evidence_table.json`，每条：
   `{"id":"E01","claim":"...","source_path":"materials/x.md","version":"v2","locator":"L42-46","quote":"...","stance":"support|refute","kind":"document_statement|my_inference","basis":["E00"]}`。
   新任务增加 `evidence_schema_version:2`、`subject`、`metric`，并按问题增加 `group`、`timepoint`、`condition`；
   `claim` 是答案中的完整论断，不是 E01 编号。锚点须同时见于 claim 与 quote。同一事实可设 `fact_key`，
   冲突值共用 `conflict_group`；同研究多报告使用同一 `study_id`、不同 `report_id`，不可独立重复计数。
   `quote` 从 `chunks.json` / `corpus.txt` **逐字复制**（≥12 字符，不改写、不用省略号拼接）。
   `kind` 必须区分：文档原话 = `document_statement`；我据此推的 = `my_inference` 且必须有 `basis`。
7. **逐字核验**：把证据转成 `work/quotes.json`
   （复制完整证据数组，保留完整论断、原文、来源、行号和上下文，不要把 claim 换成编号，也不要覆盖 work/evidence.json），
   执行 `python scripts/quote_check.py --evidence work/quotes.json --corpus work/corpus.txt --out work/quote_check.json`；
   `not_verbatim` 必须改回原文片段或删除该条证据，**不得改原文以迁就引文**。`claim_not_supported`
   表示显式锚点、否定、条件、不确定性、方向或因果措辞不一致，必须修正论断或换用真正支持的证据；
   `my_inference` 缺 `basis` 也不能通过。JSON 损坏或证据项非对象时写结构化错误并退出 2。
8. **合成答案**：`work/answer.md`。每条关键论断一行内联标注 `[D03 · v2 · L42-46]`；
   D 编号与 `files.csv` 的 `rel_path` 一一对应（在 `work/labels.json` 登记映射）。
   段落结构固定：直接回答 → 分点依据（每点一句论断 + 一处引文）→ 版本/范围说明 → 冲突（如有）→
   not covered 项 → 不确定性与限制。
9. **冲突并列**：同一事实在不同文件/版本给出不同数值或方向时，两条都保留，共用
   `conflict_group`，写明各自文件、版本、行号与差异；**不合并、不取平均、不选"看起来更合理"的那个**。
   若题面要求"当前有效值"，引用 `latest` 版本并注明另有旧值。
10. **缺证声明（not covered）**：只有在（a）该 facet 的全部检索式 `empty`，或（b）命中段落明确
    只覆盖问题的一部分时，才写 `not covered`，并给出：检索过的检索式、覆盖的文件数、缺的是哪一部分、
    需要什么材料才能回答。区分三件事：**文档未提及** / **库内无此文件** / **文件不可读**。
11. **数字守恒**：把 `answer.md` 转 `work/answer_text.txt`（去掉 `[D03 · v2 · L42-46]` 锚点），
    `python scripts/kernel.py verify --text work/answer_text.txt --evidence-dir work --out work`
    → `unsupported_numbers` 应为 0。共享 kernel 对整串数字（如 `[3,5]`）可能误报，
    以 `quote_check.json` 与人工回查行号为准，并在 `self_check` 记录。
12. **产出**：写 `work/draft.json`（`fields` 覆盖契约字段），
    `python scripts/kernel.py emit --draft work/draft.json --contract-dir work --work-dir work --out /app/output`，
    再 `python scripts/kernel.py check --contract-dir work --out /app/output` 必须 PASS。`partial` 必须写 `limits`。
    `emit` 读取 quote_check 与 claims 的 verdict；任一非 pass 都强制 `status=partial`、写 limits 并非零退出，
    不得手工在 draft 中声明 ok 绕过。审计、检索日志、版本关系和文件清单会复制到最终输出。

## 领域规则表

### A. 引用与答案（评分核心）

| 规则 | 硬要求 | 反例（禁止） |
|-|-|-|
| 定位三要素 | 每条论断 = 文件 + 版本/副本组 + 行号区间（或 PDF 页 + 段序），三者齐备 | "根据资料显示"、"相关文献指出"、只给文件名 |
| 粒度 | 引用到能独立读懂的最小片段（一句到一段），不是整篇 | 一条引用覆盖全文；引文 300 字却支撑一个词 |
| 逐字 | `quote` 原样复制，不改写、不翻译、不用 `...` 拼接 | 把英文结论译成中文再当引文 |
| 主张/推断分离 | 文档说的写"文档表明"；我的结论标 `my_inference` 并给 `basis` | 把自己的推论写成"资料证实" |
| 一条论断一处证据 | 一个句子只放它能被直接支撑的内容 | 一句里塞三个无出处的数字 |
| 负结论 | "库里没有"必须附检索式、覆盖文件数、命中为空的记录 | "据我所知没有相关研究" |
| 冲突 | 并列 + 差异定位 | 只写"存在争议"而不给双方位置 |

### B. 资料组织（六个维度都要覆盖）

| 维度 | 做法 | 反例 |
|-|-|-|
| 文件类型 | `files.csv` 记 `ext`；PDF/表格/图片分别处理，不可读如实标注 | 把 .png 当作文本已读 |
| 元数据 | 只用文件中真实存在的字段（标题、作者、年份、状态）；缺失写 `null` + `uncertainty` | 按文件名猜作者与年份 |
| 目录层级 | 保留 `rel_path` 原样，不改写、不拍平 | 把 `data/raw/` 与 `data/derived/` 混成一堆 |
| 重复文件 | sha1 相同 → `DUP*` 组；不删、不合并，引用只引一份并注明副本 | 把副本当两份独立证据 |
| 版本差异 | 同名变体 → `VER*` 组，标 `latest`/`superseded` 与判定 `basis`；版本不同值不同则并列 | 默认最新版覆盖旧版；或反过来只引旧版 |
| 权限与来源 | 来源（题面给定路径/导出包）写进 `sources`；无权限或不可读 → `unreadable` + 原因 | 把读不到写成"文件里没有" |

## 硬性禁止

- 不联网检索，不引入材料之外的文献、数值、结论或"行业共识"。
- 不编造文件名、页码、行号、版本号、作者、年份、DOI、样本量。
- 不把 `not covered` 写成"没有相关研究"；不把"文件不可读"写成"文件未提及"。
- 不把多条文档的说法揉成一句无出处的综述句；不把自己的推断写成文档主张。
- 不修改 `corpus.txt` 或原文来让引文"匹配"；不改写 quote。
- 不提交预制答案；所有产物必须由本次实际读取的输入推导。
- 不在产物中写入个人绝对路径、账号或 token（路径用 `materials/...` 相对形式）。

## 输出

`/app/output/result.json`：`case_id`、`status`、`answer`、`structured`、`evidence`、`uncertainty`、`limits`；
题面 `output_contract` 若给出其他字段（如 `citations`、`not_covered`、`file_manifest`），**全部回填**，
缺字段视为未完成。`reading` 契约之外的附加字段建议：

| 附加字段 | 内容 |
|-|-|
| `citations` | `[{claim_id, source_path, version, locator, quote}]`，与 `evidence` 同源 |
| `not_covered` | `[{question_part, queries[], files_searched, missing}]` |
| `library` | `{files, readable, unreadable[], duplicate_groups, variant_groups, latest[]}` |
| `conflicts` | `[{group, claims[], locations[], difference}]` |
| `answer_scope` | 本次回答覆盖的 facet 与未覆盖的 facet |

落盘产物（`/app/output`）：

| 文件 | 内容 |
|-|-|
| `answer.md` | 人读答案，论断带 `[D03 · v2 · L42-46]` 锚点 |
| `evidence.csv` | `id,claim,source_path,version,locator,quote,stance,kind,basis` |
| `files.csv` | 文件清单（类型、sha1、可读性、版本标记、重复组） |
| `versions.json` | 重复组与变体组（`latest`/`superseded`/`basis`） |
| `quote_check.json` | 引文逐字核验结果（`verdict` 必须 pass） |
| `search_log.json` | 每个 facet 的检索式、命中数、保留段落、是否零命中 |

`status`：`ok`（问题全部有依据或已明确 not covered）、`partial`（部分 facet 未覆盖或部分文件不可读）、
`blocked`（材料缺失/全部不可读）、`refused`（请求超出给定材料范围）。

## 异常与降级

| 情况 | 处理 |
|-|-|
| 材料目录为空 / 路径不存在 | `blocked`；列出尝试过的路径；不生成猜测性答案 |
| 扫描件无文字层 | `unreadable`，`status: partial`；答案中说明该文件未参与证据，给替代路径（可读版/OCR 结果） |
| 文件加密或权限拒绝 | 记 `error` 摘要与文件名，不计入"未提及"，进 `uncertainty` |
| 同名但内容不同（非字节重复，版本归属无法判定） | 按疑似变体并列，标各自 sha1 与差异行号，`uncertainty` 记"版本关系不确定" |
| 多版本数值冲突且题面问"现在是多少" | 引 `latest` 并注明旧值位置；题面问历史则按时间引用 |
| 检索零命中 | 记录 `empty: true`，换同义词再试一轮；仍为零 → `not covered`（不得用常识补） |
| 证据只覆盖问题的一部分 | 分别回答已覆盖部分 + `not_covered` 明细，不把部分答案说成完整答案 |
| 库内出现互相矛盾的两段原文 | `conflict_group` 并列，`uncertainty` 写位置与差异，不裁决 |
| 预算不足（64 请求 / 900s / 16k tokens） | 先落盘 `files.csv`、已完成的 facet 与证据，`partial` + `limits` 列未完成项 |
| python 不可用 | 手工按行号核对并说明降级方式；不得省略定位 |

## 改动记录

1.1.0 修复 `readable` 判定：原以「抽取文本是否以 `[` 开头」判断不可读，会把 JSON 数组、以 `[Draft]` 开头的 md 等真实可读文件误标 unreadable 并整篇排除出 `chunks.json`（检索静默丢失证据）；现只按抽取器显式不可读标记判定。修复 `quote_check.py`：原仅在整份 corpus 中做子串匹配，引用取自 A 却标为 B 也会判 ok；现按 corpus 的 `===== FILE: ... =====` 分段落到声明的 source_path，新增 `source_mismatch` / `source_not_in_corpus`，并核对声明行号区间（`locator_ok`）。

## 文件说明

- `scripts/kernel.py`：`init / index / verify / emit / check`（仅标准库，复用共享骨架）。
- `scripts/kb_map.py`：盘点、sha1 去重、同名变体版本分组、段落级分块（行号区间）。
- `scripts/kb_search.py`：在段落索引上做 IDF 加权检索，输出带 `file + L起-止 + snippet` 的命中。
- `scripts/quote_check.py`：引文逐字核验（容忍换行、连字、软连字符）。
- `references/answer-grounding.md`：引用格式、not covered 判据、推断标注、冲突写法与反例。
- `references/library-rules.md`：清单字段、去重/版本/权限判定规则与反例。
- `references/output-contract.md`：默认输出字段（`reading` 契约 + 本题附加字段）；题面契约优先。

## 最小调用示例（示例，不是正式案例结果）

```bash
python scripts/kernel.py init --case /input/case.json --out work
python scripts/kernel.py index --materials /input/materials --out work
python scripts/kb_map.py --materials /input/materials --out work/kb
python scripts/kb_search.py --index work/kb/chunks.json --query "去除率 removal efficiency" \
    --out work/kb/hits_1.json --topk 8
# 依据 hits 写 work/evidence_table.json、work/quotes.json、work/answer.md、work/draft.json
python scripts/quote_check.py --evidence work/quotes.json --corpus work/corpus.txt \
    --out work/quote_check.json
python scripts/kernel.py verify --text work/answer_text.txt --evidence-dir work --out work
python scripts/kernel.py emit --draft work/draft.json --contract-dir work --out /app/output
python scripts/kernel.py check --contract-dir work --out /app/output
```

示意输出（片段，示例）：`files.csv` 报 `files=9 dup_groups=1 variant_groups=1`；
`hits_1.json` 命中 `C0031 materials/notes_v2.md L42-46`；答案句
"pH 6.0 时去除率 88.6% `[D03 · v2 · L42-46]`"，`quote_check.json` 报 `verdict=pass failed=0/12`。

## 触发场景

- "这几份材料里 X 是多少 / 怎么说的，给出处" → 带 `文件 + 版本 + 行号区间 + 逐字引文` 的答案。
- "哪一版是最新的 / 两份材料说法对不上" → `versions.json` 的 `latest`/`superseded`/`basis` + 冲突并列。
- "库里有没有提到 Y" → 有就给命中段落，没有就写 `not covered` 并列出检索式与覆盖文件数。
- 不触发：联网检索补充外部文献；单篇精读笔记；版面解析；没有材料也要求写综述。

## 输入

| 输入 | 必需 | 缺字段时的行为 |
|-|-|-|
| `case.json`（`case_id` / `question` / `materials` / `output_contract`） | 是 | 找不到 → `kernel.py init` 退出 1 并写 `status=blocked` 的 `contract.json` |
| 材料目录（`--materials`） | 是 | 不存在/为空 → `evidence.json.files=[]`，`status=blocked` |
| 不可读文件（扫描件、加密、二进制） | 否 | 登记 `unreadable` 与原因，不猜内容，`status=partial` |
| 检索式（每 facet 2–4 条） | 是（检索前） | 缺检索式 → 不产生命中记录，也**不能**声称"库内没有" |
| `draft.json`（`fields` + 顶层 `limits`） | 是（emit 前） | 缺契约字段 → `missing_contract_fields` 非空；`limits` 必须写在顶层 |

## 输出

| 产物 | 给谁看 | 关键字段 |
|-|-|-|
| `result.json` | 评审 / 下游 | `case_id`、`status`、`answer`、`evidence[]`、`uncertainty[]`、`limits` |
| `answer.md` | 人读答案 | 每条论断内联 `[D03 · v2 · L42-46]` 锚点 |
| `evidence.csv` / `work/quotes.json` | 复核引文 | `claim_id,source_path,version,locator,quote,stance,kind` |
| `work/quote_check.json` | 机检引文 | `verdict`、`results[].status`、`locator_ok` |
| `work/kb/chunks.json` + `hits_*.json` | 复核检索 | 段落行号区间、命中 `file + locator + snippet` |
| `work/kb/versions.json` | 复核版本 | `latest`、`superseded`、`basis` |
| `work/claims.json` | 复核数字守恒 | `unsupported_numbers[]`、`citations_not_in_sources[]` |

## 一条命令

```bash
python3 scripts/kernel.py index --materials /input/materials --out work
```

完整链（init → index → kb_map → kb_search → quote_check → verify → emit → check）见 README。

## 失败态

- `blocked`：找不到 `case.json`，或材料目录为空、全部不可读。必须写尝试过的路径与文件数。
- `refused`：请求超出给定材料范围（要求联网检索、要求预测未提供的数值）。
- `partial`：部分 facet 未覆盖、部分文件不可读、存在未决冲突。
- 引文不逐字成立：`quote_check.json:results[].status ∈ {not_verbatim, wrong_source, source_not_in_corpus}`，
  必须改回原文或删除该条，**不得为了让引文匹配去改原文**。
- 完整码表见 `references/blocked-reasons.md`。

## 能力边界

- 只用给定材料，执行期不联网；不引入材料外的文献、数值或"行业共识"。
- 不编造文件名、页码、行号、版本号、作者、年份、DOI、样本量。
- 不做 OCR：扫描件无文字层就登记不可读，不补造文字。
- 不做语义检索；词面匹配不到就写 `not covered`，不说"没有相关研究"。
- 不把推断写成文档主张：`kind=my_inference` 必须给 `basis`。

## 自检

```bash
python3 examples/selftest.py     # 1 正例 + 2 负例，真实执行八个步骤
python3 eval/metrics.py          # 8 项独立复算，全过退出 0
python3 scripts/pack.py          # zip + sha256 + 文件数/单文件/总量核对
```

## 本地复测 v2.0.4

核对回答时，数值、正负号与常用单位须共同匹配。CSV 和 TSV 按单元格读取，支持 dose_mg、loss_pct 等表头。

运行 kernel.py verify 后检查 claims.json 的 quantity_checks。match 为 null 时对照原文核实，未确认前不写入结论。匹配只给出首个候选文件与行号，须复核研究对象与指标。单位表见 scripts/quantity.py，不自动换算，未列单位与多层表头需手工核对。先运行 python3 examples/selftest.py，再使用 python3 examples/evidence_test.py 重跑 16 组合成案例。GITHUB_URL.txt 指向本版本。


## 复合单位核对

检查面积、体积和按体重及时间计量的结果时，逐项核对指数与分母。cm² 与 cm^2 视为相同写法，cm、cm² 与 cm³ 分开核对。CSV 中的纯数值沿用所在列末尾标注的单位，例如 dose (mg/L)。不自动换算单位。遇到单位混用、列头与单元格冲突或未收录的单位时，回到原表人工确认。运行 python3 examples/unit_test.py 复测。

## v2.0.6 论断支持与交付总闸

`quote_check` 在逐字、来源和行号核对后调用 `evidence_semantics.py`，对 v2 证据强制核对 `subject`、`metric`，
并按需核对组、时间和条件。它只判定显式字面一致性：来源为否定而结论为肯定、来源保留可能/条件而结论删除限定、
方向相反、相关被写成因果、推断无 basis，均不能通过。复杂同义表达和跨句推理仍需 Agent 回读，不将字面通过等同于完整语义证明。

零文件或全部不可读的索引现在为 `blocked` 并退出 1；部分不可读为 `partial`。空证据不自动等于 not covered，
仍需 search_log 记录问题 facet 的实际检索。`emit` 强制读取 quote_check/claims，交付 answer.md、审计、检索日志、
files.csv 和 versions.json。运行 `python3 examples/semantic_test.py` 复测正常、旧格式、not covered、错误归属、限定语、
冲突、多报告、缺材料和损坏 JSON。


## v2.0.7 分组与数值复核

对第二版证据格式中的直接陈述，逐条填写研究对象、指标和相关组别、时点。原文若为“A 组反应率 18%；B 组反应率 12%”，不可将 12% 写给 A 组。遇到 quantity_belongs_to_other_clause，请回查原句并拆分证据。若原文跨句省略主语，请人工确认后明确记录推断依据。脚本只识别部分分句与单位，不换算单位，也不能证明因果关系。

## v2.0.9 复核说明

跨行摘录需覆盖完整原句。例：引文从第 3 行延续到第 5 行时填写 L3-L5，不能只写 L3。核对报告中的 resolved_file、line 和 end_line。无来源、越界或残缺行号应回查，页码等非行号定位仍需人工确认。

### 同名文件与单位复核
材料目录有多个版本时，优先使用索引中对应版本的完整路径，不根据文件名猜测版本。例：当前报告写 4 mV，历史报告写 5 mV，引用历史数据时必须回到历史文件的实际行，并标明版本。无法消除路径歧义时请用户确认。表格数值同时记录列名、单位与来源行，不能把 5 nM 当作 5 μM；如需换算，另列原值和换算过程。

## v2.0.10 交付前复核

1. 将完整证据数组同时写入 quotes.json 和 draft.json 的 fields.evidence。保留相同顺序、字段及取值。若修改引文或来源，重新核验。
2. 令 fields.answer 与 answer.md 的正文相同。运行 verify 时允许去掉形如 [D03 · v2 · L42-46] 的内联标记，其他正文、数字和符号保持一致。更新索引后须在同一份 corpus.txt 上重跑两项校验。
3. 如果全部检索均无匹配，证据数组填 []，写明 not covered 及缺少的材料。search_log.json 填单条对象或数组，每条保留 facet、query、empty=true。若有命中但不足以作答，保留检索记录并报告 partial，写清 limits。
4. emit 发现校验缺失、正文变更或材料版本不一致时，会将成功声明降为 partial，在 self_check.delivery_issues 中记录原因。按提示重跑对应步骤，再用 check 比对最终交付文件和报告。若后续编辑了交付件，应回到草稿重新生成。
5. 运行 python3 examples/delivery_test.py 复核交付流程。记录内容摘要用于判断文件是否一致，不能判断完整语义、检索是否充分或作者身份。
