---
name: qcnn-bilingual-term-library
description: 从离线文献证据建立或维护量子卷积分类和经典数据编码的中英术语库。核查引文、实验语境、术语边界和变更来源，输出收录表、待补证表、证据和版本记录。
metadata:
  version: "2.1.0"
---

# 量子卷积分类中英术语库

评测入口为 `python3 src/reproduce.py --input-root /app/input --out /app/output`。处理单案时传 `--input <input.json>`。入口读取公开案例的任务说明、契约和材料引用，在评测输出根按案例落盘。离线自动运行用申报领域词表定位候选，从输入摘录核对证据。只有申报范围一致且材料缺失时才使用自带冻结材料，在日志中注明。超出量子卷积领域时输出范围限制和待补证项。

1. 读取本次输入的概念范围、模式、来源卡和旧表。案例路径以本次 input.json 所在目录为基准。题目材料无明确来源时，记录缺失状态。
2. 在来源卡中同时找到中英文用法，回看语境并说明两者如何指向同一概念。记录简要定义、边界和能回查的证据编号。命中词形只用于定位，术语对应仍需解释。对范围外、证据不足和无法唯一确认的术语，保留待补证。
3. 把核对完的提议写成 JSON 数组。字段为 topic、term_zh、term_en、definition、usage_boundary、concept_review、aliases、evidence_ids。逐张检查 evidence_ids：每张卡必须包含该卡语言对应的规范术语原词。仅出现别名的卡放入可选对象 alias_evidence_ids，格式为 `{"别名":"证据卡ID"}`，每个值是单个字符串。对应别名也写入 aliases。
4. 调用 `python3 scripts/run_cases.py --input <input.json> --proposals <proposals.json> --out <输出目录>`。有平台输出目录时使用平台指定目录。在维护模式保留原始 ID 和变更前后值。
5. 查看 terms.json、pending.json、sources.json、evidence.json、changes.json、run-log.json、summary.md 和机器可读 result.json。随包三案另用 `eval/verify.py` 核对冻结材料和产物关联。

本项目处理 QCNN、参数化线路、数据编码和池化语境。旧表的录入与模型分类性能属于不同环节。首次运行时，先从本次来源卡形成提议，`records/` 留存的是开发过程中已真实运行的结果。
