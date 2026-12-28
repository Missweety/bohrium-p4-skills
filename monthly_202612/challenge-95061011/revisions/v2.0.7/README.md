# README（challenge-95061011 多文档比较与整合）

版本 v2.0.7。入口 `scripts/run_case.py`。本包只交 Skill 与脚本，不含预制答案；
`result.json`、`comparison_matrix.csv` 必须由运行时执行生成。

## 怎么跑

```bash
python3 scripts/run_case.py --input /input --output /app/output --work /app/work
python3 scripts/run_case.py --input ./case_dir --output ./out --work ./work   # 本地
python3 examples/selftest.py                                                 # 1 正例 + 2 负例
python3 eval/metrics.py --out ./out --case ./case_dir                        # 独立复算
python3 scripts/pack.py                                                      # 打包 + 上限核对
```

依赖：Python 3.9+ 标准库。有 poppler 时 PDF 版式更佳，缺失自动降级并在 `tier` 标注。

## 复用

本轮保留既有脚本逻辑，未重写；新增文件只补缺口。

| 模块 | 作用 |
|-|-|
| `scripts/run_case.py` | 主入口：读契约 → 发现材料 → 逐文档抽取 → 比较矩阵 → 复核 → 落盘 |
| `scripts/doc_extract.py` | PDF/TeX/DOCX/MD/TXT 抽取与页/节/句索引 |
| `scripts/field_extract.py` | 按 `target-fields.json` 逐字段取值、给锚点与逐字引文 |
| `scripts/compare_docs.py` | 字段×文档矩阵、可比性六项、冲突归因、不可比子集 |
| `scripts/contract_map.py` | 契约字段归一与兜底补 `null` |
| `scripts/audit_result.py` / `review_fields.py` / `pdf_text_fallback.py` | 独立复核、复核表、PDF 无文本层降级 |
| `resources/` | 字段词表、抽取口径、验收清单 |

## 新写

- `references/blocked-reasons.md`：9 类降级/拒绝原因，逐条写触发条件与必须写明的字段。
- `references/output-contract.md`：改为「产物 | 是否必需 | 字段 | 生成条件」表，末尾列未确认项。
- `eval/rubric.json` + `eval/metrics.py`：9 条可机检项（契约、文档识别、矩阵覆盖、锚点、逐字引文、
  不编造取值、CSV 与 JSON 一致、status 诚实），`metrics.py` 不 import 入口。
- `examples/selftest.py`：合成夹具（DOC-A/DOC-B 两篇），正例 15 项 + 负例 9 项断言，
  正例输出目录写 `run.log`、`journal.jsonl`、`result_snapshot.sha`。
- `scripts/pack.py`、`templates/checklist.json`（14 项）、README、WORKLOG、`GITHUB_URL.txt`。
- `SKILL.md`：版本升到 2.0.0，补「失败态」判定表、「自查与复算」命令、「能力边界」。

## 未验证

1. **官方字段表与工作单文件名未确认**：本包按 `target-fields.json` 与 `comparison-workorder.json` 实现，
   已在 `references/output-contract.md` 末尾列出别名与待确认项；官方若用别的键名会走 `target_fields_missing`。
2. **未在平台 3 个固定案例上跑过**：本轮只用自造的两篇合成 Markdown 文档验证（无 PDF/TeX）。
3. **PDF 文本层与跨页表格未实测**：`pdf_text_fallback.py` 的降级路径未在真实扫描件上验证。
4. **单文档情形**：工作单缺失时只抽主文档，`multi_document=false`，跨篇对照结论不成立（状态会降为 `partial`）。
5. **`comparison` 是否属官方契约字段未确认**：现放在 `comparison` 下，可能需要顶层展开。
6. **`limits` 在部分分支落成对象而非字符串**：`case.json` 契约要求 string 时需在 `contract_map` 侧统一（本轮未改）。
7. **语义可比性**：脚本只能判断字段/单位/材料是否同名，不能判断两篇实验条件是否真的可比。

## 历史复核记录（2.0.5）

跨文档比较的研究身份、单位/指标上下文与多文档语义绑定不足。

已新增 3 个确定性探针，并保留原始回归。`docset_review_test.py` 为 candidate-only；其余测试通过 `--skill-dir` 对同一输入运行 baseline 与候选。测试均为本地合成输入对照，不是官方评分或名次预测。

复现命令：

```bash
python3 examples/study_identity_test.py --skill-dir ../../baselines/challenge-95061011 --label baseline --artifacts ../../bohrium/probe_artifacts/challenge-95061011/study_identity_test/baseline
python3 examples/study_identity_test.py
python3 examples/semantic_test.py --skill-dir ../../baselines/challenge-95061011 --label baseline --artifacts ../../bohrium/probe_artifacts/challenge-95061011/semantic_test/baseline
python3 examples/semantic_test.py
python3 examples/docset_review_test.py
python3 examples/selftest.py
```


## v2.0.6

使用 python3 examples/isolation_test.py 核对来源隔离和比较结果。多文档复核命令及边界见 SKILL.md 末节。ITERATION_REPORT.md 和 iteration_results.json 对应历史版本 v2.0.5。

## v2.0.7 从原文到对照结论

例如，同一段方法描述同时给出了 pH 和接触时间。复核表保留两行，来源索引把这两个字段都指向该段。即使交换文档顺序，候选引文也随文档回查。answer 列出每篇的值和定位。两份可比、独立、单位一致的报告才会在检查条件后计算简单差值，百分数相减用百分点表示。不同条件、同研究多报告和缺少原文的情况分开显示。

运行 python3 examples/contract_test.py 复测。合成测试通过数从 v2.0.6 的 5/36 增至 36/36，覆盖输入目录、字段表、来源、引文、复核表、计算及异常情况。测试只涉及给定字段和材料，未验证自动判断任意研究是否可比的能力。
