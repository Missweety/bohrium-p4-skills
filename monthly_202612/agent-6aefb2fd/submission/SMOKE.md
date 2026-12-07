# 已执行冒烟

真实公共Iris 150行跑通导入/规则/训练测试/实际PNG/可读报告，重复统计完全一致。
独立复算逐条预测accuracy、训练集均值、Welch差值和SE均PASS。
合成回归、分组空值、SQLite只读SELECT和拒绝DELETE PASS；缺列、目标泄漏和坏计划同目录重跑均failed，不保留旧成功。
全部命令和stdout归档logs/analysis_agent_smoke_20261121.json，正式测试待平台。

Viewer独立回归：已有_source_row数值不被覆盖（100至600均值350）；重复实体相关推断拒绝；report.md及result临时文件symlink不覆盖原数据；坏计划同目录回写failed，全部PASS。
