---
name: methods-statistics-audit
description: 审查论文设计、变量、模型、样本量和统计报告，核对统计条件与原文证据，产出可交办的审查单。
version: 2.0.0
---

# 研究方法与统计审查

版本 2.0.0

## 触发场景

- “审查研究方法和统计” → 五面检查矩阵、逐条证据、严重度和修订建议。
- “p 值和置信区间矛盾吗” → 先核对同一估计量、单双侧与多重比较，再计算候选。
- “只提供汇总表能查什么” → 交可复算数值、缺失假设和需原始数据的问题。

输入是全文、方法、补充材料与统计输出。输出是按影响排序的可读审查单，包含原句、问题类型、可复核依据及具体修改方案。

## 输入

- `/input/case.json`（键名兼容 `case_id`/`caseId`/`id`）、`/input/task.md`、稿件与被引原文/补充材料（`.pdf`/`.docx`/`.txt`/`.md`/`.tex`/`.csv`）。
- 统计复算另需一份显式转写的 JSON 数组（字段 `id`/`p`/`ci`/`estimate`/`arms`/`scale`/`sidedness`/`confidence`/`alpha`/`same_adjustment`/`matched_test_ci`）。
- 缺字段的行为：无 `output_contract` 时按本包默认字段输出并在 `limits` 注明；无素材时 `status=failed` 并写 `unreadable`，**不猜内容**；`same_adjustment`/`matched_test_ci` 未核对原文一律不填 `true`。

## 输出

| 产物 | 给谁看 |
|---|---|
| `result.json` | 平台：`status`/`uncertainty`/契约字段；作者：`findings` 逐条可回复 |
| `validation.json` | 复核人：`passed`、被拒条目、未完成 facet |
| `review-report.md` | 作者：按影响排序的问题 + 可直接替换的修订句 |
| `stat-check.json` | 复核人：逐行算术候选与不可比说明 |
| `evidence.json` / `review-template.json` | Agent：定位索引与待填模板 |

字段与生成条件见 `references/output-contract.md`；拒绝码见 `references/blocked-reasons.md`。

## 一条命令

```bash
python3 scripts/audit.py prepare --input /input --out /app/work/audit
```

完整流程（填写 reviewed.json → render → 可选 check_statistics）见 README。

## 失败态

- `failed`：无任何可读材料，或 `evidence`/`review` 读不出，或素材被改写。必须写明缺哪个文件、哪条异常原文。
- `partial`：缺 facet 覆盖、有 finding 被 `validation.rejected`（引文不在原文、引文短于 12 字符、来源哈希不符）、或存在 `unfinished_facets`。必须逐条列出原因。
- `check_statistics`：单行结构错误记 `invalid_row`/`invalid_arms` 并继续检查其余行，只要有无效行即以退出码 1 结束。
- 注意：`audit.py` 的两个子命令退出码固定为 0，拒绝状态写在 `preparation.json`/`validation.json` 里，复核时必须读这两个文件。

## 能力边界

- 不做文献检索与在线核验，不判断研究结论的学术价值，不替代作者判断。
- 不重算未报告的量：缺均值/SD/n 就报“估算不可复核”，不伪造样本量或事后 power。
- 不处理配对/重复测量推断（只在文本层面提示需改用配对检验）。
- 不做润色、翻译、代写审稿意见。

## 自检

```bash
python3 examples/selftest.py   # 1 正例 + 2 负例，打印“N 项断言，M 项失败”
python3 eval/metrics.py        # 独立复算，全过退出码 0
```

## 五面审查

1. 研究设计。明确实验单位、分析单位、独立重复、对照、随机化、盲法及选择偏倚。随机分配须有原文依据；观察性研究中的关联和干预因果分开。多孔/多图像来自同一对象时检查聚类/层级处理，避免把技术重复当独立样本。
2. 变量定义。列结局、暴露、协变量、取值、单位、分类切点、缺失与排除规则，对齐稿件和表格。缺数据处理说明属于报告缺口，先给出所读范围。
3. 统计方法。独立/配对、重复测量、二元/连续/计数/生存结局与模型匹配。检查残差、方差、模型收敛、多重比较检验族、交互项和敏感性分析。仅用 Shapiro p 值不决定检验选择；小样本与非正态并非自动证明某检验无效。
4. 样本量。检查事前效应假设、alpha、目标 power、脱落率、分组比例与实际入组/分析量。缺这些信息则报估算不可复核，不能伪造样本量。事后 observed power 不用来替代区间精度。
5. 结果报告。核对效应量、置信水平、CI、p 值、统计量、自由度与样本量。差值零效应为 0，比值为 1。只有同一 estimand、相同校正、匹配的双侧检验及 95% CI/alpha=.05 才比对显著性；舍入或 bootstrap 非对偶区间需单列。负面结论需要等效/非劣检验或精度依据，p>.05 不证明相等。

