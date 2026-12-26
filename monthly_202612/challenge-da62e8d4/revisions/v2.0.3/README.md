# README（challenge-da62e8d4 论文复现与方法验证）

版本 v2.0.1。入口 `scripts/run_case.py`。本包只交 Skill 与脚本，不含预制答案；
`result.json`、`reproduction_report.md` 必须由运行时真实执行生成。

## 怎么跑

```bash
python3 scripts/run_case.py --input /input --output /app/output --work /app/work
python3 scripts/run_case.py --input ./case_dir --output ./out --work ./work   # 本地
python3 examples/selftest.py                                                 # 1 正例 + 2 负例
python3 eval/metrics.py --out ./out --case ./case_dir                        # 独立复算
python3 scripts/pack.py                                                      # 打包 + 上限核对
```

依赖：Python 3.9+ 标准库。入口在退化输入下也返回 0 并写出降级 `result.json`；
"被拒绝"要看 `status` + 原因文本，不看退出码。

## 复用

本轮保留既有脚本逻辑，未重写；新增文件只补缺口。

| 模块 | 作用 |
| --- | --- |
| `scripts/run_case.py` | 主入口：读契约 → 索引材料 → 抽复现计划 → 逐条复算 → 独立复核 → 落盘 |
| `scripts/doc_index.py` | PDF/TeX/DOCX/MD/TXT 抽取与段落锚点（`p.N¶k` / JATS `p id` / `¶k`） |
| `scripts/repro_plan.py` | 五类依赖抽取（data/environment/parameters/commands/code）+ t/z/百分比复算 |
| `scripts/stats_check.py` | 确定性统计复算（不完全 Beta 求 t→p、erfc 求 z→p、百分比变化） |
| `scripts/audit_result.py` | 独立进程复核：从存储输入重算、核对引文与计数 |
| `resources/acceptance_checklist.md` | 交付前人工核对清单 |

## 新写

- `references/blocked-reasons.md`：8 类降级/拒绝原因，逐条写触发条件与 `detail` 必须包含的措辞。
- `references/output-contract.md`：改为「产物 | 是否必需 | 字段 | 生成条件」表，末尾列未确认项。
- `eval/rubric.json` + `eval/metrics.py`：9 条可机检项（结果存在、契约完整、claim 锚点、
  独立重算、summary 计数、status 诚实、无绝对路径、audit 记录、状态枚举）；
  `metrics.py` 用**数值积分**重算 t 尾概率，不 import 被测脚本。
- `examples/selftest.py`：合成论文夹具，1 正例 + 2 负例共 32 项断言；正例输出目录写
  `run.log`、`journal.jsonl`、`result_snapshot.sha`。
- `scripts/pack.py`、`templates/checklist.json`（14 项）、README、WORKLOG、`GITHUB_URL.txt`。
- `SKILL.md`：版本升到 2.0.0，补「失败态」判定表与「自检」段。
- `scripts/repro_plan.py`：修正一处误判——`from 12.5 % to 9.8 %` 里的 12.5% 是前后值本身，
  不再被当成"报告的变化幅度"去对照，改为 `not_checkable` 并写明原因。

## 未验证

1. **未在平台固定案例上跑过**：本轮只用自造的合成 Markdown 论文验证，未跑真实 PDF/TeX 论文。
2. **官方契约字段名未确认**：按 `case_id/status/answer/reproduction/evidence/sources/uncertainty/limits/change_log`
   实现，`references/output-contract.md` 末尾列出了待确认项；官方若换键名会走别名表或 `structured` 兜底。
3. **`status` 枚举未与平台核对**：本工具输出 `success`/`partial`/`blocked`/`failed`；
   若平台用 `ok` 等词需改映射（已在契约文档标注）。
4. **PDF 无文本层未实测**：`doc_index.py` 的降级路径（poppler 缺失、扫描件）只在代码层检查过，未用真实文件验证。
5. **t→p 数值积分与不完全 Beta 的极端参数**：`df` 很小（<3）或 `|t|` 很大（>20）时两者差异未做基准对照。
6. **公式/效应量类陈述未覆盖**：只支持 t(df)→p、z→p、前后值→百分比变化三类；
   F 检验、卡方、回归系数、置信区间重叠等不在能力范围内，会落到 `not_checkable`。
7. **"可复现"判定不含重跑模型**：本工具不训练、不下载数据，`success` 只表示"纸面关系自洽且依赖齐全"，
   不等于端到端复现成功。
8. **中文材料的关键词覆盖率**：`SECTION_PATTERNS` 的中文词只覆盖常见说法，未在中文论文上做召回率统计。

## 统计复核范围

按原文顺序逐项复算，同一 p 值不会分给前后两项检验。等号按报告精度比较，严格与非严格不等号分别处理。对单侧检验、歧义 p 值、非法自由度和零基线单独标记不可核验，并继续核对其余结果。百分比先核对增减方向。原因写入报告与 checks.csv。

运行 python3 examples/boundary_test.py 可复测 20 个合成输入。此项检查不判断研究设计是否合理，不能可靠解析跨句对应、复杂表格和调整后的多重检验。

GITHUB_URL.txt 指向本版源码。

## 本轮可复核迭代（2.0.2）

复现计算中的 CI 上下文与区间方法绑定检查不足。

从本包根目录运行以下合成案例。

复现命令：

```bash
python3 examples/ci_context_test.py
python3 examples/selftest.py
```


## v2.0.3 复核方法

区间反推仅适用于同一个估计量的双侧、对称正态 Wald 区间。多组混排、估计不在区间中心、单侧或 bootstrap 区间、百分号形式的 p 值均需复核。遇到因四舍五入看似不对称的区间，应索取未舍入值或标准误，不直接判定原文算错。

运行 python3 examples/scope_test.py 验证上述边界，再运行 python3 examples/selftest.py 检查完整流程。
