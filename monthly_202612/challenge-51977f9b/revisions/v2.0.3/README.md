# README

题目：系统性文献综述与证据综合（`challenge-51977f9b`）。
包内不含预制综述：`sources.json`、`review.md`、`evidence-matrix.json`、`flow.json`、`validation.json`、
`result.json` 都在运行时对真实材料生成。

## 怎么跑

```bash
S=submission/scripts
python3 $S/synthesis.py prepare  --input <材料目录> --protocol <protocol.json> \
        --records <records.json> --out <work>/review-sources
# Agent 依据 sources.json 的段落（带 locator + sha256）写 <work>/review-sources/synthesis.json
python3 $S/synthesis.py assemble --sources <work>/review-sources/sources.json \
        --work <work>/review-sources/synthesis.json --systematic --out <out>

python3 examples/selftest.py   # 1 正例 + 2 负例
python3 eval/metrics.py        # 独立复算
python3 scripts/pack.py        # zip + sha256 + 上限核对
```

依赖：Python 3 标准库；不联网。

## 复用

沿用本包既有实现，逻辑未改写：

| 阶段 | 作用 |
|---|---|
| `synthesis.py prepare` | 编码回退解码、段落切分并给 `locator`/`sha256`、记录 `source_id` 归一与未解析报错、冻结 `protocol_sha256`、生成待填 `synthesis-template.json` |
| `synthesis.py assemble` | 两阶段纳排校验（含 `fulltext` 与题录矛盾）、质量评估逐域核对、交叉来源 `comparison/conflict` 要求 ≥2 来源、证据段落级哈希核对、`flow` 闭合、四件产物与 `result.json` |

## 新写

本轮只补验证层：

- `examples/selftest.py`：合成两篇可比材料（1200 h / 600 h，附 wt% 区间结论不同），
  真实跑 `prepare` → 用 `sources.json` 段落构造 `synthesis.json` → `assemble --systematic`；
  正例 17 项断言 + 2 负例（空语料、条款定义为空）；正例目录另写
  `run.log` / `journal.jsonl` / `result_snapshot.sha`。
- `eval/metrics.py`：14 项独立复算（flow 闭合、质量评估完整、证据 sha256 可对回段落）。
- `eval/rubric.json`、`references/blocked-reasons.md`、`templates/checklist.json`、
  `scripts/pack.py`、`README.md`、`WORKLOG.md`。

## 未验证

1. **真实 `case.json` / `output_contract` / `resources.yaml` 未见过**：`--case` 的契约映射只在合成输入上跑过。
2. **只在两篇 Markdown 合成材料上跑过**：PDF/DOCX/BIB/RIS 的解析分支未在真实文件上验证。
3. **`prepare` 失败时会先写出 `sources.json` 再退出**：自测因此不断言"目录无产物"，只断言错误原文；
   这一行为是否符合平台预期未知。
4. **`result.json.sources[]` 会记录解析后的绝对输入路径**：本机复跑无影响，换机后路径失效；
   复算脚本因此把该字段排除在"绝对路径"检查之外。
5. **质量评估的 domain 词表未定义**：脚本只要求 `domain/judgment/basis` 非空，评级口径未校准。
6. **PRISMA 流程计数**只做加总与闭合校验，未与真实 PRISMA 图的中间量（去重数、未得全文数）逐项核对。
7. **`--systematic` 之外的模式（快速综述）未验证**。
8. **`status` 枚举 `success/partial/failed` 是否与平台一致未知**。

## 本轮可复核迭代（2.0.2）

系统综述论断的研究绑定与多证据 facet 检查不足。

已新增 1 个确定性探针，并保留原始回归。`docset_review_test.py` 为 candidate-only；其余测试通过 `--skill-dir` 对同一输入运行 baseline 与候选。测试均为本地合成输入对照，不是官方评分或名次预测。

复现命令：

```bash
python3 examples/semantic_test.py --skill-dir ../../baselines/challenge-51977f9b --label baseline --artifacts ../../bohrium/probe_artifacts/challenge-51977f9b/semantic_test/baseline
python3 examples/semantic_test.py
python3 examples/selftest.py
```



## v2.0.3 分组与数值复核

对第二版证据格式中的直接陈述，逐条填写研究对象、指标和相关组别、时点。原文若为“A 组反应率 18%；B 组反应率 12%”，不可将 12% 写给 A 组。遇到 quantity_belongs_to_other_clause，请回查原句并拆分证据。若原文跨句省略主语，请人工确认后明确记录推断依据。脚本只识别部分分句与单位，不换算单位，也不能证明因果关系。
