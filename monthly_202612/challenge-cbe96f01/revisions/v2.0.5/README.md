# README

题目：论文质量审查 · 引用与事实核验（`challenge-cbe96f01`，2026-12 玻尔月赛）。
本包只交 Skill 与运行脚本，不含预制答案：所有 `result.json` / `review-report.md` 必须由平台运行时读取真实材料生成。

版本：v2.0.0。

## 怎么跑

```bash
python3 scripts/audit.py prepare  --input /input --out /app/work/audit
# 读完 source-index.md 与原图后，把 review-template.json 填成 /app/work/reviewed.json
python3 scripts/audit.py render   --evidence /app/work/audit/evidence.json --review /app/work/reviewed.json --case /input/case.json --out /app/output
python3 scripts/audit.py selfcheck --result /app/output/result.json --case /input/case.json --evidence /app/work/audit/evidence.json --out /app/work

python3 examples/selftest.py     # 1 正例 + 2 负例，真实调用入口
python3 eval/metrics.py          # 独立复算正例产物，全过退出码 0
python3 scripts/pack.py          # 打包 + sha256 + 文件数/单文件/总量核对
```

依赖：Python 3.10+，标准库即可；PDF 文本抽取用系统 `pdftotext`。不联网、不写死绝对路径。

## 复用

- `scripts/audit.py`：`prepare`（建物理页/段索引）→ `render`（逐字校验后渲染）→ `selfcheck`（交付前门禁）三段式；三个子命令都在 v2.0.0 前既有并保留，本轮未改写逻辑。
- `references/output-contract.md`：原有接口说明保留，本轮补“产物清单”表与未确认项。
- `examples/selftest.py`、`eval/`、`templates/checklist.json`、`scripts/pack.py` 为本轮新增。

## 新写

- `examples/fixtures/case/`：三份**合成**夹具（`合成稿件（非真实论文）`、`合成被引原文（示意）`、带 `output_contract` 的 `case.json`）。正例由 selftest 现场调用 `prepare` 建索引、再由夹具派生 `reviewed.json`（只搬运 evidence.json 里的真实段落定位与哈希），随后 `render` + `selfcheck`。
- `eval/rubric.json` + `eval/metrics.py`：10 条可复算检查，独立读取 `result.json` / `validation.json` / `evidence.json` / `result_snapshot.sha`，不 import 被测脚本。
- `references/blocked-reasons.md`：22 个拒绝码，逐条写触发条件与 `detail` 必含内容，覆盖输入缺失、字段非法、依赖缺失（无 `pdftotext`）、证据不足四类。
- `templates/checklist.json`：14 项交付前自检。
- `scripts/pack.py`：zip + sha256 + 资源上限核对，输出到包外 `dist/`。

## 未验证（不要当成已成立）

1. **未在官方三个固定案例上运行**：夹具是纯文本合成材料，真实 PDF 的分页、双栏、脚注、图内文字未验证。
2. **`case.json` 真实键名未确认**：只按别名表兼容；官方若用别的键名，`case_id` 可能为空。
3. **`output_contract` 嵌套写法未穷尽**：已兼容裸列表、`fields`、`required`，其它包装层未验证。
4. **`judgment`/`severity` 枚举未与平台对齐**：本包用 7 值 + 3 档，官方命名未知。
5. **扫描件/OCR 路径未跑过**：无 `pdftotext` 时记录 `unreadable`，但没有实测 OCR 回退。
6. **语义判断不在脚本能力内**：脚本只验证“引文是否逐字存在、来源是否同一版本”，判断是否成立仍由 Agent 负责。
7. **官方评测口径未知**：本包 `eval/metrics.py` 只复算自建 rubric，不代表平台评分。
8. **合成夹具只覆盖 1 条 finding**：多条 finding、重复 id、跨文件引用的组合未在自测中覆盖。

## 本轮可复核迭代（2.0.2）

not significant/不显著被当成显著性自述，产生伪统计矛盾候选。

已新增 1 个确定性探针，并保留原始回归。测试均为本地合成输入对照，不是官方评分或名次预测。

复现命令：

```bash
SKILL_ROOT=../../baselines/challenge-cbe96f01 python3 examples/negated_significance_test.py
python3 examples/negated_significance_test.py
python3 examples/selftest.py
```


## 本轮可复核迭代（2.0.3）

- 新增 `scripts/gain_tool.py`（compare / inject / verify：findings 集合差、gold 命中率、防手填校验）。
- 新增 `examples/gain_test.py`（8 项本地检查，非官方评分）。

```bash
python3 examples/gain_test.py
python3 examples/selftest.py
```


## v2.0.4 复核说明

显著性核查按句和分号分隔的分句匹配，支持科学计数法。每条提示保留原段落，供复核者确认具体结局和预设阈值。同一句含多种结局时仍需逐项核对。


## v2.0.5 复核说明

同一分句明确给出 α、alpha 或显著性水平时，优先使用该阈值。未声明时仅以 0.05 提示复核。对多个阈值、跨句限定、不同结局或多重比较，须人工回查分析计划。提示不等于统计错误。
