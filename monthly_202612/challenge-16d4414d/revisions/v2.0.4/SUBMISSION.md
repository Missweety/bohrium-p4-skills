# 好任务

论文论证与章节一致性审查 Skill

Review a scientific manuscript's claims, evidence and cross-section reasoning with exact source locations, calibrated findings and actionable revisions.

# 好作品

从 SKILL.md 按本题输入和输出契约调用。脚本位于 scripts，输入材料与运行配置由案例提供。运行时在工作目录保留中间件，在指定输出目录写结果、可复核依据和状态。
本包脚本包括 evidence.py。

# 好效果

在本机对本包随附样例运行 examples/selftest.py。21 项断言，0 项失败。这是本地自测记录，正式案例上的表现和相对基础 Agent 的增益以平台实测为准。


## v2.0.4 引文核验

逐字核验时保留完整词和数值。例如原文为 15.2%，仅截取 5.2% 或 15 会被标记为不匹配。遇到范围、连字符或公式时请引用完整上下文。该检查不判断语义或统计有效性。
