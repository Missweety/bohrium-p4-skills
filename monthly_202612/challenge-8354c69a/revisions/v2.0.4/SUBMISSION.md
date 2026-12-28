# 好任务

实验结果判读与异常归因 Skill

Interpret experimental measurements, compare computational estimators, and investigate anomalies using actual source files and reproducible calculations. 读取真实数据（弯曲曲线、Iris 五次划分/两估计器、Cefixime 多表工作簿），计算趋势与指标、定位离群点、给出候选原因与可执行验证步骤，并输出可复算的 result.json 与工表。

# 好作品

从 SKILL.md 按本题输入和输出契约调用。脚本位于 scripts，输入材料与运行配置由案例提供。运行时在工作目录保留中间件，在指定输出目录写结果、可复核依据和状态。
本包脚本包括 classify.py, curve_stats.py, inspect_data.py, run_case.py。

# 好效果

在本机对本包随附样例运行 examples/selftest.py。26 项断言，0 项失败（耗时 0.1 秒）。这是本地自测记录，正式案例上的表现和相对基础 Agent 的增益以平台实测为准。
