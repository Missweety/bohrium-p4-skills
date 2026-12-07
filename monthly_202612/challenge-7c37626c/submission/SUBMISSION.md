# 好任务

论文公式解析、推导与复算 Skill

把论文中的公式还原成可校验的 LaTeX/Unicode 结构，为每个符号绑定原文定义位置、单位、取值范围与定义来源等级，按步给出带依据的推导并做数值/量纲复核；无法识别的符号标 unknown，源材料缺少公式表示时如实报 partial/insufficient_evidence，不反推公式、不补零。用于行间公式转写、变量表、推导分步解释与代入核验；不用于无原文的公式默写、自动证明或替代数值模拟。

# 好作品

从 SKILL.md 按本题输入和输出契约调用。脚本位于 scripts，输入材料与运行配置由案例提供。运行时在工作目录保留中间件，在指定输出目录写结果、可复核依据和状态。
本包脚本包括 formula_check.py, kernel.py, mathml_extract.py, quote_check.py, run_case.py。

# 好效果

在本机对本包随附样例运行 examples/selftest.py。18 项断言，0 项失败。这是本地自测记录，正式案例上的表现和相对基础 Agent 的增益以平台实测为准。
