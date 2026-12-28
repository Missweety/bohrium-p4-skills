---
name: systematic-review-evidence
description: 执行冻结协议下的两阶段纳排、逐研究质量评价与计数闭合，并生成带精确来源的系统性综述成稿。
version: 2.0.5
---

# 系统性文献综述

版本 2.0.5

## 三种请求与首要成品

- “按预设问题做系统综述” → 检索协议、两轮纳排、质量评价、流程计数和可读综合结论。
- “核对筛选记录能否复跑” → 每题录唯一去向、排除理由条款、未取全文清单和闭合检查。
- “没有可合并数据怎么办” → 按设计/对象/结局做有依据的叙述综合，说明不能合并的原因。

## 五个环节

1. 拆研究问题为对象、暴露/干预、比较、结局、设计（按领域使用PICO/PECO/SPIDER等适用框架）。协议逐条给纳排定义和优先顺序。检索式按数据库、字段、布尔/短语/截词写可执行版本，记录平台、日期、时间/语言范围和实际返回量。仅给定资料集时只承诺该集覆盖，外部检索未运行写not_run，保留可执行策略，不伪造结果数。
2. 用实际记录表冻结输入身份。逐条题录筛选，再对合格报告做全文筛选，排除附具体criterion和原文依据。相同材料不同记录的重复可留标识关系，不把缺全文等同不相关。记录是否单人筛选，若确有独立第二遍则保留两套判断和分歧裁决。
3. 纳入研究按设计选合适质量/偏倚维度，逐维给依据。例如随机研究关注分配、偏离、缺失、结局测量、选择报告；观察研究关注混杂、选择和测量。不能在缺完整量表时宣称完成官方RoB评分。不以“质量高”代替依据。
4. 将结局定义、时间点、对照、效应量、区间、样本单位和偏倚整理到矩阵。合并前检查独立性、同试验多报告、效应方向和尺度；同数据不可重复计权。不满足条件时做分组叙述综合，列每组证据与不确定性。若计算合并效应，保存输入、模型、方差与敏感性分析的实际复算，不虚构统计量。
5. 成稿交代问题/协议、检索与筛选、质量结果、主题/结局综合、冲突与证据空白。流程区分records、reports、studies，脚本flow统计的是records与纳入reports；独立研究数按实际提供的 study_id 另计。流图中的每个数必须来自台账。

assemble 加 --systematic，将强制核对纳入报告有逐维质量依据。无候选或未得全文时交空证据综述与限制，不写普遍无效的结论。

## 验收

协议早于筛选且版本一致；逐记录去向与两阶段计数闭合；排除可回查；质量影响综述措辞；成稿实质主张只用纳入证据，空白限定在当前范围。

## 真实材料与执行

读完整 /input/case.json、task.md 和 environment/resources.yaml（存在时）。按实际研究问题、输入清单和 output_contract 工作。先写可操作的 protocol.json，再开始筛选，包含 case_id、question 和 criteria（条款ID→具体定义）；每条 criteria 的定义必须是非空可判定文本（字符串，或含 definition/text/description 的对象），空定义会在 prepare 阶段直接报错并指出条款ID。记录检索范围、语言/年份/全文限制、版本、改动原因。已有组织方协议优先，修改条件须留记录并重筛受影响条目。

先从题录/记录表整理 records.json，为对象数组，每条含 id、source_id 和实际给定的题名/作者/年份/DOI等元数据。source_id 是相对于真实材料目录的源文件路径；`./A.md`、反斜杠和目录内绝对路径会被归一为同一规范路径，`source_id_original` 保留原值。无法对应到已冻结材料的记录不会被静默接受：prepare 写入 failure，assemble 报 `record source unresolved`。一个文件可能关联多个题录，不能把文件数当研究数；需要区分独立研究时在记录上加 `study_id`，脚本据此在 flow 中另算 `included_studies`（只依据实际映射，缺映射时标 `study_mapping=incomplete`，不猜）。没有题录表时才省略 --records，明确以每文件一记录作为本地口径。元数据未知留空，不按文件名补科学事实。

```sh
python3 /skills/weekly-skill/scripts/synthesis.py prepare --input ACTUAL_CORPUS_DIR --protocol /app/work/protocol.json --records /app/work/records.json --out /app/work/review-sources
```

