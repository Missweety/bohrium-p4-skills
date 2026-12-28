# 迭代复核报告：challenge-ec02b694

- 原版本：`2.0.1`；候选版本：`2.0.2`。
- 缺陷：优化目标、预算与可行计划选择之间缺少确定性一致性检查。
- 范围：仅修改隔离候选副本；未修改历史 ZIP。
- 证据性质：本地合成对照与原始回归，不是官方成绩。

## 新增探针

- `examples/budget_objective_test.py`：baseline 0/8 → candidate 8/8。

## 原始回归

- `python3 examples/selftest.py`：exit=0。

## 复现

工作目录：`candidates/challenge-ec02b694/`。

```bash
python3 examples/budget_objective_test.py --skill-dir ../../baselines/challenge-ec02b694 --label baseline --artifacts ../../bohrium/probe_artifacts/challenge-ec02b694/budget_objective_test/baseline
python3 examples/budget_objective_test.py
python3 examples/selftest.py
```

详细 stdout/stderr 保存在会话 `bohrium/iteration_logs/` 的对应日志中。

## 残余边界

规则与机器检查仅覆盖已声明、已编码的约束；不能据此宣称一般语义推理或正式评测成绩。
