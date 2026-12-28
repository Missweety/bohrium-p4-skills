# 好任务

阅读02｜科研图表解析

Parse scientific figure captions and all supplied tables into structured data with units, precision and error ranges, and anchor every extracted value to a verbatim quote. Use for 科研图表解析 / figure-table extraction: parses axis labels/scale/units from text, table headers/rows from Markdown/CSV/TSV/XLSX, caption sample sizes and significance marks, and registers each supplied image's metadata. Manual tick and point annotations can be converted into coordinate estimates after checking image identity. There is no automatic digitization or OCR.

# 好作品

从 SKILL.md 按本题输入和输出契约调用。脚本位于 scripts，输入材料与运行配置由案例提供。运行时在工作目录保留中间件，在指定输出目录写结果、可复核依据和状态。
本包脚本包括 calibrate.py, audit_result.py, contract_map.py, doc_extract.py, field_extract.py, pdf_text_fallback.py, review_fields.py, run_case.py。

# 好效果

在本机对本包随附样例运行 examples/selftest.py。28 项断言，0 项失败。这是本地自测记录，正式案例上的表现和相对基础 Agent 的增益以平台实测为准。

## v2.0.6 原表取值与原图标定

两张表文件名相同、记录数值不同时，按材料相对路径、表号和列号回查。测量值与误差列分开取值，遇到同一条件重复出现、量纲冲突或无法确定列名时保留待核。原图需要先核实面板、系列和坐标轴，再用 calibrate.py 将人工标注的像素位置换算为近似值。定位误差不能替代实验误差。

合成对照运行 python3 examples/source_test.py，v2.0.5 通过 3/19，v2.0.6 通过 19/19。新增的 python3 examples/axis_test.py 通过 8/8，旧版没有标定功能。测试没有验证自动识图能力。
