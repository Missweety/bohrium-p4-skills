# 迭代复核报告：challenge-2dd1f64c

- 原版本：`2.0.1`；候选版本：`2.0.2`。
- 缺陷：英文概念子串误命中、缺失合格性字段处理不一致，CSV 引号与非法 top_k 缺少保护。
- 范围：仅修改隔离候选副本；保留历史 ZIP。
- 证据性质：本地合成对照与原始回归，不是官方成绩。

## 新增探针

- `examples/eligibility_artifact_test.py`：baseline 1/6 → candidate 6/6。

## 原始回归

- `python3 examples/selftest.py`：exit=0。

## 复现

工作目录：`candidates/challenge-2dd1f64c/`。

```bash
SKILL_ROOT=../../baselines/challenge-2dd1f64c python3 examples/eligibility_artifact_test.py
python3 examples/eligibility_artifact_test.py
python3 examples/selftest.py
```

详细 stdout/stderr 保存在会话 `bohrium/iteration_logs/` 的对应日志中。

## 残余边界

规则与机器检查仅覆盖已声明、已编码的约束；不能据此宣称一般语义推理或正式评测成绩。
