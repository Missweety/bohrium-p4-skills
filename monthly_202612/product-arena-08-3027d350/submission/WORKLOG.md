# Worklog — product-arena-08-3027d350

## Round 2（2026-12-04）按统一规范 v2.0.0 补齐交付物

目标：把"结构恢复"从一份长流程说明，变成可复现、可拒绝的最小交付包；不改解析逻辑。

### 改了什么

1. 新增 `examples/fixture/`（合成单页 markdown：3 级标题、图注、表注、表格、参考文献）与
   `examples/selftest.py`：真实串起 `init → index → doc_structure → emit → check`，
   1 正例 + 2 负例共 26 项断言；正例逐节核对"标题行号指向原文"。
2. 新增 `eval/rubric.json`（15 项）与 `eval/metrics.py`：独立复算块计数、行号边界、
   章节层级不跳跃、定位表覆盖、绝对路径检查。
3. 新增 `references/blocked-reasons.md`：把退出码与状态映射成拒绝码
   （含 `corpus_missing`、`case_invalid`、`unreadable_page` 等）。
4. 新增 `scripts/pack.py`、`templates/checklist.json`、`README.md`、`WORKLOG.md`；
   `GITHUB_URL.txt` 改为统一首行链接。
5. `SKILL.md` 版本升到 2.0.0：补"一条命令""自检""能力边界"与字段读者表；
   `references/output-contract.md` 追加"产物清单"与"未确认字段"。

### 为什么

- 原包流程 8 步但没有自动断言；selftest 用一条链跑通前 3 步 + 落盘 + 自检。
- 结构类任务最容易"行号漂移"和"绝对路径"，metrics 单列这两项。
- 负例需要可判定：`corpus_missing` 走 exit=2 分支，`case_invalid` 走 blocked 契约分支。

### 未解决

见 README 的"未验证"七条，核心是 PDF/扫描件/表格结构化未覆盖，缺平台固定案例。
