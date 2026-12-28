# 好任务

多篇论文的对照与整合

Align multiple papers onto one field definition and produce a comparison matrix. Use for 多文档比较与整合 / cross-document synthesis: every cell carries source document id and paragraph id, comparability of task, metric, units and dataset is tested first, and non-comparable or unreported cells are preserved rather than dropped.

# 好作品

从 SKILL.md 按本题输入和输出契约调用。脚本位于 scripts，输入材料与运行配置由案例提供。运行时在工作目录保留中间件，在指定输出目录写结果、可复核依据和状态。
本包脚本包括 brief.py, audit_result.py, compare_docs.py, contract_map.py, doc_extract.py, field_extract.py, pdf_text_fallback.py, review_fields.py, run_case.py。

# 好效果

在本机对本包随附样例运行 examples/selftest.py。24 项断言，0 项失败。这是本地自测记录，正式案例上的表现和相对基础 Agent 的增益以平台实测为准。

## 分开核对每份文档的同名字段

修改甲文档中的测量值后，乙文档的同名字段必须保持原值。同时核对比较表中的数值、统计口径、实验条件和来源编号。研究身份缺失时仅报告文档数。

在本包目录运行 `python3 examples/isolation_test.py`。相同合成样例在 v2.0.5 通过 6/23，在 v2.0.6 和本版通过 23/23。该结果只衡量上述检查的覆盖情况。

## v2.0.7 从原文到对照结论

例如，同一段方法描述同时给出了 pH 和接触时间。复核表保留两行，来源索引把这两个字段都指向该段。即使交换文档顺序，候选引文也随文档回查。answer 列出每篇的值和定位。两份可比、独立、单位一致的报告才会在检查条件后计算简单差值，百分数相减用百分点表示。不同条件、同研究多报告和缺少原文的情况分开显示。

运行 python3 examples/contract_test.py 复测。合成测试通过数从 v2.0.6 的 5/36 增至 36/36，覆盖输入目录、字段表、来源、引文、复核表、计算及异常情况。测试只涉及给定字段和材料，未验证自动判断任意研究是否可比的能力。
