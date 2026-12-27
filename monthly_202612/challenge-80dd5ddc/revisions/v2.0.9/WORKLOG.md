# Worklog

## 2026-12-14 v2.0.6 论断支持与交付总闸

同输入完整交付测试从旧版 0/17 到新版 17/17（按原 SKILL 已声明的 answer、审计和文件清单要求）。
新增 claim/quote 上下文锚点、否定/条件/不确定性/方向/因果检查，冲突与研究身份检查；损坏 JSON 写结构化错误。
emit/check 接入 quote_check 和 claims，失败不能声明 ok；复制审计、检索日志和版本清单。修复空目录及全部不可读仍返回 0。
原 18 项断言、16 项数值案例、12 项单位案例全部通过。结果来自合成材料，不代表官方分数。


## Round 3 — 补验证层与契约入口（v2.0.0）

目标：不动 `kernel.py` / `kb_map.py` / `kb_search.py` / `quote_check.py`，把"能跑、能机检、失败能定位"补成可复核证据。

### 改了什么

1. `SKILL.md`：版本升到 2.0.0；补「触发场景 / 输入 / 输出 / 一条命令 / 失败态 / 能力边界 / 自检」七段。
2. 新增 `examples/selftest.py`：合成 v1/v2 同名记录（85.0% vs 88.6%），真实驱动八个步骤；
   2 个负例（没有 `case.json`、引文数值被改写）。
3. 新增 `eval/metrics.py` + `eval/rubric.json`：8 项独立复算，含"引文是否逐字出现在材料原文"。
4. 新增 `references/blocked-reasons.md`：11 个码，区分脚本自带字段与依证据归类的码。
5. 新增 `templates/checklist.json`、`scripts/pack.py`、`README.md`；`GITHUB_URL.txt` 按规范只留仓库地址。
6. `references/output-contract.md`：补「产物清单」与「以下字段未经官方样例确认」两节。

### 为什么

- 本包的价值在"论断能翻回原文"，所以自测不只断言 `result.json` 存在，还断言
  `quote_check.verdict=pass`、`verify.unsupported_numbers=0`、`kernel.py check=PASS` 三道门。
- 自测必须验证失败路径：引文被改写时脚本会给 `not_verbatim` 并退出 1，这是最容易被"看起来通过"掩盖的一步。

### 实测结果

- `python3 examples/selftest.py` → 18 项断言，0 失败。
- `python3 eval/metrics.py` → 8/8 通过。
- 负例 N1：工作目录无 `case.json` → `contract.json:{status:blocked, missing:"case.json not found"}`，退出 1。
- 负例 N2：把 88.6% 改成 92.0% → `quote_check.json:results[0].status=not_verbatim`，退出 1。

### 未解决

见 README「未验证」八条；核心是缺真实 PDF/表格材料与官方 `result.json` 样例。

## Round 2 — v1.1.0（既有）

修复 `readable` 判定把 JSON 数组、`[Draft]` 开头 md 误标 unreadable；`quote_check` 增加按源文件核对与行号区间核对（`source_mismatch` / `source_not_in_corpus` / `locator_ok`）。

## Round 1 — v1.0.0（既有）

盘点 → 版本裁决 → 多轮检索 → 证据绑定 → 逐字核验 → 合成与缺证声明的十一步流程。

## 本轮可复核迭代（2.0.6）

完整知识库交付中的语义 facet、空输入与无覆盖回答检查不足。

已新增 1 个确定性探针，并保留原始回归。`docset_review_test.py` 为 candidate-only；其余测试通过 `--skill-dir` 对同一输入运行 baseline 与候选。测试均为本地合成输入对照，不是官方评分或名次预测。

复现命令：

```bash
python3 examples/semantic_test.py --skill-dir ../../baselines/challenge-80dd5ddc --label baseline --artifacts ../../bohrium/probe_artifacts/challenge-80dd5ddc/semantic_test/baseline
python3 examples/semantic_test.py
python3 examples/selftest.py
```

