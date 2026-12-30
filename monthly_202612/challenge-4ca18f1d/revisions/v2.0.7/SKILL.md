---
name: qcnn-bilingual-term-library
description: 从离线文献证据建立或维护量子卷积分类和经典数据编码的中英术语库。核查引文、实验语境、术语边界和变更来源，输出收录表、待补证表、证据和版本记录。
metadata:
  version: "2.0.7"
---

# 量子卷积分类中英术语库

1. 读取本次输入的概念范围、模式、来源卡和旧表。案例路径以本次 input.json 所在目录为基准。题目材料无明确来源时，记录缺失状态。
2. 在来源卡中同时找到中英文用法，回看语境并说明两者如何指向同一概念。记录简要定义、边界和能回查的证据编号。命中词形只用于定位，术语对应仍需解释。对范围外、证据不足和无法唯一确认的术语，保留待补证。
3. 把核对完的提议写成 JSON 数组。字段为 topic、term_zh、term_en、definition、usage_boundary、concept_review、aliases、evidence_ids。逐张检查 evidence_ids：每张卡必须包含该卡语言对应的规范术语原词。仅出现别名的卡放入可选对象 alias_evidence_ids，格式为 `{"别名":"证据卡ID"}`，每个值是单个字符串。对应别名也写入 aliases。
4. 调用 `python3 scripts/run_cases.py --input <input.json> --proposals <proposals.json> --out <输出目录>`。有平台输出目录时使用平台指定目录。在维护模式保留原始 ID 和变更前后值。
5. 查看 terms.json、pending.json、sources.json、evidence.json、changes.json、run-log.json、summary.md 和机器可读 result.json。随包三案另用 `eval/verify.py` 核对冻结材料和产物关联。

本项目处理 QCNN、参数化线路、数据编码和池化语境。旧表的录入与模型分类性能属于不同环节。首次运行时，先从本次来源卡形成提议，`records/` 留存的是开发过程中已真实运行的结果。

## 复核说明

中英文术语均须非空。重复证据编号和只命中长词一部分的英文缩写转入待补证，缺失来源标识不再中断整批处理。


## 补充核验

仅有别名证据卡且通过核对的名称写入 aliases。未绑定的缩写保存在 unverified_aliases，不能用于自动归并。独立验证仍需人工判断概念是否相同。运行 python3 scripts/alias_test.py 检查。


## v2.0.4 复核说明

术语摘要附原文、出处和维护请求状态。来源合并需要两个以上不同且已读的入口，作品编号必须一致且非空。跨主题同名项保留待查。收录达到目标仍可能有未完成的维护请求，见 pending_requests。

## v2.0.7 使用与复核

打开 glossary.csv 可逐行对照中英文规范名、定义、使用边界、对应依据、原文位置和待核简称。lookup.json 支持中英文反查，键按 NFKC、大小写折叠和空白归一化处理。多个概念同名时保留全部结果，requires_review 为 true 时须结合领域选择。未经举证的简称不进入索引。别名可由另一篇文献举证，应结合对应依据与原文位置复核概念关系。

别名按检索键校验。大小写、全半角、重复空格等归一后与主词或其他别名重合时先复核，避免重复收录。保留原始词形供核对。别名证据须具有可识别的来源语言和作品标识。

维护请求须明确对应唯一概念。遇到重名主题、编号指向另一概念、无效来源列表时保留待复核，不自动合并或覆盖。
