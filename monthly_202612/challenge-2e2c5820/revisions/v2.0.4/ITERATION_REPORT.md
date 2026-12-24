# 迭代复核报告：challenge-2e2c5820

- 原版本：`2.0.2`；候选版本：`2.0.3`。
- 缺陷：普通数值和下限可能被误作设备上限，正常“无停机记录”被误判为失败。
- 范围：仅修改隔离候选副本；未修改历史 ZIP。
- 证据性质：本地合成对照与原始回归，不是官方成绩。

## 新增探针

- `examples/cap_direction_test.py`：baseline 4/6 → candidate 6/6。

## 原始回归

- `python3 examples/selftest.py`：exit=0。

## 复现

工作目录：`candidates/challenge-2e2c5820/`。

```bash
SKILL_ROOT=../../baselines/challenge-2e2c5820 python3 examples/cap_direction_test.py
python3 examples/cap_direction_test.py
python3 examples/selftest.py
```

详细 stdout/stderr 保存在会话 `bohrium/iteration_logs/` 的对应日志中。

## 残余边界

规则与机器检查仅覆盖已声明、已编码的约束；不能据此宣称一般语义推理或正式评测成绩。
