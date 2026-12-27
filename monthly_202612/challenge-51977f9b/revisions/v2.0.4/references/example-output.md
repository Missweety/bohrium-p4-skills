# 已执行合成示例

两份合成研究报告，3条记录（同一来源的别名题录1条）。先冻结研究问题/纳排，再提取来源、筛选、质量评价和综合。

# 自适应滤波误差表现的条件性综述（合成例）

When is adaptive filtering beneficial?

## 噪声条件与方法取舍

低噪声小规模评估中，自适应方法相对固定基线降低误差5%。 [A.md — text/para.2]

较大高噪声评估未观察到改善。两项结果提示优势可能取决于噪声条件；因对象条件不一致，不能把方向差异直接归为可合并的效应冲突。 [A.md — text/para.2] [B.md — text/para.2]

## 研究空白与限制

本组材料缺少同一协议跨噪声水平的可比评估，宜先验证条件交互后再外推。 corpus_bounded_inference

- 仅两份合成报告和三条题录，不能代表真实领域覆盖或全球新颖性。

## 筛选计数

{
  "fulltext_requested": 2,
  "included_records": 2,
  "duplicates": 1,
  "included_reports": 2
}


## 本地机械对照

记录数直接当文献数得到3；本次去重后保留2份报告。弱的“引文非空”规则接受伪造引文；逐源逐段校验拒绝。错误协议哈希、未筛记录、变化源被拒绝；这些为同输入本地规则对照，未测官方Agent质量与耗时增益。

flow另含included_reports（按源哈希去重）；若记录表标注study_id则再给included_studies与study_mapping，本示例未标注study_id，故不计算独立研究数，避免把报告数当研究数。
