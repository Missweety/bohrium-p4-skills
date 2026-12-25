# 迭代复核报告：challenge-80dd5ddc

- 原版本：`2.0.5`；候选版本：`2.0.6`。
- 缺陷：完整知识库交付中的语义 facet、空输入与无覆盖回答检查不足。
- 范围：仅修改隔离候选副本；未上传、未送评、未修改历史 ZIP。
- 证据性质：本地合成对照与原始回归，不是官方成绩。

## 新增探针

- `examples/semantic_test.py`：baseline 0/17 → candidate 17/17。

## 原始回归

- `python3 examples/selftest.py`：exit=0。

## 复现

工作目录：`candidates/challenge-80dd5ddc/`。

```bash
python3 examples/semantic_test.py --skill-dir ../../baselines/challenge-80dd5ddc --label baseline --artifacts ../../bohrium/probe_artifacts/challenge-80dd5ddc/semantic_test/baseline
python3 examples/semantic_test.py
python3 examples/selftest.py
```

详细 stdout/stderr 保存在会话 `bohrium/iteration_logs/` 的对应日志中。

## 残余边界

规则与机器检查仅覆盖已声明、已编码的约束；不能据此宣称一般语义推理或正式评测成绩。
