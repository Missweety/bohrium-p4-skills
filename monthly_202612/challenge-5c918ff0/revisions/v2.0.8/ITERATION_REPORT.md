# 迭代复核报告：challenge-5c918ff0

- 原版本：`2.0.3`；候选版本：`2.0.4`。
- 缺陷：输入只认已扁平化的 records 字段；Crossref/OpenAlex/Europe PMC/Semantic Scholar 原生响应（title 列表、author 字典、issued.date-parts、authorships 等）无法映射，记录会被漏读或丢失。
- 范围：仅修改隔离候选副本；未修改历史 ZIP。
- 证据性质：本地合成对照与原始回归，不是官方成绩。

## 修改

- 新增 `scripts/source_adapters.py`（四库容器/单条 JSON 与 JSONL 适配）。
- `scripts/merge_records.py` JSON/JSONL 读取接入适配器；保留 raw_file/raw_locator/source_db。
- 新增 `examples/source_adapters_test.py`：18 项本地检查。

## 新增探针

- `examples/source_adapters_test.py`：candidate 18/18；baseline（2.0.3）无适配器，原生响应无法产生记录。

## 原始回归

- `python3 examples/selftest.py`：20 项断言 0 失败。
- `python3 examples/identifier_conflict_test.py`：8/8。

## 公开方法参考

- xxk-phy/bohr-federated-search：多库响应适配、来源矩阵与字段矩阵思路。
- henrypoter/bohrium-skills（5c918ff0-multi-database-search，MIT）：对照参考。

## 残余边界

规则与机器检查仅覆盖已声明、已编码的约束；仅适配四个常见库形态，其它库走通用 walker；不能据此宣称正式评测成绩。