显式转写原文报告量后可运行候选检查，原文位置仍需审查报告绑定。

```sh
python3 /skills/weekly-skill/scripts/check_statistics.py --input /app/work/reported-estimates.json --out /app/work/stat-check.json
```

该输入为 JSON 数组，字段示例见 references/example-output.md。same_adjustment 和 matched_test_ci 只有核对原文后才填 true。逐行独立检查：单行结构错误记为 `invalid_row`/`invalid_arms` 并继续检查其余行，不整批失败；`status=partial` 且退出码为 1 表示至少一行无法解析，`failed` 退出码为 1。先清楚区分确证错误、方法学风险、报告不足和建议，再按对主要结论的影响排严重度。参考 facts、citation_support、methods、statistics、logic、academic_norms 的覆盖口径，五面矩阵须在成品报告展开。

## 验收

- 五面矩阵每项有已读范围、结论和证据，未知项不漏记。
- 所有计算保留输入、公式适用条件、输出和复算方法。
- 每条意见解释其影响，并给作者可执行的修改方案。

## 执行与交付

Python 3.10+，无必装 Python 第三方包。PDF 文本抽取使用已有 pdftotext，DOCX 用标准库，扫描页按现场工具渲染或 OCR 并核对数字。依赖不可用时记录具体文件、页和限制。读完整 /input/case.json、任务和 environment/resources.yaml（存在时），从实际声明找到稿件、被引原文、补充材料和数据。清单相对路径从清单目录解析。正式案例只在运行时取得。

用实际材料目录生成证据索引与待填审查单。初次命令产出的是输入证据和检查模板，随后由 Agent 阅读原文并写出本题科学判断。

```sh
python3 /skills/weekly-skill/scripts/audit.py prepare --input /input --out /app/work/audit
# 阅读 source-index.md 与原图，填写 review-template.json 为 /app/work/reviewed.json
python3 /skills/weekly-skill/scripts/audit.py render --evidence /app/work/audit/evidence.json --review /app/work/reviewed.json --out /app/output
```

每条 findings 包含 id、facet、judgment、severity、basis、action 和 evidence。每项证据包括 source_id、locator、quote、sha256，直接从 evidence.json 复制定位和哈希，摘录实际原文。quote 必须来自该文件该段，改变材料后重新建索引。比对前统一空白、连字和软连字符；归一后少于 12 个字符的 quote 记为不足，避免把单词碎片当证据。judgment 可为 confirmed_error、evidence_gap、recommendation、supported、partial_support、unsupported、unable_to_determine；严重度 major/minor/informational。重要结论缺证据或影响核心结果为 major，局部可修报告问题为 minor，建议为 informational。具体解释后果，避免仅靠关键词或未发现某词就推定研究未执行该步骤。

checks 逐项覆盖 facts、citation_support、methods、statistics、logic、academic_norms。完成项用 checked 并带真实证据；未读或资料缺失用 not_checked 并说明，已读但无法判断用 unable_to_determine 并说明。找不到问题时可 findings=[]，同时交有依据的检查覆盖记录。

第一成品为 /app/output/review-report.md 的可交办审查报告，并保存结构化 result.json 和实际引用的附件。核对 validation.json：`passed=true` 仅在六个检查面全部为 checked（not_checked 与 unable_to_determine 均计未完成）、无拒绝条目、`unfinished_facets` 为空且 status 非 failed 时成立。修正来源绑定后再交。脚本原生 JSON 是通用审查格式；按当前 output_contract 调整所有字段、嵌套、枚举、指定文件名和 case_id，保留真实来源、状态、不确定性及修改记录。先保存诚实的部分结果，在 900 秒/64 请求内留时间完成成稿。遇到无正文、坏文件、缺引文或网络失败，用真实失败与待核项落盘。

references/output-contract.md 说明接口；references/example-output.md 给出合成示例，SMOKE.md 是已执行的本地回归。

## 改动记录

1.0.0 新建专项审查流程、双侧证据绑定、可读报告及异常回归。
1.1.0 修复本地复现缺陷：validation.passed 在检查面未完成时误判通过；过短 quote 及换行差异导致证据假通过/假失败；caseId 别名未识别导致 case_id 为空；单行统计输入异常使整批失败且退出码为 0。新增 quote ≥12 字符与空白归一、unfinished_facets、逐行 invalid_row 与真实退出码。
2.0.0 补统一规范：SKILL 增加触发场景/输入/输出/一条命令/失败态/能力边界/自检；新增 `examples/selftest.py`（24 项断言，1 正例 + 2 负例）、合成夹具、`eval/rubric.json` + `eval/metrics.py`、`references/blocked-reasons.md`、`templates/checklist.json`、`scripts/pack.py`、README 与 WORKLOG。`scripts/audit.py`、`scripts/check_statistics.py` 逻辑未改。
