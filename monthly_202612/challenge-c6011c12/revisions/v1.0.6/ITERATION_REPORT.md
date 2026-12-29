# 迭代复核报告：challenge-c6011c12

- 原版本：`1.0.4`；候选版本：`1.0.5`。
- 缺陷：缺独立的产物复核命令（外部无法复核 result.json 声明的 outputs/hash/checks 是否真实）与可复算 gain 对照；resultkit 版本号仍为 1.0.3 与 SKILL.md 不一致。
- 范围：仅修改隔离候选副本；未上传、未送评、未修改历史 ZIP。
- 证据性质：本地合成对照与原始回归，不是官方成绩。

## 修改

- 新增 `scripts/audit.py`、`scripts/gain_tool.py`；`resultkit.SKILL_VERSION` 对齐 1.0.5。
- 新增 `examples/audit_gain_test.py`（10 项检查）。

## 新增探针

- `examples/audit_gain_test.py`：candidate 10/10；baseline（1.0.4）无 audit.py / gain_tool.py。

## 原始回归

- `python3 examples/selftest.py`：35 项断言 0 失败（SELFTEST PASS）。
- `python3 examples/content_count_test.py`：2/2。

## 参考来源（仅借鉴设计，代码与文字为独立实现）

- henrypoter/bohrium-skills（c6011c12-，MIT）：audit / gain 命令思路。

## 残余边界

规则与机器检查仅覆盖已声明、已编码的约束；不能据此宣称正式评测成绩。
