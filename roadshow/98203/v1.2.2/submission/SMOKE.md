# 正负冒烟

2026-11-21 实跑合成材料。

正向3记录/1重复/2纳入报告、流程闭合、可读综述与双源比较均PASS；伪造摘录、缺失筛选、协议版本变化、源内容变化均被拒绝；同目录坏JSON重跑覆盖旧成功。系统综述另测每研究质量依据不能引用别篇来源，PASS。

测试不是正式案例，示例与回链见references/example-output.md。

增量实跑通过：排除来源的论断/空白不进成稿或矩阵；同来源3条include记录只计2份独立源报告；草稿范围变更不替换冻结问题；输出到原材料目录被拒绝且原result.json字节保持。

2026-11-25 合成混编码材料回归（10份源/11条记录，明确为模拟数据）：

- GB18030记录、UTF-8 BOM记录、有文字层PDF、无文字层扫描PDF、DOCX、同名子目录md、不支持png同场：12份可读源入库，扫描页单列empty_text_page，png单列不支持；修复前GB18030整份报utf-8解码错误、BOM首字符为\ufeff、子目录同名文件两项被静默丢弃。
- 正向assemble（--systematic）：validation passed、flow闭合（11=1重复+1题录排除+9送全文；9=6纳入+1全文排除+2未取全文），included_reports=6、included_studies=5（study_id映射）。
- 负向仍被拒绝：伪造逐字引文、未筛记录、跨来源重复、缺质量依据、排除来源入论断、fulltext与题录判定矛盾、prepare后改源、坏JSON、空语料、输出落在输入内。
- 无pdftotext时G_text.pdf经pypdf提取，H_scan.pdf仍为0字符并单列。

2026-12-08 评委反馈落地回归（supportcheck-synthetic 夹具，5份合成源/5条记录，同一研究两报告 R1/R2→S1；v1.0.0 基线 vs v1.2.0 候选同输入对照）：

- 正常例：两版均passed；候选 flow 给 included_studies=1、study_mapping=record.study_id、study_mapping_detail{S1:[R1,R2]}，review.md 为中文流程表+排除汇总，无待复核。
- 真引文错结论：v1.0.0 passed 并把「儿童患者中死亡率降低30%」（实为成人队列）写进正文；候选 --support-check 把两条错误结论留到待复核表（一条 judgment=contradicts，一条 check 值「儿童患者」不在引句），不进正文。
- 轮次错置：R5 题录排除引 basis=fulltext → 候选报 `first-round decision cites full-text evidence/page: R5`，v1.0.0 不报。
- 研究身份不明：R2 去掉 study_id → 候选 study_mapping=incomplete、included_studies=null，不推算；v1.0.0 无研究计数概念。
- 缺全文：摘要40%数字用于结论 → 两版均拒 `claim uses excluded/unretrieved source`（保留原设计）。
- 伪造引文：两版均拒 `exact quote/locator mismatch`（保留原设计）。

以上 1.2.0 全部为合成输入回归，不代表官方固定案例结果或任何真实临床结论。

2026-12-09 独立复测缺口回归（v1.2.1，同一组合成源；repro/run_suite.py 共16个候选案例+旧接口，断言全部通过）：

- supports=支持、引句与check均为成人、正文写儿童：v1.2.0接受进正文；v1.2.1因正文与check字面不一致转待复核。删除check同样转待复核。
- 有效研究空白：v1.2.0报`TypeError: list.append() takes exactly one argument (2 given)`；v1.2.1正常成稿并进入证据矩阵，不一致的研究空白转待复核。
- 第一轮证据把basis从fulltext改标abstract：v1.2.0通过；v1.2.1依据冻结material_type=fulltext仍报轮次错误。
- R1/R2保留相同study_id但R2删study_basis：v1.2.0仍报included_studies=1；v1.2.1标basis_incomplete，不报独立研究数，included_reports=2，研究归并进入待复核。
- R5排除支持判断改unclear：v1.2.0待复核与确认排除同时计数；v1.2.1为title_excluded=0、title_exclusion_pending=1、closed=true。
- 独立Agent追加的引文脱节反例：claim.evidence换成质量段落、support.check_evidence保留结局段落，v1.2.1以「正文引文与支持核对引句未一一绑定」转待复核；质量评价表现在进入review.md。
- 独立Agent追加的数值反例：引句为降低30%、正文改成降低90%，v1.2.1以「正文数值与支持引句不一致」转待复核。正文加否定词仍能绕过字面核对，明确保留为语义复核边界，不声称已解决。
- 原有正常、缺全文、身份不明、多报告、显式轮次错置、伪造引文和两类真引文错结论均保留预期行为；旧接口--systematic（不加--support-check）正常例通过。

复跑：`python3 repro/gen_fixtures.py && python3 repro/run_suite.py`。所有输入均为合成，不代表官方固定案例结果、真实临床结论或语义正确性证明。

2026-12-09 效应方向与否定限定回归（v1.2.2，21个候选案例+旧接口，断言全部通过）：

- 引句「降低30%」、正文「升高30%」：direction_review记录decrease→increase时因方向不一致待复核；即使复核记录误填为decrease→decrease，反向词兜底仍待复核。
- 正文「未显著降低30%」：不确定方向/统计学不显著限定转待复核；正文「未降低30%」且复核误填一致时，否定限定兜底仍待复核。
- 独立Agent追加原句侧反例：引句「未降低30%」、正文「降低30%」且复核误填一致，引句侧否定兜底转待复核，接受章节与矩阵为空。
- 原16个案例与旧接口保持预期，正常例的direction_review记录完整方向，研究空白以not_applicable显式标记。
- 未枚举的反义表达、复杂跨句语义仍需独立复核；direction_review是审计记录，不是语义正确性证明。
