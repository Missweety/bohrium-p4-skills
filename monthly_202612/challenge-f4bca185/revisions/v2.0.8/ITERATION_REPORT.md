# 迭代复核报告：challenge-f4bca185

- 原版本：`2.0.5`；候选版本：`2.0.6`。
- 缺陷：缺独立的产物一致性审计（行闭包/规则编号/换算公式/计数）与可复算的 gain 对照。
- 范围：仅修改隔离候选副本；未修改历史 ZIP。
- 证据性质：本地合成对照与原始回归，不是官方成绩。

## 修改

- 新增 `scripts/audit.py` 与 `scripts/gain_tool.py`；SKILL.md 增加 audit/gain 调用。
- 新增 `examples/audit_gain_test.py`：10 项本地检查。

## 新增探针

- `examples/audit_gain_test.py`：candidate 10/10；baseline（2.0.5）无 audit.py 与 gain_tool.py。

## 原始回归

- `python3 examples/selftest.py`：39 项断言 0 失败。
- `python3 examples/dedupe_identity_test.py`：3/3。
- `python3 examples/boundary_test.py`：12/12。

## 公开方法参考

- henrypoter/bohrium-skills（f4bca185-，MIT）：audit 机检与 gain 对照。

## 残余边界

规则与机器检查仅覆盖已声明、已编码的约束；不能据此宣称正式评测成绩。
