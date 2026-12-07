# README

题目：阅读批注与知识沉淀（`challenge-c050aaed`）。
包内不含预制结果：`annotations.csv`、`notes.csv`、`search_index.json`、`result.json` 都在运行时生成。

## 怎么跑

```bash
python3 scripts/run_case.py --case <case.json> --materials <材料目录> --work <work> --out <out>
python3 scripts/search.py   --index <out>/search_index.json --query "<关键词>"

python3 examples/selftest.py   # 1 正例 + 2 负例
python3 eval/metrics.py        # 独立复算
python3 scripts/pack.py        # zip + sha256 + 上限核对
```

依赖：Python 3 标准库；不做 OCR，不联网。

## 复用

沿用本包既有实现，逻辑未改写：

| 脚本 | 作用 |
|---|---|
| `scripts/core.py` | 载具解析（PDF 批注对象 / 导出 JSON-CSV-XFDF / DOCX 批注与高亮 / HTML mark / MD `==高亮==`）、类型归一、锚点校验（exact / normalized / ambiguous / low_fidelity / quote_not_found）、sha256 去重与版本族、笔记结构化、四类依据的关联与拒绝记录、CJK 二元组倒排索引 |
| `scripts/run_case.py` | 一条命令串起：契约 → 清单 → 解析 → 批注合并 → 锚点 → 版本 → 笔记 → 关联 → 检索 → 契约回填 → 八项自检 |
| `scripts/search.py` | 倒排索引检索，零命中给放宽建议，索引不可读时 `status=blocked` |

## 新写

本轮只补验证层：

- `examples/selftest.py`：用包内自带的合成材料（`paper.md` + `paper_export.json` + `case.json`）
  真实跑 `run_case.py`；正例 20 项断言 + 2 负例各 2–3 项；正例目录另写
  `run.log` / `journal.jsonl` / `result_snapshot.sha`。
- `eval/metrics.py`：15 项独立复算（锚点区间、笔记支撑、csv↔json 行数、status 与 needs_review 一致性）。
- `eval/rubric.json`、`references/blocked-reasons.md`、`templates/checklist.json`、
  `scripts/pack.py`、`README.md`、`WORKLOG.md`。

## 未验证

1. **真实案例的 `case.json` 与 `output_contract` 未见过**：只兼容 `{required:[...]}` 与字段映射两种形态。
2. **只在 Markdown 高亮 + 导出 JSON 上跑通**：真实 PDF 原生批注对象（`/Annots`、QuadPoints）、DOCX 批注、
   HTML 剪藏、XFDF 均未在真实文件上验证。
3. **PDF 文本层解压与 CID 字体**：无文本层与乱码分支只有代码路径，未用真实 PDF 复核。
4. **坐标合并（IoU≥0.3）未用真实坐标验证**：合成夹具里是同文档 + 归一化引文合并。
5. **手写/墨迹批注**只有坐标没有文字，`coordinate_only` 分支未验证。
6. **关联上限（每条笔记最多 3 条）与拒绝记录**在正例里没有实际触发（`links=[]`）。
7. **`search_index.json` 仅二进制组倒排**：召回与同义词覆盖未测；零命中提示未在真实问题上校准。
8. **status 语义**：`needs_review>0` 即判 `partial` 是本包规则，平台是否同样要求未知。
