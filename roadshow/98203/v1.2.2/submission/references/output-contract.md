# 运行与边界（1.2.2）

prepare产出sources.json、source-index.md、synthesis-template.json。protocol.question与criteria必需；每条criteria须有非空可判定定义，空定义直接失败并报条款ID。records为记录数组，有id、source_id与material_type；material_type∈title/abstract/title_abstract/fulltext，在筛选前冻结到每份来源和段落。source_id归一`./`、反斜杠与目录内绝对路径，原值留在source_id_original；对不上冻结材料的记录在prepare写failure、在assemble报`record source unresolved`。指定记录表优先，每文件一记录只是缺表时的明确降级。

需要独立研究数时在记录上标study_id，并把多份报告归并依据写入study_basis（注册号/同一队列/版本关联；题名近似只作待核线索）。全部纳入记录有study_id且多报告归并依据完整时才输出included_studies；缺study_id标`study_mapping=incomplete`，多报告缺study_basis标`basis_incomplete`并进入pending_review，两种情况都不推算独立研究数，included_reports仍按实际源哈希报告。

文本材料按UTF-8、UTF-8 BOM、UTF-16/32、GB18030探测，files[].extraction记录实际编码或提取引擎；PDF先pdftotext后pypdf。仅材料根目录控制文件被跳过并记入skipped，嵌套同名文件按补充材料入库。

synthesis-template.json的题录判定默认pending、fulltext默认not_applicable；只有改为include的记录才填fulltext四态。assemble产出中文review.md、证据矩阵、flow与结构化结果，并回显冻结问题、case_id、协议版本、条款定义与检索式；可用`assemble --case /input/case.json`按list/dict/逗号串/properties补齐output_contract字段，未映射字段填null并在contract_fields.unmapped列出。

## --support-check

每条实质结论（finding/comparison/inference/conflict）、研究空白、排除理由和纳入研究质量判断须带support块：judgment∈supports/contradicts/unclear、rationale、check、check_evidence。check可含population/intervention/comparator/outcome/unit/timepoint/condition；实质结论与研究空白至少要有前四项。check_evidence须与冻结材料逐字、定位和哈希一致，且属于允许来源。

门控顺序为：来源与引句核验 → check值与引句（去标点空格后）一致 → 对结论/研究空白，check值与正文声明（同口径）一致、正文数值均在引句中出现，且claim/gap的展示evidence与support.check_evidence一一绑定。judgment非supports、关键字段缺失、任一层不一致、正文出现引句没有的数值或两处引文未绑定，该条不进成稿，写入result.json的pending_review并在review.md「待复核」表列出；伪造核对引句或绑定错误来源为硬错误。研究空白通过后进入成稿与证据矩阵，basis_type显示为中文。

实质结论与研究空白还须填写direction_review：reviewer、rationale、quote_direction、statement_direction、quote_qualifier、statement_qualifier。方向枚举为increase/decrease/no_change/mixed/unclear/not_applicable；无效应方向的条目两边均填not_applicable。方向不一致、unclear/mixed或任一统计学不显著/不确定/条件性限定均转待复核。常见反向词和「未显著降低」「未降低」等否定限定有额外兜底，引句侧与正文侧均扫描，防止复核记录误填一致后直接接受。direction_review是复核者的独立判断记录，不代表程序已理解整句语义。

排除理由未通过支持门控时，不纳入title_excluded/fulltext_excluded，而纳入title_exclusion_pending/fulltext_exclusion_pending；排除原因汇总只统计确认排除。两类待复核均参与流程闭合。

## 轮次与交付

evidence.basis只是判定时的说明，程序以冻结的records.material_type与locator判断材料类型。--support-check下，第一轮排除/重复引用全文证据报`first-round decision cites full-text evidence/page`；材料类型未知或冲突也报错，避免把全文改称abstract绕过。全文排除只引题录/摘要会警告。旧接口`--systematic`不加--support-check时保留原轮次检查口径。

review.md包含研究问题、协议与检索、纳入证据与质量表、主题综合、研究空白与限制、中文筛选流程表、确认排除原因汇总和待复核表；流程、计数与表格由台账生成。脚本不替代科学语义与方法学判断：同义改写、否定语境、跨句推断及研究设计/统计方法仍需Agent或人工复核。

失败（坏JSON、缺必需字段、空语料、记录源不存在、输出落在输入目录内）统一退出码1；assemble遇空语料直接拒绝，不产出占位成稿。来源缺失、坏文件、扫描页、未知元数据、未取得全文逐条记录。

本地SMOKE、repro夹具与example-output均为合成输入回归。官方固定案例与基础Agent对照由组织方提供，未测增益不得填数字。成稿问题始终使用冻结protocol.question，不能用草稿question覆盖。
