# 拒绝码与措辞（检索覆盖率与遗漏分析）

`scripts/coverage_audit.py` 用退出码 + `result.json.summary` 表达结论：
`0=ok`、`2=partial`、`1=blocked`。下表把信号映射成稳定拒绝码，`examples/selftest.py` 按表核对。

| code | 触发条件 | detail 必须包含什么 |
|-|-|-|
| `input_empty` | `--input` 目录内没有 .csv/.tsv/.json/.jsonl | `blocked: <目录>: no .csv/.tsv/.json/.jsonl files found`；列出扫描路径 |
| `explicit_file_missing` | `--hits` / `--classify` / `--supplements` 指向的文件不存在 | `FileNotFoundError: <路径>`（当前由 Python 原样抛出，未包装成 blocked；这是已知粗糙处） |
| `reference_set_empty` | 参考集存在但没有任何可纳入记录 | `status=blocked`；写明 total/included/unavailable 三个计数 |
| `coverage_not_computable` | 未识别到命中记录文件 | `coverage_rate=null` 且 `computable=false`；不得用 uncertain 充数 |
| `category_unlabeled` | 遗漏项没有可回溯的归因 | `miss_category=unlabeled` 且 `category_source` 写明来源；不得凭空编类别 |
| `supplement_not_executed` | 只给了拟定检索式、未给已执行记录 | `template_only=true`，`marginal_benefit` 必须写"不得声称遗漏已下降" |

## 措辞要求

- 引用 `summary` / `limits` 原文，不概括成"输入有问题"。
- 明确区分"遗漏 0"（检索已覆盖）与"覆盖率不可计算"（缺命中文件）。
- 拒绝时不得给出覆盖率数字，也不要给 `0.0` 冒充"完全没命中"。
- 不得把 `uncertain` 记成 `hit`，也不得在模板态宣称补检提升了覆盖率。
