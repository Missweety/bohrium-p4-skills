# Worklog — challenge-ad3e9357

## Round 2（2026-12-04）按统一规范 v2.0.0 补齐交付物

目标：把"号码归一 + 可观测族 + 状态分级"做成可复现、可拒绝的最小交付包；不改脚本逻辑。

### 改了什么

1. 新增 `examples/fixture/`（合成：case.json、records.csv）与 `examples/selftest.py`：
   1 正例（4 条记录 → 3 族、1 条重复、`status=issues`、exit=2）+ 2 负例，共 26 项断言。
   正例也验证优先权归一（`EP20190007`）与"缺状态不冒充低风险"。
2. 新增 `eval/rubric.json`（17 项）与 `eval/metrics.py`：独立复算记录分区、族计数、
   号码格式、问题计数与单例标记。
3. 新增 `references/blocked-reasons.md`：把退出码与问题码映射成拒绝码。
4. 新增 `scripts/pack.py`、`templates/checklist.json`、`README.md`、`WORKLOG.md`；
   `GITHUB_URL.txt` 改为统一首行链接。
5. `SKILL.md` 版本升到 2.0.0：段落改为触发场景/输入/输出/一条命令/失败态/能力边界/自检，
   并补字段读者表；`references/output-contract.md` 追加"产物清单"与"未确认字段"。

### 为什么

- 原包没有自动断言，"3 族 1 重复"只在文档里；现在每次可复现。
- 专利任务最容易把"同号重复"算成两个族、把空状态当有效，所以这两条单列断言。
- 原包没有拒绝码表，负例无法判定是否按预期拒绝。

### 未解决

见 README 的"未验证"七条，核心是 `claims.csv` / `report.md` 未覆盖、缺平台固定案例。

## 本轮可复核迭代（2.0.2）

not expired、not pending、未公开等否定状态被归入确定法律状态。

已新增 1 个确定性探针，并保留原始回归。测试均为本地合成输入对照，不是官方评分或名次预测。

复现命令：

```bash
SKILL_ROOT=../../baselines/challenge-ad3e9357 python3 examples/status_negation_test.py
python3 examples/status_negation_test.py
python3 examples/selftest.py
```

