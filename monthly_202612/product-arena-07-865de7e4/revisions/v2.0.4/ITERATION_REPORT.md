# 迭代复核报告：product-arena-07-865de7e4

- 原版本：`2.0.2`；候选版本：`2.0.3`。
- 缺陷：LaTeX 构建完整性、fresh PDF 与引擎失败状态核验不足。
- 范围：仅修改隔离候选副本；未上传、未送评、未修改历史 ZIP。
- 证据性质：本地合成对照与原始回归，不是官方成绩。

## 新增探针

- `examples/build_integrity_test.py`：baseline 1/10 → candidate 10/10。

## 原始回归

- `python3 examples/selftest.py`：exit=0。

## 复现

工作目录：`candidates/product-arena-07-865de7e4/`。

```bash
python3 examples/build_integrity_test.py --skill-dir ../../baselines/product-arena-07-865de7e4 --label baseline --artifacts ../../bohrium/probe_artifacts/product-arena-07-865de7e4/build_integrity_test/baseline
python3 examples/build_integrity_test.py
python3 examples/selftest.py
```

详细 stdout/stderr 保存在会话 `bohrium/iteration_logs/` 的对应日志中。

## 残余边界

规则与机器检查仅覆盖已声明、已编码的约束；不能据此宣称一般语义推理或正式评测成绩。
