# 好任务

科研资料入库、版本管理与归档 Skill

将真实科研文件按规则落库，保留内容哈希、元数据来源、重复及声明版本关系，生成可复核清单与恢复日志。

# 好作品

从 SKILL.md 按本题输入和输出契约调用。脚本位于 scripts，输入材料与运行配置由案例提供。运行时在工作目录保留中间件，在指定输出目录写结果、可复核依据和状态。
本包脚本包括 catalog.py, extract_metadata.py, ingest.py, kernel.py, plan_layout.py, run_case.py, scan_library.py, verify_library.py。

# 好效果

在本机对本包随附样例运行 examples/selftest.py。24 项断言，0 项失败。这是本地自测记录，正式案例上的表现和相对基础 Agent 的增益以平台实测为准。


## v2.0.5 复核说明

按材料根目录匹配元数据。重复行或多个索引同时命中时不自动绑定，同名文件不靠文件名猜测。请核查 sidecars 中的 duplicates 和 ambiguous_names。正文首个 DOI 与元数据不同时写入冲突表，首个 DOI 可能只是参考文献，须回查首页。
