# Worklog — challenge-bace1c46

## Round 2（2026-12-04）按统一规范 v2.0.0 补齐交付物

目标：让质量评价具备"可复算 + 可拒绝"的最小交付形态；不改等级判定与汇总规则。

### 改了什么

1. 新增 `examples/fixture/`（合成：case.json、appraisals.csv、paper.md、overrides.csv）
   与 `examples/selftest.py`：1 正例 + 2 负例共 27 项断言，覆盖 override 审计链、
   最差域汇总、逐条引文核验、CSV 与 JSON 一致。
2. 新增 `eval/rubric.json`（14 项）与 `eval/metrics.py`：独立重算适用域、计数闭合、
   总体等级，并检查 `unclear` 未被降级为 `low`。
3. 新增 `references/blocked-reasons.md`：退出码与 limit 信号 → 拒绝码映射。
4. 新增 `scripts/pack.py`、`templates/checklist.json`、`README.md`、`WORKLOG.md`；
   `GITHUB_URL.txt` 改为统一首行链接。
5. `SKILL.md` 版本升到 2.0.0，补齐规范七段；`references/output-contract.md` 追加
   "产物清单"与"以下字段未经官方样例确认"。

### 为什么

- 原包没有断言，`issues=0` 只靠肉眼；selftest 让"两条研究、11 行、0 错误"可复现。
- 质量评价的红线是"未报告 ≠ 低风险"，所以 metrics 单列一项检查该不变量。
- 负例需要可判定，故补拒绝码表；两条负例分别是"无评级表"和"显式 --rows 不存在"。

### 未解决

见 README 的"未验证"七条，核心是诊断/系统综述域表未覆盖、缺平台固定案例。

## 本轮可复核迭代（2.0.6）

一个 unclear 域可被其余 low 域覆盖为总体 low。

已新增 1 个确定性探针，并保留原始回归。测试均为本地合成输入对照，不是官方评分或名次预测。

复现命令：

```bash
SKILL_ROOT=../../baselines/challenge-bace1c46 python3 examples/overall_unclear_test.py
python3 examples/overall_unclear_test.py
python3 examples/selftest.py
```

