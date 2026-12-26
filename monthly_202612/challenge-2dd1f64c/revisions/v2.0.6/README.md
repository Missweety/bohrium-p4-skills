# README

`challenge-2dd1f64c`（文献筛选与智能排序）的 Skill 包。只交方法、脚本与合成夹具；
`ranked_candidates.csv` / `screening_report.md` / `result.json` 必须由运行时对实际候选集执行生成。

入口：`scripts/run_case.py`；一条命令见 `SKILL.md`。

## 复用

本轮沿用包内既有脚本，不改写判定逻辑：

- `scripts/kernel.py`：契约（init）、材料索引（index）、草稿落盘与字段映射（emit）、产物自检（check）。
- `scripts/rank.py`：概念块打分、DOI/arXiv/标题三级去重、三层标签、分层编号、已知集召回、权重扰动稳定性。
- `scripts/records_io.py`：Crossref/EuropePMC/CSV/JSONL 的字段别名映射。
- `scripts/run_case.py`：把上述四步串成一条命令。
- `references/screening-rules.md`：打分公式与阈值说明（与脚本一致）。

## 新写

- `examples/selftest.py`：真实调用 `scripts/run_case.py`，1 正例 + 2 负例，21 项断言并计数；
  正例输出目录由 selftest 写 `run.log`、`journal.jsonl`、`result_snapshot.sha` 三件套。
- `examples/fixture/`：5 条**合成**记录的夹具（含同 DOI 预印本+正式版、越界年份、排除词、editorial 类型），
  标注为合成，不是平台案例。
- `eval/rubric.json` + `eval/metrics.py`：11 项可机检复算，独立读取输出文件，不 import 被测脚本。
- `references/blocked-reasons.md`：`summary` 原文 → 拒绝码映射表。
- `scripts/pack.py`：zip + sha256 + 文件数/单文件/总量核对。
- `templates/checklist.json`：14 项交付前自检。

## 未验证

1. **`case.json` 真实字段名未知**：只按 `concepts` / `screening_criteria` / `known_relevant` 等别名实现；
   官方案例若用别的键名，会退化为"无概念块 → partial"或"无已知集 → recall=null"。
2. **`result.json` 字段未与官方对齐**：题面只写"结构化结果"，本包字段为本包自定义最小集。
3. **未在平台 3 个固定案例上运行**：夹具是合成数据，真实候选集的字段覆盖、编码、体量未验证。
4. **标注意见冲突路径未覆盖**：`annotations` 分歧 → maybe 的分支有实现，但没有真实多标注者数据可测。
5. **大候选集性能未测**：夹具 5 条；万级记录的去重与排序耗时未验证。
6. **相关性只看标题/摘要词面**：同义改写、跨语言、语义等价未覆盖，边界项可能被低估。
7. **未接入任何数据库**：只对提供的本地候选集负责，不声称全局召回。

## 本轮可复核迭代（2.0.2）

英文概念子串误命中、缺失合格性字段处理不一致，CSV 引号与非法 top_k 缺少保护。

已新增 1 个确定性探针，并保留原始回归。测试均为本地合成输入对照，不是官方评分或名次预测。

复现命令：

```bash
SKILL_ROOT=../../baselines/challenge-2dd1f64c python3 examples/eligibility_artifact_test.py
python3 examples/eligibility_artifact_test.py
python3 examples/selftest.py
```



## v2.0.3 复核说明

已知集给出 DOI 时，以规范化 DOI 核对命中。同名异号、只有同名而缺号的记录均不计作该 DOI 的命中。每个未命中条目列出原因。权重扰动沿用原始词频和上限，按记录身份计算前 k 名重合率。


## v2.0.4 复核说明

同题名存在多个 DOI、不同年份或作者时，缺少标识符的记录单列复核。DOI 与 arXiv 映射冲突的记录也保留原始来源，不按导入顺序强行归并。复核作者别名、预印本和正式版后，再决定是否合并。

## v2.0.5 核对步骤

筛选条件可传单个字符串或数组。多个排除词请写成数组，例如 ["rat","case report"]。英文词按边界分别核对标题和摘要，rat 不会排除 rate。时间窗写四位年份，起止颠倒或年份存疑时先复核。词项命中无法识别否定语义，最终排除前仍应读上下文。

## v2.0.6 复核方法

已知文献只有题名且命中多条候选时，先补充 DOI。格式错误的 DOI 不按题名猜测。recall_at_k 保留题面分母，未确认的记录计入 missed。repeated_known_indices 按零起始下标提示重复项，distinct_resolved_total 与 distinct_resolved_hits 仅为按已提供标识去重的辅助计数，不代表独立研究数。
