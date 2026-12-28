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
