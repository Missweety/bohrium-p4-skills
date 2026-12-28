# README

`challenge-0467f5db`（检索覆盖率与遗漏分析）的 Skill 包。只交方法、脚本与合成夹具；
覆盖率、遗漏清单与补检记录必须由运行时对真实参考集与检索日志执行生成。

入口：`scripts/coverage_audit.py`；一条命令见 `SKILL.md`。

## 复用

本轮沿用包内既有脚本，不改写判定逻辑：

- `scripts/coverage_audit.py`：参考集解析、可用性剔除、DOI/标题+年份+作者三级匹配、
  命中/遗漏/不确定三分、遗漏归因（classify 输入优先）、补检账本、contract 映射、自检写盘。
- `references/method.md`：匹配规则、分母口径、禁止项（uncertain 不得计为 hit）。
- `references/checklist.md`：逐项自检与措辞要求。
- `references/output-contract.md`：字段映射与"未取证字段留空"约定。

## 新写

- `examples/fixture/`：**合成**参考集（4 条，含 1 条撤稿不可用）、命中集（2 条）、
  查询日志、遗漏归因、已执行补检记录。
- `examples/selftest.py`：真实调用入口，1 正例（覆盖率 0.6667 / status=partial / exit=2）
  + 2 负例，共 26 项断言；正例写三件套证据文件。
- `eval/rubric.json` + `eval/metrics.py`：15 项独立复算（分母重算、三分闭合、覆盖率重算、
  CSV 一致性、契约字段留空声明）。
- `references/blocked-reasons.md`：退出码/summary → 拒绝码映射。
- `scripts/pack.py`、`templates/checklist.json`：打包核对与 14 项自检。

## 未验证

1. **`answer` / `supplements` 两个契约字段始终为 null**：脚本没有证据化生成路径，
   只登记为 unresolved；官方若要求非空，本包会失分。
2. **`result.json` 字段名未与官方对齐**（如 `coverage_rate` 是否要求放在顶层）。
3. **未在平台 3 个固定案例上运行**：只跑合成夹具。
4. **匹配阈值未校准**：标题 Jaccard 0.9、作者姓氏 0.85 是经验值，无标注集评估。
5. **多源命中文件共存时的选择策略**：未给 `--hits` 时直接放弃计算（见 limits 告警），
   真实目录常有多个导出文件，操作成本未验证。
6. **补检账本依赖人工填写**：`executed` 与 `recovers_ref_ids` 由输入文件给出，不自动核验。
7. **大参考集（数千条）性能未测**：夹具只有 4 条。

## 本轮可复核迭代（2.0.4）

不同 DOI 可回退为模糊 hit，西文姓名语序不一致，显式缺文件会 traceback。

已新增 1 个确定性探针，并保留原始回归。测试均为本地合成输入对照，不是官方评分或名次预测。

复现命令：

```bash
SKILL_ROOT=../../baselines/challenge-0467f5db python3 examples/identity_integrity_test.py
python3 examples/identity_integrity_test.py
python3 examples/selftest.py
```


## 本轮可复核迭代（2.0.5）

对照公开同类仓库（xxk-phy/bohr-covaudit）补漏检归因与补检停止条件：

- 由 `queries` 日志确定性完成六级漏检归因（time_window / source_not_indexed / identifier_anomaly /
  query_term_gap / field_scope / residual），并带 `attribution_evidence`；显式类别优先，无查询保持 unlabeled。
- 补检输出 `marginal_gain` 与 `stop_signal`（<0.1 或回收 0 → stop）。
- 新增 `examples/miss_attribution_test.py`（13 项本地检查，非官方评分）。

```bash
python3 examples/miss_attribution_test.py
python3 examples/identity_integrity_test.py
python3 examples/selftest.py
```


## v2.0.6 复核说明

同名同年且作者匹配的候选若对应多个不同 DOI，先记为不确定，在 match_reason 中列出候选编号和 DOI。缺 DOI 的候选不能掩盖已发现的冲突。基准文献有明确 DOI 且检索结果精确命中时，仍优先按 DOI 计入。请复核出版版本后再计算补检收益。
