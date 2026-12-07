# 失败态与拒绝原因

本包有两层拒绝：`scripts/run_case.py` 的 `status`（`ok`/`partial`/`blocked`/`refused`）
与 `scripts/formula_check.py` 的 `verdict`（`pass`/`review`，退出码 1）。
下表每个码都对应脚本里真实存在的判定，`detail` 一列写的是"汇报时必须说明什么"。

## 1 运行态拒绝（result.json）

| code | 触发条件 | status | 必须写明 |
|-|-|-|-|
| `input_dir_missing` | `--input-dir` 不存在或为空 | `blocked` | 实际路径与 `index` 列出的 0 个文件 |
| `case_json_missing` | 输入目录与 `--case` 都没有 `case.json` | `blocked` | 找过的路径；不猜任务 |
| `case_json_unparsable` | `case.json` 截断/非合法 JSON/顶层非对象 | `partial` | 解析错误原文；`case_id` 退回目录名；`limits` 写明 |
| `materials_unreadable` | 所有材料都抽不出文字（扫描件无文本层） | `blocked` | 每个文件的 `reason`（如 `no_text_layer(pdf)`） |
| `no_formula_representation` | 材料里没有任何 MathML/LaTeX 公式节点 | `blocked` | `structured.formulas[].status=insufficient_evidence`、`latex` 为空、`reason` 原文 |
| `formula_xml_unparsable` | `source-formulas.xml` 不是合法 XML | `partial` | 回退文本层的事实与未使用 XML 的说明；不伪造 `xml_id` |
| `symbols_incomplete` | 有符号缺定义/单位（`unknown` 无 `note`、`unit` 键缺失） | `partial` | 缺哪个符号、缺 `unit` 还是 `note` |
| `numeric_not_checkable` | 代入缺输入、符号未定义、单位缺失 | `partial` | 缺哪些符号、因此没有算出什么 |
| `derivation_incomplete` | 推导只有原式重述或缺 `basis` | `partial` | 哪一式、缺第几步 |
| `limits_missing` | `status=partial` 但 `limits` 为空 | 视为不合法 | `formula_check` 会判 `review` |

## 2 机检拒绝（formula_check.json，verdict=review，退出码 1）

| code（errors 文本） | 触发条件 | 必须写明 |
|-|-|-|
| `delimiter_unbalanced` | `latex` 里 `{}`/`\left`…`\right` 不配平 | 哪一式、原文 latex 片段 |
| `insufficient_with_latex` | `status=insufficient_evidence` 却填了 `latex` | 式 id 与填进去的内容（等于编造） |
| `missing_latex` | `status=transcribed/extracted` 但 `latex` 为空 | 式 id |
| `unknown_symbol_substituted` | 数值检查里代入 `definition_status=unknown` 的符号 | 符号名与所在的 numeric check |
| `symbol_quote_not_verbatim` | 符号定义引文在 `corpus.txt` 里找不到（或短于 12 字符） | 符号名与引文原文 |
| `symbol_missing_unit` | 符号缺 `unit` 键 | 符号名（要求显式写 `null` + `note`，不是省略） |
| `numeric_missing_input` | `consistent`/`inconsistent` 缺 `inputs` 或 `sig_figs` | 哪个 numeric check、缺哪个字段 |
| `derivation_missing_basis` | 推导某一步只有 `expr` 没有 `basis` | 式 id 与步号 |

## 3 措辞要求

- 引用 `limits` / `errors` 原文，不概括成"公式有问题"。
- `blocked` 时写明"未生成 `formula_sheet.md` / `symbols.csv`"，不让读者以为有产物。
- 给出可执行下一步：补 `source-formulas.xml`、补符号定义段落、给出缺失的输入值。
- 不得用相邻公式的结构顶替，也不得为"看起来完整"而补 `latex`。

## 4 退出码

| 退出码 | 含义 |
|-|-|
| 0 | `status=ok` 且 `formula_check.verdict=pass` |
| 1 | `status=partial`，或 `formula_check.verdict=review`（产物已生成，有未达标项） |
| 2 | `status=blocked`（`result.json` 已写出，无公式结论） |
