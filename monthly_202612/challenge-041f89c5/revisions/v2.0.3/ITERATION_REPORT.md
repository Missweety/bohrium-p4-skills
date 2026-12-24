# 迭代复核报告：challenge-041f89c5

- 原版本：`2.0.1`；候选版本：`2.0.2`。
- 缺陷：否定短语中的 improve/effective 被重复计为正向线索，两个否定结论可能被伪报为冲突。
- 范围：仅修改隔离候选副本；未上传、未送评、未修改历史 ZIP。
- 证据性质：本地合成对照与原始回归，不是官方成绩。

## 新增探针

- `examples/negative_polarity_test.py`：baseline 2/3 → candidate 3/3。

## 原始回归

- `python3 examples/selftest.py`：exit=0。

## 复现

工作目录：`candidates/challenge-041f89c5/`。

```bash
SKILL_ROOT=../../baselines/challenge-041f89c5 python3 examples/negative_polarity_test.py
python3 examples/negative_polarity_test.py
python3 examples/selftest.py
```

详细 stdout/stderr 保存在会话 `bohrium/iteration_logs/` 的对应日志中。

## 残余边界

规则与机器检查仅覆盖已声明、已编码的约束；不能据此宣称一般语义推理或正式评测成绩。
