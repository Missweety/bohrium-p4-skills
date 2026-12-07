# README

题目：论文质量审查 · 研究方法与统计审查（`challenge-9e7302fd`，2026-12 玻尔月赛）。
本包只交 Skill 与运行脚本，不含预制答案：`result.json` / `review-report.md` 必须由平台运行时读取真实材料生成。

版本：v2.0.0。

## 怎么跑

```bash
python3 scripts/audit.py prepare --input /input --out /app/work/audit
# 读完 source-index.md 后填写 review-template.json → /app/work/reviewed.json
python3 scripts/audit.py render --evidence /app/work/audit/evidence.json --review /app/work/reviewed.json --out /app/output

python3 scripts/check_statistics.py --input /app/work/reported-estimates.json --out /app/work/stat-check.json

python3 examples/selftest.py     # 1 正例 + 2 负例，真实调用入口
python3 eval/metrics.py          # 独立复算正例产物，全过退出码 0
python3 scripts/pack.py          # 打包 + sha256 + 资源上限核对
```

依赖：Python 3.10+，标准库；PDF 抽取用系统 `pdftotext`。不联网、无硬编码路径。

## 复用

- `scripts/audit.py`（`prepare`/`render`）与 `scripts/check_statistics.py`：v2.0.0 前既有，本轮未改动一行逻辑。
- `references/output-contract.md`：原有接口说明保留，本轮补产物清单表与未确认项。

## 新写

- `examples/fixtures/case/`：两份**合成**夹具（`合成稿件（非真实论文，仅用于自测）` 与带 `output_contract` 的 `case.json`）。
- `examples/selftest.py`：真实调用 `prepare` → 由 evidence.json 派生 `reviewed.json`（只搬运真实段落定位与哈希）→ `render`；负例覆盖 `check_statistics` 的 `invalid_arms`（非 0 退出）与 `render` 的 `quote_not_in_source`（`validation.passed=false`）。正例目录由 selftest 生成 `run.log`、`journal.jsonl`、`result_snapshot.sha`。
- `eval/rubric.json` + `eval/metrics.py`：10 条检查，独立读取产物，不 import 被测脚本。
- `references/blocked-reasons.md`：25 个拒绝码，覆盖输入缺失、字段非法、依赖缺失（无 `pdftotext`）、证据不足四类。
- `templates/checklist.json`、`scripts/pack.py`、`README.md`、`WORKLOG.md`。

## 未验证（不要当成已成立）

1. **未在官方三个固定案例上运行**：夹具是纯文本合成材料；真实 PDF 的双栏、表格、统计输出附录未验证。
2. **`audit.py` 的退出码固定为 0**：`prepare` 的拒绝写在 `preparation.json`（`status=failed`），`render` 的拒绝写在 `validation.json`（`passed=false`）。若平台只看退出码，会漏判——本轮未改入口，已在 blocked-reasons.md 写明。
3. **`check_statistics` 输入字段名未与官方统计输出对齐**：`p`/`ci`/`estimate`/`arms`/`scale` 是本包自定字段。
4. **配对/重复测量未处理**：脚本按独立样本或汇总值处理，配对结构只在文本层面要求 Agent 说明。
5. **`case.json` 键名与 `output_contract` 包装层未穷尽**。
6. **`judgment`/`severity` 枚举未与平台对齐**。
7. **`validation.passed` 的判定口径是本包自定**（六面全 `checked` + 无拒绝项 + 无未完成 facet），平台是否采信未确认。
8. **合成夹具只覆盖 1 条 finding**：多条 finding、跨文件引用、`unable_to_determine` 组合未在自测中覆盖。
