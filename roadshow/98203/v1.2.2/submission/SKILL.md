---
name: systematic-review-evidence
description: 执行冻结协议下的两阶段纳排、逐研究质量评价、证据支持判定与计数闭合，并生成可直接交付、带精确来源的中文系统性综述成稿。
---

# 系统性文献综述

版本 1.2.2

参评主件仍为 #98203 v1.0.0；`GITHUB_URL.txt` 仅标识该原版仓库。当前版本是本地评审后改进演示附件，未发布到该链接。

## 三种请求与首要成品

- “按预设问题做系统综述” → 检索协议、两轮纳排、质量评价、流程计数和可读综合结论。
- “核对筛选记录能否复跑” → 每题录唯一去向、排除理由条款、未取全文清单和闭合检查。
- “没有可合并数据怎么办” → 按设计/对象/结局做有依据的叙述综合，说明不能合并的原因。

## 五个环节

1. 拆研究问题为对象、暴露/干预、比较、结局、设计（按领域使用PICO/PECO/SPIDER等适用框架）。协议逐条给纳排定义和优先顺序。检索式按数据库、字段、布尔/短语/截词写可执行版本，记录平台、日期、时间/语言范围和实际返回量。仅给定资料集时只承诺该集覆盖，外部检索未运行写not_run，保留可执行策略，不伪造结果数。
2. 用实际记录表冻结输入身份。逐条题录筛选，再对合格报告做全文筛选，排除附具体criterion和原文依据。相同材料不同记录的重复可留标识关系，不把缺全文等同不相关。记录是否单人筛选，若确有独立第二遍则保留两套判断和分歧裁决。
3. 纳入研究按设计选合适质量/偏倚维度，逐维给依据。例如随机研究关注分配、偏离、缺失、结局测量、选择报告；观察研究关注混杂、选择和测量。不能在缺完整量表时宣称完成官方RoB评分。不以“质量高”代替依据。
4. 将结局定义、时间点、对照、效应量、区间、样本单位和偏倚整理到矩阵。合并前检查独立性、同试验多报告、效应方向和尺度；同数据不可重复计权。不满足条件时做分组叙述综合，列每组证据与不确定性。若计算合并效应，保存输入、模型、方差与敏感性分析的实际复算，不虚构统计量。
5. 成稿交代问题/协议、检索与筛选、质量结果、主题/结局综合、冲突与证据空白。流程区分 records（题录）、reports（纳入报告，按源哈希去重）、studies（独立研究，按 study_id 归并）；同一研究的预印本/期刊版/补充报告是不同报告、只计一次研究。流图中的每个数必须来自台账，不由模型重抄。

assemble 加 --systematic 强制核对纳入报告有逐维质量依据；再加 --support-check 强制每条实质结论/排除理由/质量判断有 support 支持判断，语义不清或冲突的结论落入待复核表、不进成稿。无候选或未得全文时交空证据综述与限制，不写普遍无效的结论。

## 验收

协议早于筛选且版本一致；逐记录去向与两阶段计数闭合；排除可回查；质量影响综述措辞；成稿实质主张只用纳入证据，空白限定在当前范围。

## 真实材料与执行

读完整 /input/case.json、task.md 和 environment/resources.yaml（存在时）。按实际研究问题、输入清单和 output_contract 工作。先写可操作的 protocol.json，再开始筛选，包含 case_id、question 和 criteria（条款ID→具体定义）；每条 criteria 的定义必须是非空可判定文本（字符串，或含 definition/text/description 的对象），空定义会在 prepare 阶段直接报错并指出条款ID。记录检索范围、语言/年份/全文限制、版本、改动原因。已有组织方协议优先，修改条件须留记录并重筛受影响条目。

