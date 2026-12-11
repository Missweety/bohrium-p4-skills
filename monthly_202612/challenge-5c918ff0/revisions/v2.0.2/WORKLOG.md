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
