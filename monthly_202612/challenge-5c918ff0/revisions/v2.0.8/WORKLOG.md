# Worklog — challenge-5c918ff0

## Round 2（2026-12-04）按统一规范 v2.0.0 补齐交付物

目标：让"多库合并"从一份能跑的脚本，变成可复现、可机检的最小交付包；不改合并算法。

### 改了什么

1. 新增 `examples/fixture/`（合成：crossref.csv、europepmc.json、case.json）与
   `examples/selftest.py`：真实调用 `merge_records.py`，1 正例 + 2 负例共 20 项断言；
   正例额外验证"同输入重跑 merged.json 字节一致"，并写三件套证据文件。
2. 新增 `eval/rubric.json`（11 项）与 `eval/metrics.py`：独立复算计数闭合、字段状态枚举、
   provenance 覆盖率、冲突真实性、来源缺口登记。
3. 新增 `references/blocked-reasons.md`：把退出码与 stderr 原文映射成拒绝码。
4. 新增 `scripts/pack.py`、`templates/checklist.json`、`README.md`、`WORKLOG.md`；
   `GITHUB_URL.txt` 改为统一首行链接。
5. `SKILL.md` 版本升到 2.0.0，补齐触发场景/输入/输出/一条命令/失败态/能力边界/自检七段；
   `references/output-contract.md` 补"产物清单"与"以下字段未经官方样例确认"。

### 为什么

- 原包没有任何自动断言，"能跑"只写在文档里；selftest 把结论变成每次可复现的断言。
- 合并类任务最容易"静默丢记录"，所以 metrics 第一项就查 `valid + dropped == rows`。
- 原包没有拒绝码表，负例无法判定"是否按预期拒绝"。

### 未解决

见 README 的"未验证"七条，核心是缺真实多库导出与平台固定案例。

## 本轮可复核迭代（2.0.3）

精确标识符合并未检查簇级备用 DOI/PMID，缺失字段可形成传递性误并桥。

已新增 1 个确定性探针，并保留原始回归。测试均为本地合成输入对照，不是官方评分或名次预测。

复现命令：

```bash
SKILL_ROOT=../../baselines/challenge-5c918ff0 python3 examples/identifier_conflict_test.py
python3 examples/identifier_conflict_test.py
python3 examples/selftest.py
```


## 本轮可复核迭代（2.0.4）

对照公开同类仓库（xxk-phy/bohr-federated-search 的多库响应适配与来源矩阵）补强：

- 新增 `scripts/source_adapters.py`：识别并适配 Crossref / OpenAlex / Europe PMC / Semantic Scholar
  原生 JSON 响应（容器与单条 JSONL），映射标题、作者、年份、DOI、PMID、期刊、类型为统一扁平字段；
  未识别载荷不猜测，交回通用 walker。
- `scripts/merge_records.py`：JSON/JSONL 读取先走适配器，再回退 `walk_payload`；`source_db` 与
  `raw_locator` 保留原始定位。
- 新增 `examples/source_adapters_test.py`（18 项检查）。

范围：仅修改隔离候选副本；未上传、未送评、未修改历史 ZIP。证据性质：本地合成对照与原始回归，不是官方成绩。

复现命令：

```bash
python3 examples/source_adapters_test.py
python3 examples/identifier_conflict_test.py
python3 examples/selftest.py
```
