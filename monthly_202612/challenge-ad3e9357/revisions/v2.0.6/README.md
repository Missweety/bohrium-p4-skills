# README

`challenge-ad3e9357`（专利与技术文献检索）的 Skill 包。只交方法、脚本与合成夹具；
号码归一、族划分、`claims.csv` 与 `result.json` 必须由运行时对真实记录与真实权利要求文本执行生成。

入口：`scripts/patent_normalize.py`；一条命令见 `SKILL.md`。

## 复用

本轮沿用包内既有脚本，不改写判定逻辑：

- `scripts/patent_normalize.py`：号码规范化（去分隔符 + kind 大写）、司法辖区与 kind 校验、
  显式族与优先权扩展族聚类、同号重复合并、状态文本分类与时效标记、来源等级与证据强度、
  问题清单与计数、`normalized.csv`/`families.json`/`issues.csv` 写盘。
- `scripts/source_index.py`：文件索引与逐字引文核验（extract / verify）。
- `references/method.md`：号码与族口径、状态分级、许可分级。
- `references/pdf-structure-map.md`（如存在）：PDF 结构定位约定。
- `references/output-contract.md`：契约映射、`run_status` 与 `legal_status` 的区分。

## 新写

- `examples/fixture/`：**合成** 4 条记录（同号重复、优先权扩展族、缺族单例、缺状态各一条）。
- `examples/selftest.py`：真实调用入口，1 正例（`status=issues`、exit=2）+ 2 负例，
  共 26 项断言；`result.json` 由脚本扮演"执行者装配"一步（数据全部来自入口产物）。
- `eval/rubric.json` + `eval/metrics.py`：17 项独立复算（记录分区、族计数、号码格式、
  问题计数、单例标记、run_status 不虚报）。
- `references/blocked-reasons.md`：退出码/问题码 → 拒绝码映射。
- `scripts/pack.py`、`templates/checklist.json`：打包核对与 14 项自检。

## 未验证

1. **`claims.csv` 未在 selftest 覆盖**：夹具没有权利要求原文，该产物由 Agent 维护，未跑。
2. **`report.md` 未纳入 selftest**：同样由 Agent 侧撰写，只有模板约定。
3. **`result.json` 字段未与官方对齐**：按 `output_contract` 原样回填，官方样例缺失。
4. **未在平台 3 个固定案例上运行**：只跑合成夹具。
5. **族聚类只用显式 family_id 与共享优先权**：DOCDB/INPADOC 完整族、PCT 进入国家阶段未验证。
6. **状态时效判定依赖 `--as-of`**：真实"当前日期"与平台时钟一致性未验证。
7. **多司法辖区代码覆盖不全**：内置表只覆盖常见局，罕见代码会标 `jurisdiction_unverified`。

## 本轮可复核迭代（2.0.2）

not expired、not pending、未公开等否定状态被归入确定法律状态。

已新增 1 个确定性探针，并保留原始回归。测试均为本地合成输入对照，不是官方评分或名次预测。

复现命令：

```bash
SKILL_ROOT=../../baselines/challenge-ad3e9357 python3 examples/status_negation_test.py
python3 examples/status_negation_test.py
python3 examples/selftest.py
```



## 2.0.3 复核说明

按完整英文词识别状态。遇到矛盾、否定或不确定描述时标为 unknown，保留原文，人工核查事件日期与登记来源。该分类只用于检索整理。


## v2.0.4 引文核验

逐字核验时保留完整词和数值。例如原文为 15.2%，仅截取 5.2% 或 15 会被标记为不匹配。遇到范围、连字符或公式时请引用完整上下文。该检查不判断语义或统计有效性。 引证专利原文时，先用原始文件重建定位文本，再与索引比对。空清单、重复来源及失效索引不能作为通过记录。

## v2.0.5 核对步骤

用 --as-of 指定核验日。仅精确到年、月的日期不视为当年或当月首日的确切事件。未来、过期或低精度记录不列为高强度证据。status_date_review 表示需补查登记记录。文件名只供初筛，需核实来源和法律状态。

## v2.0.6 复核方法

N/A、未知、空值等不作为同族依据。优先权号缺地区前缀、有效数字不足或全零时，查看 priority_unverified 并按原文件定位复核。可识别以分号、竖线和换行分开的多项编号。逗号仅在后接地区前缀与数字时视作分隔符，以免拆开带千分位的号码。该规则仅用于保守分组，不证明法律上的同族关系。
