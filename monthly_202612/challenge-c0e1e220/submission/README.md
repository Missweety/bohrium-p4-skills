# README

题目：统计分析与结果解读（`challenge-c0e1e220`，2026-12 玻尔月赛）。
本包只交 Skill 与运行脚本，不含预制答案：统计结果必须由平台运行时读取真实数据生成。

版本：v2.0.0。

## 怎么跑

```bash
python3 scripts/kernel.py init --case /input/case.json --out work
python3 scripts/kernel.py index --materials /input --out work
python3 scripts/data_profile.py --input /input/<data>.csv --out work
python3 scripts/stat_report.py --input /input/<data>.csv --value <结局列> --group <分组列> --out work
cp work/stat_results.csv work/report.md work/stat_report.json /app/output/
python3 scripts/kernel.py emit --draft work/draft.json --contract-dir work --out /app/output
python3 scripts/kernel.py check --out /app/output --contract work/contract.json

python3 examples/selftest.py     # 1 正例全链路 + 2 负例
python3 eval/metrics.py          # 独立复算正例产物，全过退出码 0
python3 scripts/pack.py          # 打包 + sha256 + 资源上限核对
```

依赖：Python 3.9+，仅标准库；p 值由内置不完全 beta/gamma 计算，不依赖 scipy/numpy。不联网、无硬编码路径。

## 复用

- `scripts/kernel.py`、`data_profile.py`、`stat_core.py`、`stat_report.py`：v2.0.0 前既有，本轮一行逻辑未改。
- `references/stat-test-selection.md`、`references/reporting-rules.md`：原有判定矩阵与口径模板保留。
- `references/output-contract.md`：原有字段表保留，本轮补产物表与未确认项。

## 新写

- `examples/fixtures/case/`：**合成**夹具——`data.csv`（3 组 × 10 行、全部虚构数值）与带 `output_contract` 的 `case.json`。
- `examples/selftest.py`：29 项断言，真实跑 `init→index→profile→stat_report→emit→check`；负例为“结局列不存在 → `value_column_missing`”与“门禁缺产物 → `artifact_missing`”。正例目录由 selftest 生成 `run.log`、`journal.jsonl`、`result_snapshot.sha`。
- `eval/rubric.json` + `eval/metrics.py`：15 条检查，其中 `descriptives_recompute` 与 `n_total_matches_source` 用源表自行重算 mean/sd/n。
- `references/blocked-reasons.md`：19 个拒绝码。
- `templates/checklist.json`、`scripts/pack.py`、`README.md`、`WORKLOG.md`、`GITHUB_URL.txt`。

## 未验证（不要当成已成立）

1. **未在官方案例上运行**：夹具为 3 组 × 10 行合成数据；真实问卷/随访/组学表的缺失与不平衡未验证。
2. **配对/重复测量未实现**：只做文本层提示，配对 t/Wilcoxon/混合模型未跑。
3. **与 scipy 的数值一致性未在 v2.0.0 重测**：`stat_core.py` 自带的对照结论沿用旧记录，本轮没有重跑对照。
4. **`metrics.test`/`metrics.effect_size` 字段名未与平台对齐**。
5. **`status=review` 的触发阈值为本包自定**（偏度>1、n<5、方差比>4 等）。
6. **`output_contract` 包装层未穷尽**；`case.json` 键名仅按别名兼容。
7. **多组事后比较未做**：只报“未做事后两两比较”，Holm/BH 未实现。
8. **超预算降级路径未实测**（900s/64 请求）。
