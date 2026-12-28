# 迭代复核报告：challenge-0467f5db

- 原版本：`2.0.4`；候选版本：`2.0.5`。
- 缺陷：未提供 `miss_category` 时所有遗漏都记为 `unlabeled`，无法从查询日志自动归因；补检只有文字结论，缺数值型边际收益与停止条件。
- 范围：仅修改隔离候选副本；未修改历史 ZIP。
- 证据性质：本地合成对照与原始回归，不是官方成绩。

## 修改

- `scripts/coverage_audit.py`：`load_queries`（case 内嵌 / queries.csv / queries.json）、`attribute_miss` 六级确定性归因、`attribution_evidence`、`marginal_gain` 与 `stop_signal`；`REF_ALIASES` 增加 `pmid`。
- `examples/miss_attribution_test.py`：13 项本地检查（五类归因 + residual + 显式类别优先 + 无 queries 不归因 + 边际收益两档）。

## 新增探针

- `examples/miss_attribution_test.py`：candidate 13/13；baseline（2.0.4）无自动归因与 marginal_gain 字段。

## 原始回归

- `python3 examples/selftest.py`：26 项断言 0 失败。
- `python3 examples/identity_integrity_test.py`：7/7。

## 公开方法参考

- xxk-phy/bohr-covaudit（README/SKILL/miss_taxonomy）：漏检六级分类体系、补检边际收益与停止条件。
- henrypoter/bohrium-skills（0467f5db-coverage-gap-analysis，MIT）：对照参考。

## 残余边界

规则与机器检查仅覆盖已声明、已编码的约束；不能据此宣称一般语义推理或正式评测成绩。
