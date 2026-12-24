# WORKLOG

## 2026-12-04 · v2.0.0

目标：把包补齐成统一规范的可复核交付，不改动既有入口逻辑。

1. **`SKILL.md` 补契约层**：frontmatter 改为 `version: 2.0.0`；新增“触发场景 / 输入 / 输出 / 一条命令 / 失败态 / 能力边界 / 自检”七段（中英标题并列，正文为英文以与原文档一致）。原 6 步流程与 `references/review-checklist.md` 引用保留。
2. **新增 `examples/selftest.py`**：21 项断言，1 正例（`extract`→`verify`，`quote-check.status=ok`）+ 2 负例（伪造引文、定位缺单元，均退出码 1）。此前没有任何自动断言。
3. **新增 `examples/fixtures/case/`**：两份合成夹具，内容自标“合成/非真实论文”。
4. **新增 `eval/rubric.json` + `eval/metrics.py`**：13 条检查；其中 `quote_literal_recompute` 与 `source_hash_recompute` 由 metrics 自行重算，不复用入口代码。
5. **新增 `references/blocked-reasons.md`**：18 个拒绝码，逐条写触发条件与 `detail` 必含内容。
6. **`references/output-contract.md` 补产物清单表 + 7 条未确认项**（原文件只有一段说明，没有表格）。
7. **新增 `templates/checklist.json`（14 项）、`scripts/pack.py`、`README.md`、`WORKLOG.md`**。

未改动：`scripts/evidence.py`、`references/review-checklist.md`、`GITHUB_URL.txt`。

本轮实跑（本机，非官方评测）：selftest 21/21 通过；metrics 13/13 通过；pack 资源上限通过。

已知短板（已写入 README 未验证）：`result.json` 不由脚本生成，故本包的可机检范围只到 `quote-check.json`；扫描页豁免路径没有真实夹具。

## 本轮可复核迭代（2.0.2）

空 findings 数组可得到验证成功，形成空审查伪通过。

已新增 1 个确定性探针，并保留原始回归。测试均为本地合成输入对照，不是官方评分或名次预测。

复现命令：

```bash
SKILL_ROOT=../../baselines/challenge-16d4414d python3 examples/nonvacuous_review_test.py
python3 examples/nonvacuous_review_test.py
python3 examples/selftest.py
```

