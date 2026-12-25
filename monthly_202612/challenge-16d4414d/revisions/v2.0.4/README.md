# README

题目：论文质量审查 · 论文逻辑与论证审查（`challenge-16d4414d`，2026-12 玻尔月赛）。
本包只交 Skill 与运行脚本，不含预制答案：`review.json` / `result.json` / `review.md` 必须由平台运行时读取真实材料生成。

版本：v2.0.0。

## 怎么跑

```bash
python3 scripts/evidence.py extract --input /input --out /app/work/evidence.json
# 读完全部可读单元后写 /app/output/review.json（含 claims/findings/facet_status）
python3 scripts/evidence.py verify --index /app/work/evidence.json \
        --review /app/output/review.json --out /app/work/quote-check.json
# 再按运行时 output_contract 写 /app/output/result.json 与 /app/output/review.md

python3 examples/selftest.py     # 1 正例 + 2 负例，真实调用入口
python3 eval/metrics.py          # 独立复算正例产物，全过退出码 0
python3 scripts/pack.py          # 打包 + sha256 + 资源上限核对
```

依赖：Python 3.10+，标准库；PDF 抽取用系统 `pdftotext`。不联网、无硬编码路径。

## 复用

- `scripts/evidence.py`（`extract`/`verify`）：v2.0.0 前既有，本轮未改动逻辑。
- `references/review-checklist.md`：原有对抗式检查清单保留。
- `references/output-contract.md`：原有契约说明保留，本轮补产物清单表与 7 条未确认项。

## 新写

- `examples/fixtures/case/`：两份**合成**夹具（`合成稿件（非真实论文，仅用于自测）` 与带 `output_contract` 的 `case.json`）。
- `examples/selftest.py`：真实调用 `extract` → 由 `evidence.json` 的行级单元派生 `review.json`（只引用真实行文本）→ `verify`；负例覆盖 `quote_not_found_at_locator` 与 `locator_unit_missing`，两者都以退出码 1 结束。正例目录由 selftest 生成 `run.log`、`journal.jsonl`、`result_snapshot.sha`（快照对象为入口产物 `quote-check.json`）。
- `eval/rubric.json` + `eval/metrics.py`：13 条检查，独立读取 `evidence.json`/`review.json`/`quote-check.json`，并自己重算引文命中与源文件哈希。
- `references/blocked-reasons.md`：18 个拒绝码，覆盖输入缺失、字段非法、依赖缺失（无 `pdftotext`）、证据不足四类。
- `templates/checklist.json`、`scripts/pack.py`、`README.md`、`WORKLOG.md`。

## 未验证（不要当成已成立）

1. **未在官方三个固定案例上运行**：夹具为 Markdown 合成稿；真实 PDF 的分页/双栏、DOCX 图表、扫描页未验证。
2. **`result.json` 不由脚本生成**：本包入口只产出 `evidence.json` 与 `quote-check.json`，`result.json`/`review.md` 由 Agent 按契约映射，因此 `eval/metrics.py` 不检查 `result.json` 字段。
3. **扫描页豁免路径未实测**：`accepted_unverified` 依赖“该页无可抽取文本 + finding 写明理由”，本轮没有真实扫描件夹具。
4. **`findings[].type` 与 `severity` 枚举未与平台对齐**。
5. **`coverage` 口径自定**（`pages_total`/`covered`），平台要求未知。
6. **`verify` 只做逐字匹配**：空白归一之外（连字、软连字符）的等价写法未验证。
7. **符号链接与超大文件未做压力测试**。
8. **合成夹具只覆盖 1 条 finding**：多 finding、跨文件证据、`unverified` 组合未在自测中覆盖。

## 本轮可复核迭代（2.0.2）

空 findings 数组可得到验证成功，形成空审查伪通过。

已新增 1 个确定性探针，并保留原始回归。测试均为本地合成输入对照，不是官方评分或名次预测。

复现命令：

```bash
SKILL_ROOT=../../baselines/challenge-16d4414d python3 examples/nonvacuous_review_test.py
python3 examples/nonvacuous_review_test.py
python3 examples/selftest.py
```



## 2.0.3 复核说明

复核时从原件重新提取文本，核对索引单元与文件指纹。每处引文仅使用一个正整数定位字段。索引与原件不符时先重建索引。文字匹配不能证明推论成立。


## v2.0.4 引文核验

逐字核验时保留完整词和数值。例如原文为 15.2%，仅截取 5.2% 或 15 会被标记为不匹配。遇到范围、连字符或公式时请引用完整上下文。该检查不判断语义或统计有效性。
