# 迭代复核报告：challenge-cbe96f01

- 原版本：`2.0.2`；候选版本：`2.0.3`。
- 缺陷：缺可复算的 gain 对照（findings 集合差、gold 命中率）与防手填校验。
- 范围：仅修改隔离候选副本；保留历史 ZIP。
- 证据性质：本地合成对照与原始回归，不是官方成绩。

## 修改

- 新增 `scripts/gain_tool.py`（compare/inject/verify）；SKILL.md 增加同稿对照增益一节。
- 新增 `examples/gain_test.py`：8 项本地检查。

## 新增探针

- `examples/gain_test.py`：candidate 8/8；baseline（2.0.2）无 gain_tool。

## 原始回归

- `python3 examples/selftest.py`：30 项断言 0 失败。
- `python3 examples/negated_significance_test.py`：3/3。

## 公开方法参考

- henrypoter/bohrium-skills（cbe96f01-，MIT）：gain 集合差、gold 指标与 gain_fabricated 校验。

## 残余边界

规则与机器检查仅覆盖已声明、已编码的约束；不能据此宣称正式评测成绩。