先从题录/记录表整理 records.json，为对象数组，每条含 id、source_id、material_type 和实际给定的题名/作者/年份/DOI等元数据。material_type∈title/abstract/title_abstract/fulltext，在 prepare 时冻结进 sources.json 与 source-index.md，是筛选轮次检查的依据；不能在决定判定时用 evidence.basis 把全文改称摘要。source_id 是相对于真实材料目录的源文件路径；`./A.md`、反斜杠和目录内绝对路径会被归一为同一规范路径，`source_id_original` 保留原值。无法对应到已冻结材料的记录不会被静默接受：prepare 写入 failure，assemble 报 `record source unresolved`。一个文件可能关联多个题录，不能把文件数当研究数；需要区分独立研究时在记录上加 `study_id`，并把同一研究多份报告的归并依据写入 `study_basis`（注册号、明确的同一队列或版本关联；题名近似只作待核线索，不自动归并）。脚本据此在 flow 中另算 `included_studies` 并给出 `study_mapping_detail`；缺 study_id 时标 `study_mapping=incomplete`，多报告归并缺 study_basis 时标 `basis_incomplete` 并把研究归并列入待复核，均不给出确定研究总数。没有题录表时才省略 --records，明确以每文件一记录作为本地口径。元数据未知留空，不按文件名补科学事实。

```sh
python3 /skills/weekly-skill/scripts/synthesis.py prepare --input ACTUAL_CORPUS_DIR --protocol /app/work/protocol.json --records /app/work/records.json --out /app/work/review-sources
```

依赖 Python 3.10+ 标准库；PDF可用已有pdftotext，DOCX按段提取。source-index.md 包含原文和文件/物理页/段，sources.json冻结每份源哈希、协议哈希和全部记录。纯文本定位标 text/para，不假称印刷页。扫描、图表、复杂公式回原页，失败单列；必要时用现场OCR或数据工具恢复，保留原始页/文件关联。资源相对路径从清单目录解析。

根据下面本题流程填写 synthesis-template.json 为 /app/work/synthesis.json。所有实质论断是Agent读原文后的判断，附evidence数组，每条包括source_id、locator、quote、sha256，从sources.json取得实际定位和版本哈希。摘要、全文、题录的可得性分别记录。被排除/未取得材料不用于最终实质结论。

```sh
python3 /skills/weekly-skill/scripts/synthesis.py assemble --sources /app/work/review-sources/sources.json --work /app/work/synthesis.json --systematic --support-check --out /app/output
```

已有 /input/case.json 且其中带 output_contract 时，追加 `--case /input/case.json`，脚本按 list / dict / 逗号串 / properties 四种契约形态补齐字段：综述类同义字段复用 review.md，其余同义字段取 result.json 对应项；无法映射的字段填 null 并记入 `contract_fields.unmapped`，不编造值。

输出 review.md、evidence-matrix.json、flow.json、validation.json 和 result.json。review.md 与 result.json 回显冻结问题、case_id、协议版本、条款定义和检索式（protocol），他人可凭同一协议与来源哈希复跑。prepare 生成的 synthesis-template.json 中题录判定默认 pending、fulltext 默认 not_applicable；只有把 title_abstract 改为 include 的记录才填 fulltext 四态之一，其余保持 not_applicable（否则报 `fulltext state contradicts title decision`）。字段 decisions 指向每条 record_id，题录判定 title_abstract=include/exclude/duplicate/pending；只有include再做全文判定fulltext=include/exclude/unretrieved/pending，其余用not_applicable。排除给协议criterion和reason，重复给duplicate_of且不能成环。缺全文不自动当不相关排除。

sections 是 heading/claims 数组，claim含text、kind=finding/comparison/inference/conflict及evidence，并在 --support-check 下含 support。比较与冲突至少两份纳入来源。gaps区分 author_stated 与 corpus_bounded_inference，绑定原文并同样填写 support；有效研究空白进入成稿与证据矩阵，不一致或字段不全者进入待复核。limitations写有限材料、偏倚与未知。quality逐研究记录domain/judgment/basis/evidence，不能因正文出现p值就判高质量。

