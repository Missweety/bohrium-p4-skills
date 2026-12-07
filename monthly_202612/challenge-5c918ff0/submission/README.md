# README

`challenge-5c918ff0`（多数据库联合检索）的 Skill 包。只交方法、脚本与合成夹具；
`merged.json` / `provenance.csv` / `result.json` 必须由运行时对实际多库导出执行生成。

入口：`scripts/merge_records.py`；一条命令见 `SKILL.md`。

## 复用

本轮沿用包内既有脚本，不改写合并逻辑：

- `scripts/merge_records.py`：多形态输入发现、字段别名映射、DOI/PMID 精确聚类、
  标题 Jaccard + 年份容差模糊候选、按 priority 合并字段、逐字段来源保留、缺口登记。
- `scripts/source_index.py`：输入文件索引与引文校验（extract / verify 两个子命令）。
- `references/method.md`、`references/checklist.md`：判定阈值与逐项自检。
- `references/output-contract.md`：字段映射与禁止项。

## 新写

- `examples/fixture/`：**合成**双库导出（crossref.csv + europepmc.json + case.json），
  含同 DOI 跨库重复与作者字段冲突。
- `examples/selftest.py`：真实调用 `merge_records.py`，1 正例 + 2 负例，20 项断言；
  正例里"执行者装配 result.json"这一步也由脚本完成（数据全部取自入口产物）。
- `eval/rubric.json` + `eval/metrics.py`：11 项独立复算（计数闭合、来源可回溯、
  冲突真实存在、缺口覆盖全部来源）。
- `references/blocked-reasons.md`：退出码/stderr → 拒绝码映射。
- `scripts/pack.py`、`templates/checklist.json`：打包核对与 14 项自检。

## 未验证

1. **真实多库导出的字段形态未覆盖**：夹具只用了扁平 CSV 与一条 `records[]` JSON；
   Crossref 原始 `message.items`、EuropePMC `resultList.result` 的嵌套未端到端验证。
2. **`result.json` 字段未与官方对齐**：按 `output_contract` 原样回填，官方样例缺失。
3. **未在平台 3 个固定案例上运行**：本包只跑合成夹具。
4. **作者/期刊归一化是启发式的**：缩写、复姓、机构作者、期刊改名未验证。
5. **模糊去重阈值未校准**：0.9 Jaccard + 年份 ±1 是经验值，没有标注集可评估准确率。
6. **分页/限流/超时未实现**：不联网，失败降级只覆盖"输入文件层面"的缺口。
7. **撤销/勘误关系只按字段透传**：未做版本链推导。
