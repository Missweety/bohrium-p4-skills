# 完整本地示例（合成）

全部材料为人工构造的接口与错误边界测试。

## 输入

### draft.md — p.1/para.1
We performed 20 independent tests at unadjusted alpha=.05 and interpreted any significant result as confirmatory.

### draft.md — p.1/para.2
The adjusted risk ratio is 0.8 (95% CI 0.6 to 1.1), p=.01 from a matched two-sided test with identical adjustment.

## 已执行的最终报告

# 科研审查报告

Synthetic local excerpt review. Source-bound findings and concrete revisions follow.

运行状态 success

|编号|检查面|结论|严重度|
|---|---|---|---|
|F1|statistics|evidence_gap|major|
|F2|statistics|confirmed_error|major|

## F1

The 20-test family and confirmatory interpretation create a multiplicity concern. Under independent complete nulls the chance of at least one false positive is 1-(1-.05)^20 = 0.641514. This familywise probability does not estimate the study's actual false-discovery rate.

修改建议

Define primary outcomes and the test family, report the multiplicity policy or label these analyses exploratory. Recompute with an appropriate correction and retain effect estimates.

draft.md — p.1/para.1

> We performed 20 independent tests at unadjusted alpha=.05 and interpreted any significant result as confirmatory.

## F2

Under the explicitly stated matched two-sided test and 95% confidence interval, the ratio interval includes 1 whereas p=.01 rejects at .05. Verify that the estimate, interval and p refer to the same fitted contrast.

修改建议

Re-export the model contrast and reconcile the CI, p value and model adjustment. Preserve the original triplet in the audit.

draft.md — p.1/para.2

> The adjusted risk ratio is 0.8 (95% CI 0.6 to 1.1), p=.01 from a matched two-sided test with identical adjustment.

## 覆盖与待核

[
  {
    "facet": "facts",
    "status": "checked",
    "evidence": [
      {
        "source_id": "draft.md",
        "locator": "p.1/para.1",
        "quote": "We performed 20 independent tests at unadjusted alpha=.05 and interpreted any significant result as confirmatory.",
        "sha256": "a095728d8caf66441afc598fdbf27f5c628dbb5200909b937ffc7b835a685e02"
      }
    ],
    "reason": "Reviewed the supplied synthetic text"
  },
  {
    "facet": "citation_support",
    "status": "checked",
    "evidence": [
      {
        "source_id": "draft.md",
        "locator": "p.1/para.1",
        "quote": "We performed 20 independent tests at unadjusted alpha=.05 and interpreted any significant result as confirmatory.",
        "sha256": "a095728d8caf66441afc598fdbf27f5c628dbb5200909b937ffc7b835a685e02"
      }
    ],
    "reason": "Reviewed the supplied synthetic text"
  },
  {
    "facet": "methods",
    "status": "not_applicable",
    "reason": "Synthetic excerpt supplies no methods/protocol or normative claim to assess"
  },
  {
    "facet": "statistics",
    "status": "checked",
    "evidence": [
      {
        "source_id": "draft.md",
        "locator": "p.1/para.1",
        "quote": "We performed 20 independent tests at unadjusted alpha=.05 and interpreted any significant result as confirmatory.",
        "sha256": "a095728d8caf66441afc598fdbf27f5c628dbb5200909b937ffc7b835a685e02"
      }
    ],
    "reason": "Reviewed the supplied synthetic text"
  },
  {
    "facet": "logic",
    "status": "checked",
    "evidence": [
      {
        "source_id": "draft.md",
        "locator": "p.1/para.1",
        "quote": "We performed 20 independent tests at unadjusted alpha=.05 and interpreted any significant result as confirmatory.",
        "sha256": "a095728d8caf66441afc598fdbf27f5c628dbb5200909b937ffc7b835a685e02"
      }
    ],
    "reason": "Reviewed the supplied synthetic text"
  },
  {
    "facet": "academic_norms",
    "status": "not_applicable",
    "reason": "Synthetic excerpt supplies no methods/protocol or normative claim to assess"
  }
]

[]


## 本地对照

|本地规则|同一输入结果|说明|
|---|---|---|
|只检查“有原文、非空引用”|接受了伪造摘录|本地定义的弱校验器|
|本包逐文件逐段+哈希检查|拒绝 1 条伪造摘录和错版本，另保留有效条目|实跑结果|
|基线 Agent 与 Skill Agent 质量增益|not_run|官方同输入对照由平台提供|

上述对比仅衡量确定性证据绑定规则，未测人工耗时、语义召回或正式得分。