依赖 Python 3.10+ 标准库；PDF可用已有pdftotext，DOCX按段提取。source-index.md 包含原文和文件/物理页/段，sources.json冻结每份源哈希、协议哈希和全部记录。纯文本定位标 text/para，不假称印刷页。扫描、图表、复杂公式回原页，失败单列；必要时用现场OCR或数据工具恢复，保留原始页/文件关联。资源相对路径从清单目录解析。

复制 synthesis-template.json 为 /app/work/synthesis.json，保留原有 case_id、protocol_sha256、manifest_sha256，再填写其余内容。所有实质论断是Agent读原文后的判断，附evidence数组，每条包括source_id、locator、quote、sha256，从sources.json取得实际定位和版本哈希。摘要、全文、题录的可得性分别记录。被排除/未取得材料不用于最终实质结论。

```sh
python3 /skills/weekly-skill/scripts/synthesis.py assemble --sources /app/work/review-sources/sources.json --work /app/work/synthesis.json --systematic --out /app/output
```

已有 /input/case.json 且其中带 output_contract 时，追加 `--case /input/case.json`，脚本按 list / dict / 逗号串 / properties 四种契约形态补齐字段：综述类同义字段复用 review.md，其余同义字段取 result.json 对应项；无法映射的字段填 null 并记入 `contract_fields.unmapped`，不编造值。

输出 review.md、evidence-matrix.json、flow.json、validation.json 和 result.json。review.md 与 result.json 回显冻结问题、case_id、协议版本、条款定义和检索式（protocol），他人可凭同一协议与来源哈希复跑。prepare 生成的 synthesis-template.json 中题录判定默认 pending、fulltext 默认 not_applicable；只有把 title_abstract 改为 include 的记录才填 fulltext 四态之一，其余保持 not_applicable（否则报 `fulltext state contradicts title decision`）。字段 decisions 指向每条 record_id，题录判定 title_abstract=include/exclude/duplicate/pending；只有include再做全文判定fulltext=include/exclude/unretrieved/pending，其余用not_applicable。排除给协议criterion和reason，重复给duplicate_of且不能成环。缺全文不自动当不相关排除。

sections 是 heading/claims 数组，claim含text、kind=finding/comparison/inference/conflict及evidence。比较与冲突至少两份纳入来源。gaps区分 author_stated 与 corpus_bounded_inference 并绑定原文。limitations写有限材料、偏倚与未知。quality逐研究记录domain/judgment/basis/evidence，不能因正文出现p值就判高质量。

所有可读产物先落盘，核对validation再完善。脚本校验只支持字面证据/结构/计数，科学可比性由Agent核对。最终按现场output_contract调整全部字段、嵌套、枚举、指定文件名、case_id，保留sources、uncertainty、change_log和实际可读成稿。输出引用应指向存在的附件或原始材料，避免只交工作流。900秒/64次模型请求内留出定稿时间。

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

## 触发场景

- "按 PRISMA 做一份系统性综述 / 证据综合" → 冻结协议 + 两阶段纳排 + 逐研究质量评估 + 计数闭合。
- "这批记录该纳入还是排除，依据哪条" → `screening[]` 每条给 `criterion` 与 `reason`。
- "结论能不能回查到原文段落" → `evidence-matrix.json` 每条带 `source_id + locator + quote + sha256`。
- "流程计数对得上吗" → `flow.json`（identified/screened/included）与 `validation.json`。
- 不触发：联网检索与数据库检索式执行；单篇精读；代写论文；无材料也要出综述。

## 输入

| 输入 | 必需 | 缺字段时的行为 |
|-|-|-|
| 材料目录（`--input`） | 是 | 空语料到退出 1（`status=failed`，`failures>=1`） |
| `protocol.json`（`case_id`/`question`/`criteria`/`search`） | 是 | 条款定义为空 → 退出 1 并点名条款 ID |
| `records.json`（`id`/`source_id` + 元数据） | 否 | 省略时以"每文件一记录"为本地口径 |
| `synthesis-template.json`（prepare 产出） | 是 | Agent 必须补 `decisions/sections/gaps/quality` |
| `--case`（`output_contract`） | 否 | 省略时按本包默认字段集出件 |

