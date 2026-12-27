# README

题目：检索筛选、证据矩阵、可行性与创新性评估（`challenge-041f89c5`）。
包内不含预制结论：`screening`、`evidence_matrix`、`feasibility`、`novelty`、`result.json`
都在运行时对真实材料生成。

## 怎么跑

```bash
python3 scripts/run_case.py --case <case.json> --materials <材料目录> --work <work> --out <out>

python3 examples/selftest.py   # 1 正例 + 2 负例
python3 eval/metrics.py        # 独立复算
python3 scripts/pack.py        # zip + sha256 + 上限核对
```

退出码恒为 0；状态看 stdout 的 `PASS` / `BLOCKED` / `CHECK_FAIL` 与 `result.json.status`。
依赖：Python 3 标准库；不联网。

## 复用

沿用本包既有实现，逻辑未改写：

| 脚本 | 作用 |
|---|---|
| `scripts/core.py` | 问题要素抽取（缺失置 `undefined/needs_input`）、概念词与筛选（9 个理由码）、证据矩阵（`not_reported` 标记、`comparability`）、冲突登记、创新判定（带 `scope`）、可行性（前提驱动）、九项机检 |
| `scripts/run_case.py` | 一条命令出件：`result.json` + `report.md` + `evidence_matrix.csv` / `novelty.csv` / `conflicts.csv` / `feasibility.csv` / `run_manifest.json`；无来源时写 `blocked` 且不给结论 |

## 新写

本轮只补验证层：

- `examples/selftest.py`：合成三篇材料（2 篇命中概念 → `IN_TOPIC_MATCH`，1 篇缺年份且仅 1 个概念词
  → `REV_WEAK_TOPIC_MATCH`），真实跑 `run_case.py`；正例 17 项断言 + 2 负例各 3 项；
  正例目录另写 `run.log` / `journal.jsonl` / `result_snapshot.sha`。
- `eval/metrics.py`：20 项独立复算（理由码字典、`not_reported` 标记、创新 `scope`、csv↔json 行数）。
- `eval/rubric.json`、`references/blocked-reasons.md`、`templates/checklist.json`、
  `scripts/pack.py`、`README.md`、`WORKLOG.md`。

## 未验证

1. **真实 `case.json` 与 `output_contract` 未见过**：字段名按别名容错，官方契约未知。
2. **`run_case.py` 退出码恒为 0**：拒绝只能靠 `status=blocked` 判定，平台是否接受这种约定未知。
3. **只在 2–3 篇文本材料上跑过**：PDF/DOCX、参考文献表（BIB/RIS）与大体量语料未验证。
4. **概念词抽取是词面匹配**：中文问题与英文材料混用时会退化为 `REV_NO_TOPIC_MATCH`（实测过），
   这正是设计上的保守行为，但概念覆盖质量未在真实问题上评估。
5. **年份抽取实测不稳定**：`Year: 2010` 在合成材料里未解析出年份（落 `REV_YEAR_MISSING`），
   真实题录格式下的抽取率未测。
6. **创新判定 `novelty` 在无创新陈述时为空**：正例即空（`limits` 声明未编造），
   有创新陈述时的判定质量未验证。
7. **可行性结论在正例为 `unknown`**（案例未给前提）：`supported/conditional` 分支未跑过。
8. **冲突登记 `conflicts` 在正例为空**：两篇材料结论方向一致，未构造真实冲突对。

## 本轮可复核迭代（2.0.2）

否定短语中的 improve/effective 被重复计为正向线索，两个否定结论可能被伪报为冲突。

已新增 1 个确定性探针，并保留原始回归。测试均为本地合成输入对照，不是官方评分或名次预测。

复现命令：

```bash
SKILL_ROOT=../../baselines/challenge-041f89c5 python3 examples/negative_polarity_test.py
python3 examples/negative_polarity_test.py
python3 examples/selftest.py
```



## v2.0.3 证据复核

核查前提时，先查筛选结论，再读单条原句。待定或排除文献不能单独证明资源可用。逐项比对数量与所列单位，若同一前提出现否定或待批记录，暂列 unknown。不同单位换算、资金是否实际到账及访问授权仍须人工确认。


## v2.0.5 复核说明

可行性判断区分计划与现状。拟采集的样本不作为已具备资源，训练、测试、验证及合成数据分别核查。数字相同但样本、医院等计数对象不匹配时保留待核实。跨句省略、同义术语及语境仍需人工确认。


资源核验时，若原句仅给出上限、下限或估计值，不能由此确认精确数量。带限定词的前提应保留原句，改写需要人工核实。
