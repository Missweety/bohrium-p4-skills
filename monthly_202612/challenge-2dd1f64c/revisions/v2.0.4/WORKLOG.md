# Worklog — challenge-2dd1f64c

## Round 4（2026-12-04）按统一规范 v2.0.0 补齐交付物

目标：把已能跑的筛选/排序链路变成"可复核的最小交付包"，不动既有判定逻辑。

### 改了什么

1. 新增 `examples/fixture/`（合成：case.json + 5 条 records.csv）与 `examples/selftest.py`：
   真实调用 `scripts/run_case.py`，1 正例 + 2 负例共 21 项断言，正例额外写三件套证据文件。
2. 新增 `eval/rubric.json`（11 项）与 `eval/metrics.py`：只读输出目录独立复算，
   校验排序覆盖度、分数可分解、分层编号、召回分母、CSV 与 JSON 一致性。
3. 新增 `references/blocked-reasons.md`：把入口写在 `summary` 里的结论映射成稳定拒绝码。
4. 新增 `scripts/pack.py`、`templates/checklist.json`、`README.md`、`WORKLOG.md`；
   `GITHUB_URL.txt` 改为统一首行链接。
5. `SKILL.md` 版本升到 2.0.0，补"自检"段并把既有段落对齐规范用词；
   `references/output-contract.md` 末尾补"以下字段未经官方样例确认"清单。

### 为什么

- 入口不写 `reason.code`，评审无法机检拒绝原因 → 用 `summary` 原文做映射，避免改脚本。
- 原包只有口头 SMOKE 记录，没有可重跑的断言 → selftest 把"跑过"变成"每次都能复现的 21 项断言"。
- 原包没有独立复算 → metrics.py 不 import 被测脚本，防止"自己验自己"。

### 未解决

见 README 的"未验证"七条，核心仍是缺平台真实的 3 个固定案例。

## 本轮可复核迭代（2.0.2）

英文概念子串误命中、缺失合格性字段处理不一致，CSV 引号与非法 top_k 缺少保护。

已新增 1 个确定性探针，并保留原始回归。测试均为本地合成输入对照，不是官方评分或名次预测。

复现命令：

```bash
SKILL_ROOT=../../baselines/challenge-2dd1f64c python3 examples/eligibility_artifact_test.py
python3 examples/eligibility_artifact_test.py
python3 examples/selftest.py
```

