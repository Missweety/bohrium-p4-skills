# 迭代复核报告：challenge-2bfd9194

- 原版本：`2.0.3`；候选版本：`2.0.4`。
- 缺陷：verify_library 未校验 duplicate_of（悬空/异内容/循环）与版本链 supersedes（同内容/循环）；缺可复算的 gain 对照。
- 范围：本次验证在隔离副本中完成，保留历史版本。
- 证据性质：本地合成对照与原始回归，不是官方成绩。

## 修改

- `verify_library.py`：新增 duplicate_links_valid / version_chain_valid；`--versions`。
- `run_case.py`：传递 versions.json。
- 新增 `scripts/gain_tool.py` 与 `examples/consistency_gain_test.py`（12 项检查）。

## 新增探针

- `examples/consistency_gain_test.py`：candidate 12/12；baseline（2.0.3）无两项一致性检查与 gain_tool。

## 原始回归

- `python3 examples/selftest.py`：24 项断言 0 失败。
- `python3 examples/sidecar_identity_test.py`：3/3。

## 公开方法参考

- henrypoter/bohrium-skills（2bfd9194-，MIT）：duplicate_of 核验、版本链一致性、gain 对照。

## 残余边界

规则与机器检查仅覆盖已声明、已编码的约束；不能据此宣称正式评测成绩。
