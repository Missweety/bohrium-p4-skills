# 拒绝码与措辞（文献文档解析与结构化提纲）

`scripts/doc_structure.py` 与 `scripts/kernel.py` 用退出码 + 产物表达结论：
`0=完成`、`2=完成但有结构风险`、`1=输入不可用`。下表把信号映射成稳定拒绝码，
`examples/selftest.py` 按表核对。

| code | 触发条件 | detail 必须包含什么 |
|-|-|-|
| `corpus_missing` | `--input` 指向的 corpus.txt 不存在 | `corpus not found: <路径>` |
| `corpus_empty` | corpus 存在但没有任何非空行 | 明确写"0 块 / 0 页"，不得输出空提纲冒充成功 |
| `case_invalid` | `case.json` 不是合法 JSON 或顶层不是对象 | `contract.json.status=blocked`，并写解析错误 |
| `materials_missing` | `case.json.materials` 指向的文件不存在 | 缺失材料路径；不生成 corpus |
| `unreadable_page` | 页面无可读文本层（扫描件/加密） | 页码与文件；标 `unreadable_pages`，不猜内容 |
| `garbled_text` | 文本层乱码比例过高 | 页号与比例；标 `garbled=true`，不硬切章节 |
| `reading_order_risk` | 检测到多栏或阅读顺序可疑 | `reading_order_risk=medium/high`，提示人工核对顺序 |
| `no_heading_found` | 全文没有任何标题候选 | 写"未识别到章节"，不把正文首行当标题 |

## 措辞要求

- 引用 exit code 与 stderr/stdout 原文，不概括成"解析失败"。
- 明确写出未生成哪些产物（`sections.json`、`locator_table.csv`、`structure.md`、`result.json`）。
- 区分"解析完成但结构可疑"（退出码 2）与"输入不可用"（退出码 1）。
- 不得把扫描件当空文档，也不得用猜测补出章节层级。
