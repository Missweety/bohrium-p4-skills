# 迭代复核报告：challenge-51977f9b

- 原版本：`2.0.1`；候选版本：`2.0.2`。
- 缺陷：系统综述论断的研究绑定与多证据 facet 检查不足。
- 范围：仅修改隔离候选副本；未上传、未送评、未修改历史 ZIP。
- 证据性质：本地合成对照与原始回归，不是官方成绩。

## 新增探针

- `examples/semantic_test.py`：baseline 6/18 → candidate 18/18。

## 原始回归

- `python3 examples/selftest.py`：exit=0。

## 复现

工作目录：`candidates/challenge-51977f9b/`。

```bash
python3 examples/semantic_test.py --skill-dir ../../baselines/challenge-51977f9b --label baseline --artifacts ../../bohrium/probe_artifacts/challenge-51977f9b/semantic_test/baseline
python3 examples/semantic_test.py
python3 examples/selftest.py
```

详细 stdout/stderr 保存在会话 `bohrium/iteration_logs/` 的对应日志中。

## 残余边界

规则与机器检查仅覆盖已声明、已编码的约束；不能据此宣称一般语义推理或正式评测成绩。
