---
name: weekly-skill
description: Split paper passages into evidence-bound scientific assertions, record source identity and scope, and export reviewable Nanopublications as JSON, JSON-LD and TriG.
metadata:
  version: 2.0.0
---

# 微型出版物｜从论断回到原文

读取实际 `/input/case.json`、`/input/task.md` 与题目指定材料。以现场任务和 `output_contract` 为准。先在输出目录保存初步结果，再按证据核对。使用 Python 标准库，PDF 优先使用环境中已有的 `pdftotext`，也可用内置文本层读取器。

```bash
python3 /skills/weekly-skill/scripts/run_case.py --input /input --out /app/output --work /app/work
```

有多份材料时，把题目指定的相对文件路径传给 `--material`。分别处理不同论文时使用独立工作和结果子目录，最后按题面在主结果中索引各来源。每个文件独立核对证据与来源身份。调用参数与可运行示例见 [使用与复核](references/output-contract.md)。

## 核对每一条

1. **拆分。** 每条只保留一个可独立判断的主张。拆开两个各自完整的谓语，保留各自的主体、条件、比较基准、单位、否定和模态。对分不清哪条数值属于哪一分句、主体靠指代、被动句只给出变化幅度的情况，先回原文定位，无法确认时写进不确定项。只用 [受控词表](resources/predicate_vocab.json) 的关系，无法映射的句子保留为候选。
2. **证据。** 打开 `assertion-source-table.md` 和 `evidence_ledger.json`，在标明的页、块和句回查。选择能同时支撑主客体、关系和限定的最小连续证据。只在能独立支撑时缩短，否则保留完整句。页内字符偏移指向规范化文本，物理 PDF 页序与印刷页码分别记录。扫描、图表和跨句结论按实际可获得材料判断。
3. **来源。** 核对原始文件 SHA-256、标题、作者、年份、DOI 或版本。缺失字段留作待确认。相同来源与限定下的相反主张列为待复核冲突，保留两条证据。不同实验条件、版本或比较基准各自保留。
4. **导出。** `result.json` 是主输出，含状态、来源、证据、契约覆盖和不确定项。 `nanopubs.json` 保存候选与逐条核验结论。RDF 与 JSON-LD 只导出通过结构及证据检查的条目。 `nanopubs.trig` 使用 head、assertion、provenance、publicationInfo 四个图。机器检查只覆盖可计算约束，仍需按题面判断语义是否受证据支持。
5. **异常。** 无文本或无法读取时交代原因并保存失败状态。可读但没有合格断言、缺少关键来源信息、出现待复核冲突或要求的字段无法提供时，交付部分结果。保持原始材料不动，说明哪项需要补证。

```bash
python3 /skills/weekly-skill/scripts/selfcheck.py --result /app/output/result.json --text /app/output/paper.txt
```
