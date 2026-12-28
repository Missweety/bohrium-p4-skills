# Worklog — challenge-0467f5db

## Round 2（2026-12-04）按统一规范 v2.0.0 补齐交付物

目标：让覆盖率审计具备"可复算 + 可拒绝"的最小交付形态；不改匹配与归因逻辑。

### 改了什么

1. 新增 `examples/fixture/`（合成：case.json、reference_set.csv、hits.csv、queries.csv、
   classify.csv、supplements.csv）与 `examples/selftest.py`：1 正例 + 2 负例共 26 项断言。
   正例刻意保留 1 条真实遗漏，因此是 `status=partial`、`exit=2`，没有伪装成 ok。
2. 新增 `eval/rubric.json`（15 项）与 `eval/metrics.py`：独立重算分母与覆盖率、
   校验三分闭合、CSV 一致性、契约字段"留空即声明"。
3. 新增 `references/blocked-reasons.md`：把 blocked/partial 信号映射成拒绝码，
   并如实记录 `--hits` 指向不存在文件时会抛未包装的 FileNotFoundError 这一粗糙处。
4. 新增 `scripts/pack.py`、`templates/checklist.json`、`README.md`、`WORKLOG.md`；
   `GITHUB_URL.txt` 改为统一首行链接。
5. `SKILL.md` 版本升到 2.0.0，补齐规范七段；`references/output-contract.md` 追加
   "产物清单"与"以下字段未经官方样例确认"。

### 为什么

- 覆盖率任务最容易"分母不一致"和"不确定项充数"，所以 metrics 先查分母重算与三分闭合。
- 原包没有断言，"跑出 0.6667"只在人工记录里；现在每次都能复现。
- 负例需要可判定，故补拒绝码表；未包装的异常也如实标注，而不是粉饰。

### 未解决

见 README 的"未验证"七条，核心是 `answer` / `supplements` 无证据化生成路径，
以及缺平台固定案例。

## 本轮可复核迭代（2.0.4）

不同 DOI 可回退为模糊 hit，西文姓名语序不一致，显式缺文件会 traceback。

已新增 1 个确定性探针，并保留原始回归。测试均为本地合成输入对照，不是官方评分或名次预测。

复现命令：

```bash
SKILL_ROOT=../../baselines/challenge-0467f5db python3 examples/identity_integrity_test.py
python3 examples/identity_integrity_test.py
python3 examples/selftest.py
```


## 本轮可复核迭代（2.0.5）

对照公开同类仓库（xxk-phy/bohr-covaudit 的六级漏检归因与补检停止条件）补强：

- `scripts/coverage_audit.py`：新增 `load_queries` 与 `attribute_miss`，读取 case 内嵌 `queries` 或输入目录
  `queries.csv/json`，对未显式分类的 miss 按 time_window → source_not_indexed → identifier_anomaly →
  query_term_gap → field_scope → residual 自动归因，附 `attribution_evidence` 与 `category_source=auto_attribution`；
  显式 `miss_category` 与 `--classify` 仍优先，无查询记录时保持 unlabeled。
- 补检：新增数值型 `marginal_gain` 与 `stop_signal`（<0.1 或回收 0 → stop）。
- `REF_ALIASES` 增加 `pmid`；新增 `examples/miss_attribution_test.py`（13 项检查）。

范围：仅修改隔离候选副本；未上传、未送评、未修改历史 ZIP。证据性质：本地合成对照与原始回归，不是官方成绩。

复现命令：

```bash
python3 examples/miss_attribution_test.py
python3 examples/identity_integrity_test.py
python3 examples/selftest.py
```
