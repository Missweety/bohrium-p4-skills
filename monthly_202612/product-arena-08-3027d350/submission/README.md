# README

`challenge-product-arena-08-3027d350`（文献文档解析与结构化提纲）的 Skill 包。
只交方法、脚本与合成夹具；章节树、定位表与 `result.json` 必须由运行时对真实文档执行生成。

入口链：`kernel.py init` → `kernel.py index` → `doc_structure.py` → `kernel.py emit/check`；
一条命令见 `SKILL.md`。

## 复用

本轮沿用包内既有脚本，不改写判定逻辑：

- `scripts/kernel.py`：契约（init）、材料索引（index）、数值守恒（verify）、草稿落盘（emit）、自检（check）。
- `scripts/doc_structure.py`：页/块切分、标题/题注/公式/脚注/参考文献分类、页眉页脚剔除、
  多栏信号与阅读顺序风险、章节树、`locator_table.csv`、`structure.md`。
- `scripts/quote_check.py`：引文逐字核验（本包未在 selftest 中驱动）。
- `references/output-contract.md`、`references/pdf-structure-map.md`、`references/example.md`：契约与结构约定。

## 新写

- `examples/fixture/`：**合成**单页 markdown 论文（含 3 级标题、图注、表注、表格与参考文献）。
- `examples/selftest.py`：真实串起 init/index/doc_structure/emit/check，1 正例 + 2 负例，
  共 26 项断言；正例额外核对"章节标题与原文行号对得上"。
- `eval/rubric.json` + `eval/metrics.py`：15 项独立复算（块计数、行号边界、层级不跳跃、
  定位表覆盖、绝对路径检查）。
- `references/blocked-reasons.md`：退出码/状态 → 拒绝码映射。
- `scripts/pack.py`、`templates/checklist.json`：打包核对与 14 项自检。

## 未验证

1. **PDF 路径未覆盖**：夹具是 markdown 文本；`pdftotext`/`pypdf` 两条分支均未在本轮运行。
2. **扫描件与乱码降级未覆盖**：`unreadable_pages`、`garbled`、OCR 替代路径只有代码，没有真实样本。
3. **表格结构化（第 5 步）未在 selftest 覆盖**：`tables/table_<n>.csv` 未产出。
4. **`quote_check.py` 未纳入 selftest**：引文核验只在文档里描述。
5. **`result.json` 字段未与官方对齐**：`structured` 结构为本包自定义。
6. **未在平台 3 个固定案例上运行**：只跑合成夹具。
7. **多栏/跨页阅读顺序**：只有启发式信号，没有双栏 PDF 真值可比对。
