# Worklog

## Round 3 — 补验证层与契约入口（v2.0.0）

目标：不动 `core.py` / `run_case.py` / `search.py`，把"每条批注回得到原文、每条笔记指得到证据"变成可机检。

### 改了什么

1. `SKILL.md`：版本升到 2.0.0；补「触发场景 / 输入 / 输出 / 一条命令 / 失败态 / 能力边界 / 自检」七段。
2. 新增 `examples/selftest.py`：用包内合成材料真实跑 `run_case.py`；2 个负例
   （材料目录无可读文档、检索索引不存在）。
3. 新增 `eval/metrics.py` + `eval/rubric.json`：15 项独立复算。
4. 新增 `references/blocked-reasons.md`：13 个码，全部对应脚本真实输出的字段或 `limits` 原文。
5. 新增 `templates/checklist.json`、`scripts/pack.py`、`README.md`、`WORKLOG.md`；
   `GITHUB_URL.txt` 按规范只留仓库地址。
6. `references/output-contract.md`：补「产物清单」与「以下字段未经官方样例确认」两节。

### 为什么

- 本包的关键不只是"抽到批注"，而是"脏锚点不能悄悄变成好锚点"：正例里特意保留 1 条
  `quote_not_found`，并断言 `status=partial`、`needs_review=1`，防止把待复核项算成完成。
- 两个负例对应两类真实故障：材料走空（`materials_empty`）与索引丢失（`index_unreadable`），
  后者是 `search.py` 唯一会返回 `blocked` 的路径。

### 实测结果

- `python3 examples/selftest.py` → 23 项断言，0 失败（4 条批注、4 条笔记、锚点 exact 3 / quote_not_found 1）。
- `python3 eval/metrics.py` → 16/16 通过。
- 负例 N1：空材料目录 → `status=blocked`，`limits` 含"没有可读文档"，`annotations=[]`。
- 负例 N2：索引路径不存在 → `search.py` 返回 `status=blocked, reason=index_unreadable: ...`。

### 未解决

见 README「未验证」八条；核心是缺真实 PDF/DOCX 批注材料。

## Round 2 — v1.1.0（既有）

命令统一 `python3` 与绝对前缀；新增可运行 `examples/`；`output_contract` 支持 `{required:[...]}`；
编码回退 UTF-8→GB18030→UTF-16；符号链接不跟随；损坏 PDF 判 `pdf_invalid_header` 且 `partial`；
原生批注与导出按"同文档 + 归一化引文"合并；笔记按空行分段分组。

## Round 1 — v1.0.0（既有）

四类载具批注抽取、类型与颜色保留、锚点校验、版本族与重复、结构化笔记、可解释关联、倒排索引。
