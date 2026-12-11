# 拒绝码与措辞（多数据库联合检索）

`scripts/merge_records.py` 用退出码 + stderr 表达拒绝；下表把两者映射成稳定拒绝码，
`examples/selftest.py` 按这张表核对。

| code | 触发条件 | detail 必须包含什么 |
|-|-|-|
| `input_missing` | `--input` 指向的路径不存在 | `error: input path not found: <路径>`；写明实际检查的路径 |
| `no_supported_input` | 目录内没有 .csv/.tsv/.json/.jsonl | `error: no CSV/TSV/JSON/JSONL input files found at <路径>`；列出已扫描目录 |
| `bad_threshold` | `--fuzzy-threshold` 不在 (0,1] 或 `--year-tolerance` < 0 | 非法值原文与允许区间 |
| `no_valid_records` | 有文件但没有任何记录带 DOI/PMID/标题（写入 merged.json 的 issues，退出码 2） | `no record with DOI, PMID or title survived validation`；附 dropped 计数 |
| `source_unavailable` | 某库状态不是 ok/success/available/complete（写入 gaps，退出码 2） | 库名、原始状态、该库缺失的字段；不得用其他库记录补造 |
| `unreadable_file` | 单个文件不可读或坏 JSON（写入 issues.csv，继续处理其他文件） | 文件名、异常类型、定位符（row:N / line:N） |
| `invalid_identifier` | DOI/PMID 无法规范化（写入 issues.csv，仍尝试用标题聚类） | 原始值与忽略原因 |

## 措辞要求

- 引用 stderr / `issues.csv` 的原文，不概括成"输入有问题"。
- 明确写出未生成哪些产物（`merged.json` 是否存在、`result.json` 是否可装配）。
- `gaps` 与"无结果"必须区分：库不可用是缺口，库返回 0 条是真实空结果。
- 不得在拒绝后手工拼一份合并表；不得把模糊候选写成已确认重复。
