# 工作记录

## 本轮可复核迭代（1.0.4）

SVG 内容保真未比较元素数量，transform 未纳入外观/几何一致性属性。

已新增 1 个确定性探针，并保留原始回归。测试均为本地合成输入对照，不是官方评分或名次预测。

复现命令：

```bash
SKILL_ROOT=../../baselines/challenge-c6011c12 python3 examples/content_count_test.py
python3 examples/content_count_test.py
python3 examples/selftest.py
```


## 本轮可复核迭代（1.0.5）

对照公开同类仓库（henrypoter/bohrium-skills 的 c6011c12-：audit / gain 命令）补强：

- 新增 `scripts/audit.py`：独立核对 outputs 的存在/bytes/sha256、self_check.ok、checks_summary 一致性、status 与失败检查。
- 新增 `scripts/gain_tool.py`（measure/compare/inject）：同 case_id + 同 case.json 指纹才比较，claim 一致性校验。
- 新增 `examples/audit_gain_test.py`（10 项检查，含 3 种篡改）。
- `resultkit.SKILL_VERSION` 与 SKILL.md 版本对齐为 1.0.5。

范围：仅修改隔离候选副本；未上传、未送评、未修改历史 ZIP。证据性质：本地合成对照与原始回归，不是官方成绩。

复现命令：

```bash
python3 examples/audit_gain_test.py
python3 examples/content_count_test.py
python3 examples/selftest.py
```
