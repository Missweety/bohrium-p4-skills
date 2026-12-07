# README（product-arena-10-760d1a0b 文献知识图谱）

版本 v2.0.0。入口 `scripts/run_case.py`。本包只交 Skill 与脚本，不含预制图谱；
`result.json`、`knowledge_graph.json`、`nodes.csv`、`edges.csv` 必须由运行时执行生成。

## 怎么跑

```bash
python3 scripts/run_case.py --input /input --output /app/output --work /app/work
python3 scripts/run_case.py --input ./case_dir --output ./out --work ./work   # 本地
python3 examples/selftest.py                                                 # 1 正例 + 2 负例
python3 eval/metrics.py --out ./out --case ./case_dir                        # 独立复算
python3 scripts/pack.py                                                      # 打包 + 上限核对
```

依赖：Python 3.9+ 标准库。退化输入也会返回 0 并写降级 `result.json`
（`blocked` 时 `graph.nodes`/`graph.edges` 为空）。

## 复用

本轮保留既有建图与审计逻辑，未重写。

| 模块 | 作用 |
| --- | --- |
| `scripts/run_case.py` | 主入口：读契约 → 解析材料 → 建图 → 执行 4 类查询 → 导出 → 独立复核 → 落盘 |
| `scripts/graph_build.py` | 段落解析、实体归一、共现建边、别名候选、四类查询、完整性检查、CSV 导出 |
| `scripts/audit_result.py` | 独立进程复核：重载语料、逐条核对节点/边/引文/查询/计数 |
| `references/graph-protocol.md` | 建图口径（节点范围、边规则、跨篇同名策略） |
| `resources/acceptance_checklist.md` | 交付前人工核对清单 |

## 新写

- `references/blocked-reasons.md`：8 类降级/拒绝原因，逐条写触发条件与 `detail` 必须包含的措辞。
- `references/output-contract.md`：改为「产物 | 是否必需 | 字段 | 生成条件」表，末尾列未确认项。
- `eval/rubric.json` + `eval/metrics.py`：12 条可机检项（契约、锚点、度排序重算、跨篇同名重算、
  别名结构、完整性一致、状态诚实、无绝对路径、审计记录、CSV 对齐）；`metrics.py` 不 import 入口。
- `examples/selftest.py`：合成两篇材料，1 正例 + 2 负例共 33 项断言；正例输出目录写
  `run.log`、`journal.jsonl`、`result_snapshot.sha`。
- `scripts/pack.py`、`templates/checklist.json`（14 项）、README、WORKLOG、`GITHUB_URL.txt`。
- `SKILL.md`：版本升到 2.0.0，补「失败态」判定表与「自检」段。

## 未验证

1. **未在平台固定案例上跑过**：本轮只用自造的合成 Markdown 短文验证，未跑真实 PDF/JATS 语料。
2. **官方契约容器未确认**：`graph` 是否要求扁平化为顶层 `nodes`/`edges`，见
   `references/output-contract.md` 末尾待确认项。
3. **`status` 枚举未与平台核对**：输出 `success`/`partial`/`blocked`/`failed`；平台若用 `ok` 需改映射。
4. **CSV 列名/列序未对齐官方模板**：当前按人读与复核设计，未拿到官方样例。
5. **四类查询的官方定义未确认**：`degree_ranking` 等 type 名是本包自定，题面若用别名词表需加映射。
6. **跨文献合并策略未验证**：本包一律 `not_merged`，若官方要求合并同一规范名，需另实现并重测。
7. **PDF 页码与段落 ID**：本包只用材料自带 `paragraph_id`，不提供 PDF 页序；扫描件无文本层时走 md/txt 兜底，未在真实扫描件上验证。
8. **领域实体识别上限**：实体来自正则与词形归一的短语抽取，未接 NER 模型；对长句、指代、缩写的召回未做量化评估。
