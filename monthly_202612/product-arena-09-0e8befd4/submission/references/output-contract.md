# 使用与复核

## 本地示例

把 `examples/synthetic-paper.txt` 复制到一个独立输入目录，另建工作和输出目录。该文本是自编的合成材料。脚本允许传入相对或绝对的输入、工作和输出目录路径。

```bash
python3 scripts/run_case.py --input examples --material synthetic-paper.txt --work work-demo --out output-demo --demo
python3 scripts/selfcheck.py --result output-demo/result.json --text output-demo/paper.txt
```

示意输出含 4 条断言。其中涂层「可能降低」的模态、12% 和稳态条件都保留在断言中。用 `paper.txt` 核对引用，字符区间为规范化页文本的零基半开区间。区间未知时使用块与句定位。 `source_sha256` 指原始文件，页哈希指规范化页。缺页码的纯文本使用文档内第 1 页，并以块和句复定位。

## 文件及限制

| 文件 | 用途 |
| --- | --- |
| result.json | 主结果、状态理由、证据、来源、未报告项、契约覆盖 |
| evidence_ledger.json | 每条断言、引文、定位、源文件指纹、机器核验状态 |
| assertion-source-table.md | 供人逐条查看的证据对照 |
| validation.json | 逐条错误、警告、ID 与来源检查 |
| nanopubs.json | 完整断言记录，包括未通过的条目 |
| nanopubs.trig / nanopubs.jsonld | 通过机器校验的 RDF 四图与 JSON-LD 投影 |

规则抽取以英文科学表述和显式谓词为主。机器验证覆盖原文可定位性、字段、标识和结构。涉及间接推理、跨图表证据以及否定范围时由运行该 Skill 的 Agent 回查。遇到扫描或列顺序不清的材料，先报告可读范围。处理重复下载或不同论文版本时，各用实际来源和证据，保持 DOI／版本对应。

## 复核要点

逐条比对断言、模态与原文定位。用原始文件指纹核对来源，复核同限定下的相反主张，并检查 TriG 四图之间的引用关系。
