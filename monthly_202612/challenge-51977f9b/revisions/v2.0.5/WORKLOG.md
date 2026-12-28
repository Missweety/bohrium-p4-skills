# Worklog

## Round 3 — 补验证层与契约入口（v2.0.0）

目标：不动 `synthesis.py`，把"协议冻结 → 两阶段纳排 → 段落级证据 → 计数闭合"这条链变成可机检。

### 改了什么

1. `SKILL.md`：补 frontmatter `version: 2.0.0`（原为正文里写 1.1.0）；补
   「触发场景 / 输入 / 输出 / 一条命令 / 失败态 / 能力边界 / 自检」七段。
2. 新增 `examples/selftest.py`：合成两篇材料，真实跑 `prepare` → 构造 `synthesis.json` →
   `assemble --systematic`；2 个负例（空语料、条款定义为空）。
3. 新增 `eval/metrics.py` + `eval/rubric.json`：14 项独立复算。
4. 新增 `references/blocked-reasons.md`：14 个码，其中 12 个是脚本真实错误原文。
5. 新增 `templates/checklist.json`、`scripts/pack.py`、`README.md`、`WORKLOG.md`。
6. `references/output-contract.md`：补「产物清单」与「以下字段未经官方样例确认」两节。

### 为什么

- 本包最容易"看起来完成"的地方是流程计数：自测把 `flow.closed`、`validation.passed`、
  `systematic_quality_present` 都设成硬断言，避免用未闭合的流程出综述。
- `assemble` 的严格度很高（claim 必须带 `kind`、evidence 必须带段落 sha256、gap 必须带
  `basis_type`），所以自测的 `synthesis.json` 全部按 `sources.json` 里的真实段落生成，
  不手写假引文。

### 实测结果

- `python3 examples/selftest.py` → 21 项断言，0 失败（status=success、validation passed、flow closed）。
- `python3 eval/metrics.py` → 14/14 通过。
- 负例 N1：空语料 → `status=failed`，`failures=1`，退出 1。
- 负例 N2：条款 `C1` 定义为空 → 退出 1，error 原文 `protocol criteria need a non-empty definition: C1`。

### 未解决

见 README「未验证」八条；核心是缺真实 PDF/BIB 语料与官方 `result.json` 样例。

## Round 2 — v1.1.0（既有）

`source_id` 归一与 `source_id_original`；未解析记录在 prepare/assemble 双向报错；
空语料 assemble 直接失败；`study_id` 与 `included_studies`；`assemble --case` 契约回填。

## Round 1 — v1.0.0（既有）

协议冻结、两阶段纳排、质量评估、证据段落级绑定、flow 计数与四件产物。

## 本轮可复核迭代（2.0.2）

系统综述论断的研究绑定与多证据 facet 检查不足。

已新增 1 个确定性探针，并保留原始回归。`docset_review_test.py` 为 candidate-only；其余测试通过 `--skill-dir` 对同一输入运行 baseline 与候选。测试均为本地合成输入对照，不是官方评分或名次预测。

复现命令：

```bash
python3 examples/semantic_test.py --skill-dir ../../baselines/challenge-51977f9b --label baseline --artifacts ../../bohrium/probe_artifacts/challenge-51977f9b/semantic_test/baseline
python3 examples/semantic_test.py
python3 examples/selftest.py
```

