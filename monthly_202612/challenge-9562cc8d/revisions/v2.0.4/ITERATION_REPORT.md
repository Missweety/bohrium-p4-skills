# 迭代复核报告：challenge-9562cc8d

- 原版本：`2.0.2`；候选版本：`2.0.3`。
- 缺陷：案例材料含 SQLite 数据库时无法接入（脚本只吃 CSV/TSV）；缺独立的可读性机检命令（DPI/栏宽/字号/配色）。
- 范围：仅修改隔离候选副本；未上传、未送评、未修改历史 ZIP。
- 证据性质：本地合成对照与原始回归，不是官方成绩。

## 修改

- 新增 `scripts/db_extract.py`（sqlite3 只读导出 + 血缘统计）。
- 新增 `scripts/readability_check.py`（PNG/SVG/调色板/类别机检）。
- 新增 `examples/db_readability_test.py`：17 项本地检查；SKILL.md 增加步骤 0 与可读性机检一节。

## 新增探针

- `examples/db_readability_test.py`：candidate 17/17；baseline（2.0.2）无这两个脚本。

## 原始回归

- `python3 examples/selftest.py`：35 项断言 0 失败。
- `python3 examples/numeric_test.py`：make_figure [] 通过。

## 参考来源（仅借鉴设计，代码与文字为独立实现）

- henrypoter/bohrium-skills（9562cc8d-，MIT）：sqlite extract 只读导出与 readability 检查。

## 残余边界

可读性检查基于文件字节与调色板声明，不能替代人工目视版面；不能据此宣称正式评测成绩。
