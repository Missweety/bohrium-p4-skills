# 迭代复核报告：challenge-95061011

- 原版本：`2.0.4`；候选版本：`2.0.5`。
- 缺陷：跨文档比较的研究身份、单位/指标上下文与多文档语义绑定不足。
- 范围：仅修改隔离候选副本；未上传、未送评、未修改历史 ZIP。
- 证据性质：本地合成对照与原始回归，不是官方成绩。

## 新增探针

- `examples/study_identity_test.py`：baseline 0/3 → candidate 3/3。
- `examples/semantic_test.py`：baseline 1/17 → candidate 17/17。
- `examples/docset_review_test.py`：baseline candidate-only，不适用 → candidate 5/5。

## 原始回归

- `python3 examples/selftest.py`：exit=0。

## 复现

工作目录：`candidates/challenge-95061011/`。

```bash
python3 examples/study_identity_test.py --skill-dir ../../baselines/challenge-95061011 --label baseline --artifacts ../../bohrium/probe_artifacts/challenge-95061011/study_identity_test/baseline
python3 examples/study_identity_test.py
python3 examples/semantic_test.py --skill-dir ../../baselines/challenge-95061011 --label baseline --artifacts ../../bohrium/probe_artifacts/challenge-95061011/semantic_test/baseline
python3 examples/semantic_test.py
python3 examples/docset_review_test.py
python3 examples/selftest.py
```

详细 stdout/stderr 保存在会话 `bohrium/iteration_logs/` 的对应日志中。

## 残余边界

规则与机器检查仅覆盖已声明、已编码的约束；不能据此宣称一般语义推理或正式评测成绩。