## 输出

| 产物 | 给谁看 | 关键字段 |
|-|-|-|
| `result.json` | 评审 / 下游 | `status`、`protocol`、`screening[]`、`flow`、`evidence_matrix[]`、`sections[]`、`uncertainty[]`、`deliverables[]` |
| `review.md` | 人读综述 | 回显问题、协议版本、条款定义、检索式 |
| `evidence-matrix.json` | 复核证据 | 每条主张的 `source_id/locator/quote/sha256` |
| `flow.json` | 复核计数 | `identified/screened/included/closed` |
| `validation.json` | 复核机检 | `passed`、`errors[]`、`warnings[]` |

## 一条命令

```bash
python3 scripts/synthesis.py assemble --sources work/review-sources/sources.json \
    --work work/review-sources/synthesis.json --systematic --out /app/output
```

`prepare` 必须先跑，完整两条命令见 README。

## 失败态

- `failed`：空语料、协议不可解析/条款为空、`--out` 落在输入目录内。必须给错误原文与退出码 1。
- `partial`：记录源未解析、引文与段落不符、flow 未闭合、质量评估不全。必须逐条列 `errors`。
- 缺全文（`unretrieved`）不等于排除；不得把未得全文写成不相关。
- 完整码表见 `references/blocked-reasons.md`。

## 能力边界

- 不联网、不执行真实数据库检索；只处理给定材料。
- 不把文件数当研究数（需要 `study_id` 时按它另算）。
- 不猜元数据；未知留空，不按文件名补科学事实。
- 不做科学判断与推荐，只做纳排、质量评估与证据组织。
- 空语料不给"普遍无效"的结论，只给空证据综述与限制。

## 自检

```bash
python3 examples/selftest.py     # 1 正例 + 2 负例，真实执行 prepare/assemble
python3 eval/metrics.py          # 14 项独立复算，全过退出 0
python3 scripts/pack.py          # zip + sha256 + 文件数/单文件/总量核对
```

## 本地复测 v2.0.1

全文纳入决定需通过来源、理由与质量评价核对。校验不通过或重复决定的记录转入全文待复核，保留原判断，不再以该记录支持正文和研究空白。相同内容的两个文件不能作为两份不同报告进行对比。是否真正支持结论仍需人工复核。

使用 python3 examples/source_test.py 重跑 12 组合成案例。GITHUB_URL.txt 指向当前版本。


## v2.0.3 分组与数值复核

对第二版证据格式中的直接陈述，逐条填写研究对象、指标和相关组别、时点。原文若为“A 组反应率 18%；B 组反应率 12%”，不可将 12% 写给 A 组。遇到 quantity_belongs_to_other_clause，请回查原句并拆分证据。若原文跨句省略主语，请人工确认后明确记录推断依据。脚本只识别部分分句与单位，不换算单位，也不能证明因果关系。

## v2.0.4 多组结果的限定语

同一段原文中若 A 组上升，B 组未上升，请逐组列出主张，使用 group 字段填写原句中的组名。程序仅在能唯一定位目标分句、其余分句明确指向其他组时分别检查否定词和不确定性。没有明确归属的全局限制仍需保留。运行 python3 examples/qualifier_test.py 复核。跨句指代、多终点与复杂修饰范围仍需人工核实。

## v2.0.5 从筛选决定回查原文

按本轮生成的模板填写，保留 manifest_sha256。冻结清单和草稿中的标识必须一致。若改过题录、段落、协议或材料，请重新 prepare，复核受影响的筛选决定。旧版清单和旧稿均无标识时可读取，但会提示重新冻结。此项检查能发现混用版本和意外改动，不能鉴别刻意同步重写的材料。

查看 review.md 中的筛选计数、排除理由、未取得全文与待复核记录、纳入证据与质量。排除缺少条款、依据或有效定位时，原决定留档并在对应轮次列为待复核。独立研究按实际提供的 study_id 归并，去除首尾空格。研究空白附原文位置，已接受的空白保存在 result.json 的 gaps 中。质量依据和纳排判断的科学合理性仍需人工复核。

运行 python3 examples/screening_test.py 复查合成案例。
