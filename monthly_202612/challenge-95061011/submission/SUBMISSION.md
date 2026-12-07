# 好任务

多篇论文的对照与整合

Align multiple papers onto one field definition and produce a comparison matrix. Use for 多文档比较与整合 / cross-document synthesis: every cell carries source document id and paragraph id, comparability of task, metric, units and dataset is tested first, and non-comparable or unreported cells are preserved rather than dropped.

# 好作品

从 SKILL.md 按本题输入和输出契约调用。脚本位于 scripts，输入材料与运行配置由案例提供。运行时在工作目录保留中间件，在指定输出目录写结果、可复核依据和状态。
本包脚本包括 audit_result.py, compare_docs.py, contract_map.py, doc_extract.py, field_extract.py, pdf_text_fallback.py, review_fields.py, run_case.py。

# 好效果

在本机对本包随附样例运行 examples/selftest.py。24 项断言，0 项失败。这是本地自测记录，正式案例上的表现和相对基础 Agent 的增益以平台实测为准。
