# 好任务

论文转学术 PPT

把论文原文转成 10–14 页、30–60 秒/页的学术汇报：先从 PDF/docx/md/纯文本抽取标题、作者、摘要、图表与结论（抽不到就标 missing），再按"问题—方法—结果—结论"排页，逐页给判断句标题、≤6 条要点、配图建议与来源页码、口播稿与证据映射，最后产出可机检的 deck_spec.json、Marp/Markdown 源、讲稿与 selfcheck.json，有 python-pptx 时再导出 .pptx。适用于组会、答辩、会议汇报与"按模板/页数/时长做 PPT"；不适用于无原文的通用 PPT 美化、科研绘图或论文润色。

# 好作品

从 SKILL.md 按本题输入和输出契约调用。脚本位于 scripts，输入材料与运行配置由案例提供。运行时在工作目录保留中间件，在指定输出目录写结果、可复核依据和状态。
本包脚本包括 deck_plan.py, kernel.py, paper_parse.py, quote_check.py, spec_io.py。

# 好效果

在本机对本包随附样例运行 examples/selftest.py。27 项断言，0 项失败（耗时 3.3 秒）。这是本地自测记录，正式案例上的表现和相对基础 Agent 的增益以平台实测为准。