每条 evidence 可标 `basis`∈title/abstract/title_abstract/fulltext/other 作为说明，但程序以 prepare 冻结的 records.material_type 与 locator 判定材料类型。--support-check 下，第一轮排除/重复引用全文证据或物理页码会报错，材料类型未知或冲突也会报错；全文判定只引题录/摘要会警告。legacy 的 --systematic 调用保留原轮次检查口径。

support 块把「原句能否支撑判断」写成人可复核、程序可放行的结构化记录：`judgment`∈supports/contradicts/unclear，`rationale` 一句话解释，`check` 给人群/干预/对照/结局/单位/时间点/条件，`check_evidence` 绑定支撑判断的整句。实质结论与研究空白至少填写 population/intervention/comparator/outcome 四项；程序依次核对引句与 check、check 与正文声明（均按去标点空格后的字面一致性）、正文数值与引句数值，并要求 claim/gap 的 evidence 与 support.check_evidence 一一对应，防止证据矩阵换成另一段未核对引文。judgment 非 supports、关键字段缺失、引句与 check 不一致、正文与 check 不一致、正文出现引句没有的数值或两处引文未绑定时，该条不进成稿，落入「待复核」表并写进 result.json 的 pending_review。排除理由 unclear/contradicts 时只计拟排除待复核，不计确认排除；流程闭合把这类待复核单独计入。

实质结论与研究空白另须填写 `direction_review`：`reviewer`、`rationale`、`quote_direction`、`statement_direction`、`quote_qualifier`、`statement_qualifier`。复核者独立阅读完整引句和正文后记录方向；无效应方向的条目两边均填 not_applicable。程序比较两个方向，任何不一致、unclear/mixed 或统计学不显著/不确定/条件性限定均转待复核；常见反向词（如降低/升高）和「未显著降低」「未降低」等否定限定另有保守兜底，即使复核字段误填为一致也不直接放行。

这些检查只能发现记录缺失、来源绑定错误、字面不一致及已覆盖的方向/限定冲突，不能证明语义充分或科研结论正确；同义改写、未枚举的反义表达、复杂跨句推断和研究设计/统计方法仍需 Agent 或人工复核。

所有可读产物先落盘，核对validation再完善。review.md 是可直接交付的中文综述：研究问题、协议与检索、纳入证据与质量、主题/结局综合、筛选流程表、排除原因汇总、待复核表、研究空白与限制；筛选流程/排除汇总/待复核全部由脚本从台账生成，内部英文状态映射为中文，篇数不重抄。脚本校验只支持字面证据/结构/计数/支持记录，科学可比性与语义支撑由Agent核对并写入 support。最终按现场output_contract调整全部字段、嵌套、枚举、指定文件名、case_id，保留sources、uncertainty、pending_review、change_log和实际可读成稿。输出引用应指向存在的附件或原始材料，避免只交工作流。900秒/64次模型请求内留出定稿时间。

## 输入兼容与失败处理

- 文本材料与 JSON 按 UTF-8、UTF-8 BOM、UTF-16/32、GB18030 顺序探测；`files[].extraction` 记录实际编码或提取引擎，BOM 不进入引文。无 BOM 且非 UTF-8/GB18030 的编码回退 `utf-8-replace`，需现场核对。
- PDF 先试 pdftotext，失败或缺依赖时回退 pypdf；两者都失败时报告各自原因。无文字层扫描页保留 `empty_text_page`，需现场 OCR，不伪造内容。
- 只跳过材料根目录的 case.json/task.md/resources.yaml/README.md（记入 `skipped`）；子目录里的同名文件按补充材料入库，不会被静默丢弃。
- 坏 JSON、缺必需字段、空语料、记录源不存在、out 落在输入目录内等失败一律返回退出码 1，并在 stdout 给出带文件名/行列或记录ID的错误；assemble 的空语料直接拒绝，不产出占位成稿。

## 改动记录

1.0.0 新建专项成稿流程、协议/来源冻结、逐记录去向及证据矩阵。详细接口和边界见references/output-contract.md，完整合成示例见references/example-output.md。

