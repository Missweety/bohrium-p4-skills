# README

题目：深度研究 Agent——拆解、取证、分级、有边界地综合（`agent-f8fb8bda`）。
包内不含预制综述：`evidence_rank.json`、`quote_check.json`、`report_audit.json`、`result.json`
都在运行时对真实材料生成。

## 怎么跑

```bash
S=submission/scripts
python3 $S/kernel.py init    --case <case.json> --out <work>
python3 $S/kernel.py index   --materials <材料目录> --out <work>
# Agent 依据 corpus 写 work/evidence_table.json / work/quotes.json / work/report.md / work/search_log.json
python3 $S/evidence_rank.py  --table <work>/evidence_table.json --out <work>/evidence_rank.json
python3 $S/quote_check.py    --evidence <work>/quotes.json --corpus <work>/corpus.txt --out <work>/quote_check.json
python3 $S/report_audit.py   --report <work>/report.md --rank <work>/evidence_rank.json \
        --search-log <work>/search_log.json --evidence <work>/evidence.json \
        --out <work>/report_audit.json --strict
python3 $S/kernel.py verify  --text <work>/report.md --evidence-dir <work> --out <work>
python3 $S/kernel.py emit    --draft <work>/draft.json --contract-dir <work> --out <out>
python3 $S/kernel.py check   --out <out>

python3 examples/selftest.py   # 1 正例 + 2 负例
python3 eval/metrics.py        # 独立复算
python3 scripts/pack.py        # zip + sha256 + 上限核对
```

依赖：Python 3 标准库；不联网。

## 复用

沿用本包既有实现，逻辑未改写：

| 脚本 | 作用 |
|---|---|
| `kernel.py` | `init`（契约，别名容错）/ `index`（文件台账 + `corpus.txt` 分块标记）/ `verify`（数字与引用守恒）/ `emit`（按契约回填，`limits` 取 draft 顶层）/ `check`（全量门禁） |
| `evidence_rank.py` | 按来源层级 / 直接性 / 研究设计分级（A–X/D），时间窗、`gaps`、`conflicts`、`single_source_subqs` |
| `quote_check.py` | 按 `===== FILE: =====` 分块核对声明源，区分 `not_verbatim` / `wrong_source` / `source_not_in_corpus` |
| `report_audit.py` | 八段结构、结论锚点、反证位置、缺口声明、材料数量措辞、过度断言、禁止措辞七类核对 |

## 新写

本轮只补验证层：

- `examples/selftest.py`：合成一对冲突证据（`a.md` 正相关 / `b.md` 未复现）+ 一个未覆盖子问题，
  真实驱动 init → index → evidence_rank → quote_check → report_audit(`--strict`) → verify → emit → check；
  正例 17 项断言 + 2 负例各 2 项；正例目录另写 `run.log` / `journal.jsonl` / `result_snapshot.sha`，
  并复制 `evidence_rank.json` / `quote_check.json` / `report_audit.json` 供 `eval/metrics.py` 复算。
- `eval/metrics.py`：13 项独立复算（锚点可解析、缺口已声明、审计八段、partial 必带 limits）。
- `eval/rubric.json`、`references/blocked-reasons.md`、`templates/checklist.json`、
  `scripts/pack.py`、`README.md`、`WORKLOG.md`。

## 未验证

1. **真实 `case.json` 与 `output_contract` 未见过**：只按别名表兼容；`evidence_table.json` 的字段名也是本包自定。
2. **只在两份 Markdown 合成材料上跑过**：PDF/DOCX/XLSX、表格数据、大体量语料未验证。
3. **证据分级规则只在合成样本上验证**：RCT/队列/综述等真实来源类型的升降级未校准。
4. **结论段锚点规则按句长 ≥24 字判定**：中文长句/分号句可能被漏检或误报，未在真实报告上校准。
5. **`report_audit` 的过度断言检测依赖固定措辞表**：「一致表明」的替代说法不在表内。
6. **`verify` 的整串数字**（如 `0.42`、`L3-3`）误报风险未在真实文本上评估。
7. **`emit` 只从 `draft.fields` 与 `draft` 顶层取数**，`limits` 必须写在顶层（写在 `fields` 会丢）。
8. **未验证 `single_source_subqs` 的降级要求**：正例里两个子问题来源情况不同，未构造单来源场景。


## v2.0.2 证据复核

逐条检查 source_path 与文件内行号 L3 或 L3–L5。遇到同名文件，需补全路径后重跑。locator_verified 为 false 时只确认文本出现，PDF 页段需人工回查。用 --as-of 指定截止年份，缺来源或晚于该年份的记录不计覆盖。

## v2.0.3 核对步骤

正式汇总时在 evidence_rank.py 命令末尾加 --corpus work/corpus.txt。程序按同一张证据表核查文件与行号，未通过的引文不计覆盖。重复编号需重新编号，未登记的子问题需补录。metadata_only 仅为预排，不能作为引文已核实的依据。路径去重不代表独立研究去重。

## v2.0.4 复核说明

成稿前用 report_audit.py --strict 核对结论。排除项可保留在证据矩阵，不能作为结论依据。冲突段请标出反向或混合证据编号。每项未覆盖问题均要记录自己的 query、hits 与 empty。检索有命中但证据不足时应说明排除原因。路径去重无法判定不同报告是否来自同一研究。
