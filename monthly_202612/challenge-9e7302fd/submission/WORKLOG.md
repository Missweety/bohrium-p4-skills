# WORKLOG

## 2026-12-04 · v2.0.0

目标：把包补齐成统一规范的可复核交付，不改动既有入口逻辑。

1. **`SKILL.md` 补契约层**：frontmatter 加 `version: 2.0.0`；新增触发场景/输入/输出/一条命令/失败态/能力边界/自检七段；原“五面审查”“验收”“执行与交付”保留。原因：评审需只看 SKILL.md 就能调用并判断失败态。
2. **新增 `examples/selftest.py`**：24 项断言，1 正例（`prepare`→`render`，`status=success`、`validation.passed=true`）+ 2 负例。原来只有人工 SMOKE，拒绝路径从未被断言过。
3. **新增 `examples/fixtures/case/`**：两文件合成夹具，内容自标“合成/非真实论文”。
4. **新增 `eval/rubric.json` + `eval/metrics.py`**：10 条检查，含 12 字符引文下限、源绑定、双侧证据、facet 覆盖、快照哈希。
5. **新增 `references/blocked-reasons.md`**：25 个拒绝码，逐条写 `detail` 必含内容与退出码语义。
6. **`references/output-contract.md` 补产物清单表 + 7 条未确认项**。
7. **新增 `templates/checklist.json`（14 项）、`scripts/pack.py`、`README.md`、`WORKLOG.md`、`GITHUB_URL.txt`**。

未改动：`scripts/audit.py`、`scripts/check_statistics.py`、`SMOKE.md`、`references/example-output.md`。

本轮实跑（本机，非官方评测）：selftest 24/24 通过；metrics 10/10 通过；pack 资源上限通过。

已知短板（已写入 README 未验证）：入口退出码固定 0，拒绝只体现在 `validation.json`；平台若只看退出码会漏判。
