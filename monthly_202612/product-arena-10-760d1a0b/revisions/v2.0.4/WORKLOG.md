# WORKLOG（product-arena-10-760d1a0b 文献知识图谱）

## 本轮目标

按统一规范把已有 Skill 包补齐到可交付状态：补 README / WORKLOG / 拒绝码 / eval / selftest / pack / 清单，
把 SKILL.md 升到 2.0.0 并补失败态与自检；入口与建图逻辑不动，只在缺口处补文件。

## 做了什么

| 动作 | 文件 | 说明 |
| --- | --- | --- |
| 盘点 | `scripts/*.py`（4 个） | 入口 `run_case.py`，默认 `/input`、`/app/output`、`/app/work`，仅标准库 |
| 实测行为 | 两篇合成短文 / 空目录 / 单篇材料 | 记录 `success`（11 节点 8 边 4 查询）、`blocked`、`partial` 三条路径的实际措辞 |
| 新增 | `references/blocked-reasons.md` | 8 类失败态：`no_readable_paragraph`、`single_source_only`、`queries_insufficient`、`integrity_issues`、`alias_not_merged`、`case_json_unparsable`、`evidence_not_verbatim`、`runner_exception` |
| 改写 | `references/output-contract.md` | 改成「产物 \| 是否必需 \| 字段 \| 生成条件」四列表 + 末尾「以下字段未经官方样例确认」 |
| 新增 | `eval/rubric.json`、`eval/metrics.py` | 12 条可机检项；度排序、跨文献同名标签、CSV 行数都从产物重算，不 import 入口 |
| 新增 | `examples/selftest.py` | 合成两篇材料；正例断言契约/节点/边/查询/别名/完整性/导出，负例 2 个断言被拒；33 项断言 |
| 新增 | `scripts/pack.py`、`templates/checklist.json`、`README.md`、`WORKLOG.md`、`GITHUB_URL.txt` | 打包核对、14 项自检清单、三分 README |
| 修改 | `SKILL.md` | 补 `version: 2.0.0`；补「失败态」判定表与「自检」段（selftest + metrics） |

## 为什么这样改

- **先跑再写**：拒绝码来自实际输出，例如空目录 `answer` 为「未读取到任何论文段落」、
  `limits` 为「输入未提供可读的段落（corpus-manifest/material/primary/secondary 均无可用段落数组）」；
  单篇时 `limits` 为「仅解析到 1 篇材料」。断言直接锚这些措辞。
- **不用"答案证明答案"**：`metrics.py` 不复用 `graph_build.py` 的查询结果，而是从 `graph.edges`
  重新计度、从节点 `normalized` 重新求跨篇同名集合，再与 `queries` 的记录对照；
  CSV 行数与 `knowledge_graph.json` 也各自核对，避免一处错、处处对。
- **失败态用 status 而非退出码**：入口对已处理路径一律退出 0，拒绝判定落在
  `status=blocked/partial/failed` 与 `limits`，`blocked-reasons.md` 写清了这个约定。

## 本轮实际跑过的命令

```bash
python3 -m py_compile scripts/*.py eval/metrics.py examples/selftest.py
python3 examples/selftest.py       # 33 项断言，0 项失败
python3 eval/metrics.py --out examples/_out/positive --case <合成输入>   # 12/12 通过
python3 scripts/pack.py
```
