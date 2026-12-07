# 好任务

阅读02｜科研图表解析

Parse scientific figure captions and all supplied tables into structured data with units, precision and error ranges, and anchor every extracted value to a verbatim quote. Use for 科研图表解析 / figure-table extraction: parses axis labels/scale/units from text, table headers/rows from Markdown/CSV/TSV/XLSX, caption sample sizes and significance marks, and registers each supplied image's metadata. Pixel-level digitization/OCR is explicitly out of scope and reported as a gap, never fabricated.

# 好作品

从 SKILL.md 按本题输入和输出契约调用。脚本位于 scripts，输入材料与运行配置由案例提供。运行时在工作目录保留中间件，在指定输出目录写结果、可复核依据和状态。
本包脚本包括 audit_result.py, contract_map.py, doc_extract.py, field_extract.py, pdf_text_fallback.py, review_fields.py, run_case.py。

# 好效果

在本机对本包随附样例运行 examples/selftest.py。28 项断言，0 项失败。这是本地自测记录，正式案例上的表现和相对基础 Agent 的增益以平台实测为准。
