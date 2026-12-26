# 好任务

多数据库联合检索

把多个学术数据库实际返回的记录合并成一份可核对的联合结果：按库记录查询与字段能力，规范化 DOI、PMID、标题、作者与年份，先按精确标识符聚类再用标题 token Jaccard 加年份给出复核候选，按 priority 合并字段并保留每字段来源，明确缺失与未知、冲突与单库失败缺口，交付 merged.json、provenance.csv、conflicts.csv、report.md、result.json；只使用输入快照，不联网，不声称全局覆盖。

# 好作品

从 SKILL.md 按本题输入和输出契约调用。脚本位于 scripts，输入材料与运行配置由案例提供。运行时在工作目录保留中间件，在指定输出目录写结果、可复核依据和状态。
本包脚本包括 merge_records.py, source_index.py。

# 好效果

在本机对本包随附样例运行 examples/selftest.py。20 项断言，0 项失败。这是本地自测记录，正式案例上的表现和相对基础 Agent 的增益以平台实测为准。


## v2.0.5 使用说明

保留 OpenAlex 原始 PMID 字段，合并时仅解析数字、PMID 标签或明确的 PubMed 路径。忽略 URL 查询参数中的数字。混合标识符保留警告，不拼接为新编号。Europe PMC 仅对 MED 源用 id 补缺失 PMID，其他源不据此合并。

## v2.0.6 复核说明

同一个 DOI 对应多个 PMID 时，先在各自一致的编号组合内去重。缺少区分编号的记录标为 ambiguous_identifier，保留原始文件与位置，即使开启模糊合并也不按第一条记录猜测归属。反向冲突同样处理。请回查数据库导出记录再判定最终篇数。
