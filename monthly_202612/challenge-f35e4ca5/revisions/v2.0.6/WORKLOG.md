# Worklog — challenge-f35e4ca5

## Round 2（2026-12-04）按统一规范 v2.0.0 补齐交付物

目标：给已有端到端入口补"可复现断言 + 独立复算 + 拒绝码"，不改抽取逻辑。

### 改了什么

1. 新增 `examples/selftest.py`：真实调用 `run_case.py`，1 正例（`status=success`、
   tier=plain-text、1 表 4 行 12 个数值、A3/A4/A5 全通过）+ 2 负例，共 28 项断言。
2. 新增 `eval/rubric.json`（16 项）与 `eval/metrics.py`：用材料 CSV 复算表格行数与数值个数，
   校验锚点格式、审计项、图片像素不虚报、无绝对路径。
3. 新增 `references/blocked-reasons.md`：status/stderr → 拒绝码映射。
4. 新增 `scripts/pack.py`、`templates/checklist.json`、`README.md`、`WORKLOG.md`；
   `GITHUB_URL.txt` 改为统一首行链接。
5. `SKILL.md` 版本升到 2.0.0：段落改为触发场景/输入/输出/一条命令/失败态/能力边界/自检，
   补字段读者表；`references/output-contract.md` 追加"产物清单"与"未确认字段"。

### 为什么

- 原包只有一段"本机实测"文字，没有可重复断言；现在每次都能复现 28 项。
- 数值类任务最怕"计数虚报"，metrics 用材料 CSV 独立复算行数与数值个数，而不是信 `coverage`。
- 负例实测发现两个真实缺陷：退出码恒为 0、仅有表格时 `success` 但 `parsed=null`。
  两条都写进 README 的"已知缺陷"，没有粉饰。

### 未解决

见 README 的"已知缺陷"与"未验证"，核心是 PDF/图片路径未跑、缺平台固定案例。

## 本轮可复核迭代（2.0.5）

表格边界、重复表头、缺失单元格、单位前缀与非有限值检查不足。

已新增 2 个确定性探针，并保留原始回归。`docset_review_test.py` 为 candidate-only；其余测试通过 `--skill-dir` 对同一输入运行 baseline 与候选。测试均为本地合成输入对照，不是官方评分或名次预测。

复现命令：

```bash
python3 examples/semantic_test.py --skill-dir ../../baselines/challenge-f35e4ca5 --label baseline --artifacts ../../bohrium/probe_artifacts/challenge-f35e4ca5/semantic_test/baseline
python3 examples/semantic_test.py
python3 examples/table_boundary_test.py --skill-dir ../../baselines/challenge-f35e4ca5 --label baseline --artifacts ../../bohrium/probe_artifacts/challenge-f35e4ca5/table_boundary_test/baseline
python3 examples/table_boundary_test.py
python3 examples/selftest.py
```

