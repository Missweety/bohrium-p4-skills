# README

题目：系统性文献综述与证据综合（`challenge-51977f9b`）。
包内不含预制综述：`sources.json`、`review.md`、`evidence-matrix.json`、`flow.json`、`validation.json`、
`result.json` 都在运行时对真实材料生成。

## 运行与复核

使用 Python 3.10 或更高版本，在含 SKILL.md 的目录执行。材料目录使用 materials，协议和题录表分别保存为 protocol.json 和 records.json。以下相对路径可换成实际路径。PDF 提取需 pdftotext 或 pypdf，扫描页需另行识别。

```bash
python3 scripts/synthesis.py prepare --input materials --protocol protocol.json --records records.json --out work/review-sources
```

复制生成的 work/review-sources/synthesis-template.json 为 work/synthesis.json。保留 case_id、protocol_sha256 和 manifest_sha256，在副本中填写筛选、质量、主张和研究空白。逐条引用 work/review-sources/sources.json 中的原句和定位，sha256 是原始文件的摘要。复核时使用同一批原件和同一份冻结清单。

```bash
python3 scripts/synthesis.py assemble --sources work/review-sources/sources.json --work work/synthesis.json --systematic --out output
```

打开 output/review.md 查看综述、筛选数量、排除理由和质量依据。按 output/validation.json 检查错误与警告。数量闭合只表明题录均有去向，待复核项要逐条核对。原始决定和问题说明保存在 result.json 的 screening 中。若冻结版本不符，请重新准备资料并对照复核，不能只改摘要值。版本检查不能证明材料或判断的真实性。

## 本地合成测试

```bash
python3 examples/screening_test.py
python3 examples/source_test.py
python3 examples/semantic_test.py
python3 examples/qualifier_test.py
python3 examples/local_test.py
python3 examples/selftest.py
python3 eval/metrics.py
```

对比旧版时将 SKILL_ROOT 设为含旧版 SKILL.md 的目录，再运行新版 examples/screening_test.py。该检查覆盖两轮排除、缺全文、同研究多报告、研究空白定位、冻结清单混用和失败重跑后的旧产物。所有结果仅限本地输入。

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

## v2.0.3 分组与数值复核

对第二版证据格式中的直接陈述，逐条填写研究对象、指标和相关组别、时点。原文若为“A 组反应率 18%；B 组反应率 12%”，不可将 12% 写给 A 组。遇到 quantity_belongs_to_other_clause，请回查原句并拆分证据。若原文跨句省略主语，请人工确认后明确记录推断依据。脚本只识别部分分句与单位，不换算单位，也不能证明因果关系。

## v2.0.5 复查两轮筛选

按同一批题录比较排除条款、引文、全文状态和入选研究数。举例来说，若排除理由引用另一篇文章，程序把这条决定移入待复核，保留原决定，并从正式排除数中扣除。结果可从 review.md 的中文流程表回查，清单与草稿若来自不同批次，应重新准备材料。

运行 python3 examples/screening_test.py 可复测。相同合成检查在 v2.0.4 通过 4/26，在 v2.0.5 通过 26/26。检查能发现缺项、引用错位和批次混用。原文是否足以支持判断仍需阅读材料。