1.1.0 输入兼容与可复核性：
- 文本/JSON 编码探测（UTF-8/BOM/UTF-16/GB18030），修复 GB18030/UTF-16 材料整份不可用、BOM 进入引文。
- 坏 JSON 报文件名+行列；所有失败路径退出码改为 1（此前一律 0）。
- records.source_id 归一（`./`、反斜杠、目录内绝对路径）并新增 `source_id_original`；无法对应材料的记录在 prepare/assemble 双向报错，不再静默成空来源。
- 只跳过材料根目录控制文件，嵌套 task.md/README.md 作为补充材料入库，根目录跳过项记入 `skipped`。
- PDF 增加 pypdf 回退与双引擎诊断，无 pdftotext 时仍能提取文字层。
- 空语料 assemble 直接失败；prepare 明确写出无可用段落。
- 协议 criteria 要求非空可判定定义（空定义报条款ID）；review.md/result.json 回显问题、版本、条款与检索式。
- 模板 fulltext 默认 not_applicable，避免与两阶段合约自相矛盾。
- 记录可带 study_id，flow 另算 `included_studies` 并标 `study_mapping`；新增 `assemble --case` 完成 output_contract 字段与 `deliverables`。
- 相同错误文案去重；证据 source_id 归一后再匹配。

1.2.0 证据支持判定、轮次纪律与直接交付（对应 #98203 评委反馈）：
- 新增 `assemble --support-check`：实质结论/排除理由/质量判断须带 support（judgment/rationale/check/check_evidence），程序核对存在性、来源绑定、版本与 check 值与引句一致性；judgment 非 supports 或 check 不一致 → 落「待复核」表、不进成稿。
- 证据可标 `basis`（题录/摘要/全文）；第一轮排除/重复引用全文证据或物理页码 → 报错；全文判定只引题录/摘要 → 警告。
- 记录可带 `study_basis`（归并依据），flow 给出 `study_mapping_detail`（每项研究的报告清单与依据）；映射不全标 incomplete 且不推算独立研究数。
- review.md 改为可直接交付的中文综述：中文筛选流程表、排除原因汇总、待复核表全部由台账程序生成，篇数不再由模型重抄，英文内部状态映射为中文；结构化产物与旧调用方式保留。

1.2.1 独立复测缺口收口：
- 实质结论和研究空白执行「引句→check→正文」三段核对；population/intervention/comparator/outcome 缺项或正文与 check 字面不一致均转待复核，不能用 supports 或删除 check 绕过。
- 修复有效研究空白触发 `list.append()` 双参数崩溃；研究空白与结论共用支持审查并进入证据矩阵。
- prepare 冻结 records.material_type，轮次检查不再信判定表中的 evidence.basis；把全文误标 abstract 仍会被拦截。
- 多份报告缺 study_basis 时 study_mapping=basis_incomplete，独立研究数转为待复核，仅保留确认纳入报告数。
- 排除支持判断非 supports 时新增 title_exclusion_pending/fulltext_exclusion_pending，区分拟排除与确认排除并纳入流程闭合。
- 独立复测补充：claim/gap 的展示 evidence 必须与 support.check_evidence 一一绑定；正文出现引句没有的数值时转待复核；review.md 输出纳入证据与质量表。否定语义与因果强度仍需人工复核。
- 随包提供 gen_fixtures.py、run_suite.py 和 16 个合成回归案例，断言上述行为与旧接口兼容性。

1.2.2 效应方向与否定限定：
- 新增 direction_review，由复核者从完整引句独立记录 quote/statement 方向与限定条件，程序核对一致性。
- 增加常见反向词和否定/统计学不显著限定兜底；「降低→升高」「未显著降低」及复核字段误填一致的反例均转待复核，引句侧与正文侧否定均检查。
- 回归扩展为21个候选案例+旧接口；明确 GITHUB_URL 仅对应 v1.0.0 参评主件，当前改进版为本地演示附件。
