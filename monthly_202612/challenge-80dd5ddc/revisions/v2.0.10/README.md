# README

题目：科研知识库问答（`challenge-80dd5ddc`）。
包内不含预制答案：`evidence.json`、`chunks.json`、`quotes.json`、`result.json` 都由运行时对真实材料生成。

## 怎么跑

```bash
S=submission/scripts
python3 $S/kernel.py init    --case <case.json> --out <work>
python3 $S/kernel.py index   --materials <材料目录> --out <work>
python3 $S/kb_map.py         --materials <材料目录> --out <work>/kb
python3 $S/kb_search.py      --index <work>/kb/chunks.json --query "<检索式>" --out <work>/kb/hits_1.json
# Agent 依据 hits 写 quotes.json / answer.md / answer_text.txt / draft.json（证据表与答案不由脚本编造）
python3 $S/quote_check.py    --evidence <work>/quotes.json --corpus <work>/corpus.txt --out <work>/quote_check.json
python3 $S/kernel.py verify  --text <work>/answer_text.txt --evidence-dir <work> --out <work>
python3 $S/kernel.py emit    --draft <work>/draft.json --contract-dir <work> --work-dir <work> --out <out>
python3 $S/kernel.py check   --contract-dir <work> --out <out>

python3 examples/selftest.py   # 1 正例 + 2 负例
python3 eval/metrics.py        # 独立复算
python3 scripts/pack.py        # zip + sha256 + 上限核对
```

依赖：Python 3 标准库；不联网。

## 复用

沿用本包既有实现，逻辑未改写：

| 脚本 | 作用 |
|---|---|
| `kernel.py` | `init`（契约，别名容错）/ `index`（文件台账 + `corpus.txt`）/ `verify`（数字与引用守恒）/ `emit`（按契约回填）/ `check`（门禁） |
| `kb_map.py` | 类型/大小/sha1/可读/版本标记/重复组；`versions.json` 给出 `latest`/`superseded`/`basis`；`chunks.json` 段落级带行号区间 |
| `kb_search.py` | 段落索引上的 IDF 加权检索，命中带 `file + L起-止 + snippet` |
| `quote_check.py` | 引文逐字、来源、行号及显式论断一致性核验；损坏输入写结构化错误 |
| `evidence_semantics.py` | v2 证据的对象/指标等锚点、限定语、方向、因果措辞、冲突和研究身份检查 |

## 新写

本轮修改验证与交付层：

- `examples/selftest.py`：合成两版同名记录（v1 85.0% / v2 88.6%），真实驱动
  init → index → kb_map → kb_search → quote_check → verify → emit → check；
  正例 14 项断言 + 2 负例各 2 项；正例目录另写 `run.log` / `journal.jsonl` / `result_snapshot.sha`。
- `eval/metrics.py`：8 项独立复算（含"引文是否逐字出现在材料原文"）。
- `eval/rubric.json`、`references/blocked-reasons.md`、`templates/checklist.json`、
  `scripts/pack.py`、`README.md`、`WORKLOG.md`。

## 未验证

1. **真实案例的 `case.json` 与 `output_contract` 未见过**：`kernel.py` 只按别名表兼容，字段名不同会落空。
2. **只在 Markdown/纯文本材料上跑过**：PDF（含无文本层）、DOCX、XLSX、图片的实际抽取未验证。
3. **语义检查是保守字面规则**：能发现显式锚点和限定语不一致，不能证明复杂同义、跨句或因果结论成立。
4. **检索是词面 + CJK 二元组**：同义改写、跨段推理覆盖不足，`not covered` 可能偏多。
5. **`verify` 的整串数字**（如 `[3,5]`、`88.6%`）存在误报可能，SKILL 已要求以 `quote_check` 为准但未在真实答案上校准。
6. **`emit` 只从 `draft.fields` 与 `draft` 顶层取字段**，`limits` 必须写在 `draft` 顶层（写在 `fields` 里会丢），这是实现细节，官方契约未确认。
7. **冲突与多报告只经过合成材料验证**：真实研究的报告谱系仍需 Agent 根据 DOI、试验注册号和原文确认。
8. **状态枚举**：本包用 `ok/partial/blocked/refused`，平台是否另有取值未知。

## v2.0.6 实测

同一批 17 个完整交付案例：v2.0.5 按原 SKILL 声明的产物要求为 0/17，v2.0.6 为 17/17。旧版失分既包括
语义反例，也包括 emit 未复制 answer/审计/清单及空目录未阻断；该数字不是官方评分。单独看论断检测，旧版会放行
错组、错指标、限定语删除、相关因果化、无依据推断、未登记冲突和多报告独立计数。新版原回归 18 项、16/16、12/12 全过。

```bash
python3 examples/selftest.py
python3 examples/evidence_test.py
python3 examples/unit_test.py
python3 examples/semantic_test.py
```

## 本轮可复核迭代（2.0.6）

完整知识库交付中的语义 facet、空输入与无覆盖回答检查不足。

已新增 1 个确定性探针，并保留原始回归。`docset_review_test.py` 为 candidate-only；其余测试通过 `--skill-dir` 对同一输入运行 baseline 与候选。测试均为本地合成输入对照，不是官方评分或名次预测。

复现命令：

```bash
python3 examples/semantic_test.py --skill-dir ../../baselines/challenge-80dd5ddc --label baseline --artifacts ../../bohrium/probe_artifacts/challenge-80dd5ddc/semantic_test/baseline
python3 examples/semantic_test.py
python3 examples/selftest.py
```



## v2.0.7 分组与数值复核

对第二版证据格式中的直接陈述，逐条填写研究对象、指标和相关组别、时点。原文若为“A 组反应率 18%；B 组反应率 12%”，不可将 12% 写给 A 组。遇到 quantity_belongs_to_other_clause，请回查原句并拆分证据。若原文跨句省略主语，请人工确认后明确记录推断依据。脚本只识别部分分句与单位，不换算单位，也不能证明因果关系。

## v2.0.9 复核说明

跨行摘录需覆盖完整原句。例：引文从第 3 行延续到第 5 行时填写 L3-L5，不能只写 L3。核对报告中的 resolved_file、line 和 end_line。无来源、越界或残缺行号应回查，页码等非行号定位仍需人工确认。


数值核验区分常见单位前缀。例如 5 μM 与 5 nM 不匹配。支持部分微量单位的 μ、µ 和 u 写法，不自动换算量纲。请复核来源行与研究对象。

### 复查交付文件
成功交付时，quotes.json 与 fields.evidence 使用同一个完整数组。fields.answer 与 answer.md 同步，verify 所用文本仅可省略文档定位标记。若资料改版，先 index 再重新核验引文与答案。无证据的成功交付需要说明 not covered 并提供逐项零命中检索记录。运行 python3 examples/delivery_test.py 检查 19 个合成场景。
