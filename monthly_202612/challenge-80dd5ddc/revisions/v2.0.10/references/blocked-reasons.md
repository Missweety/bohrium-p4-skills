# 拒绝码与措辞（cited-kb-qa）

`status=blocked` / `refused` 时必须写 `limits` 与 `uncertainty`。本包有两类码：

- **脚本自带**（可直接从产物读）：`kernel.py init` 的 `contract.json.status=blocked`；
  `quote_check.py` 的 `results[].status`；`kernel.py verify` 的 `unsupported_numbers`。
- **依证据归类**：由 `examples/selftest.py` 按「退出码 + 产物字段」判定，`eval/metrics.py` 用同一口径复核。

| code | 触发条件 | detail 必须包含什么 | 出处 |
|-|-|-|-|
| `case_missing` | 工作目录与 `--case` 都找不到 `case.json` | 尝试过的路径；写出 `blocked` 的 `contract.json` | `kernel.py init` 退出 1，`contract.json:{status,missing}` |
| `materials_missing` | `--materials` 路径不存在或目录为空 | 实际路径与文件数 0 | `kernel.py index` 输出与 `evidence.json.files=[]` |
| `unreadable_all` | 所有材料都不可读（扫描件无文字层/加密/二进制） | 每个文件的原因 | `evidence.json.unreadable[]`，应 `status=blocked` |
| `not_verbatim` | 引文在声明的源文件里找不到逐字片段 | 主张 id、声明源、声明行号、实际命中的文件 | `quote_check.json:results[].status` |
| `wrong_source` | 引文存在但不在声明的源文件里 | 声明源 + 实际命中源 | 同上 |
| `source_not_in_corpus` | 声明的源文件不在语料里 | 声明路径与语料文件列表 | 同上 |
| `locator_mismatch` | 声明的行号区间与实际命中行不符 | 声明 locator 与实际 `line` | `quote_check.json:results[].locator_ok=false` |
| `unsupported_number` | 答案里出现材料中没有的数字 | 该数字与它出现的句子 | `claims.json:unsupported_numbers[]` |
| `citations_not_in_sources` | 答案里的引用标记不在语料中 | 引用标记原文 | `claims.json:citations_not_in_sources[]` |
| `not_covered` | 某 facet 的全部检索式零命中 | 检索式、覆盖文件数、缺哪一部分、需要什么材料 | `search_log.json:empty=true`、`result.json:not_covered` |
| `output_not_writable` | `--out` 无法创建 | 路径与 OS 错误 | 进程非 0 退出、无 `result.json` |

## 措辞要求

- 引用原文，不概括成"资料里没有"；`not covered` 必须附检索式与覆盖文件数。
- 明确区分三件事：**文档未提及** / **库内无此文件** / **文件不可读**。
- `blocked` 时写出"未生成 answer.md"，不要让读者以为有答案。
- 不得把 `partial` 写成 `ok`；不得把 `my_inference` 写成文档原话。

## 退出码

| 入口 | 退出码 | 含义 |
|-|-|-|
| `kernel.py init` | 0 / 1 | 读到契约 / 找不到 `case.json`（写 `blocked` 骨架） |
| `kernel.py index` | 0 | 写出 `evidence.json` + `corpus.txt`（不可读文件单独登记） |
| `kernel.py verify` | 0 | 输出 `claims.json`；`verdict=review` 时仍需人工处理，不是通过 |
| `kernel.py emit` | 0 | 写出 `result.json`（缺契约字段时 `missing_contract_fields` 非空） |
| `kernel.py check` | 0 / 1 | PASS / 有 `problems[]` |
| `quote_check.py` | 0 / 1 | `verdict=pass` / 有 `not_verbatim` 等失败项 |
| `kb_search.py` | 0 | 零命中也写出 `hits=0` 的结果文件 |
