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
| `kernel.py` | `init`（契约，别名容错）/ `index`（文件台账 + `corpus.txt`）/ `verify`（数字与引用守恒）/ `emit`（按契约回填）/ `check`（门禁） |
| `kb_map.py` | 类型/大小/sha1/可读/版本标记/重复组；`versions.json` 给出 `latest`/`superseded`/`basis`；`chunks.json` 段落级带行号区间 |
| `kb_search.py` | 段落索引上的 IDF 加权检索，命中带 `file + L起-止 + snippet` |
| `quote_check.py` | 引文逐字核验，落 `source_path`、核对行号区间（`locator_ok`） |

## 新写

本轮只补验证层：

- `examples/selftest.py`：合成两版同名记录（v1 85.0% / v2 88.6%），真实驱动
  init → index → kb_map → kb_search → quote_check → verify → emit → check；
  正例 14 项断言 + 2 负例各 2 项；正例目录另写 `run.log` / `journal.jsonl` / `result_snapshot.sha`。
- `eval/metrics.py`：8 项独立复算（含"引文是否逐字出现在材料原文"）。
- `eval/rubric.json`、`references/blocked-reasons.md`、`templates/checklist.json`、
  `scripts/pack.py`、`README.md`、`WORKLOG.md`。

## 未验证

1. **真实案例的 `case.json` 与 `output_contract` 未见过**：`kernel.py` 只按别名表兼容，字段名不同会落空。
2. **只在 Markdown/纯文本材料上跑过**：PDF（含无文本层）、DOCX、XLSX、图片的实际抽取未验证。
3. **`quote_check` 的行号核对依赖 corpus 的分块标记**：多文件同名（如两个 `notes.md`）时的消歧未实测。
4. **检索是词面 + CJK 二元组**：同义改写、跨段推理覆盖不足，`not covered` 可能偏多。
5. **`verify` 的整串数字**（如 `[3,5]`、`88.6%`）存在误报可能，SKILL 已要求以 `quote_check` 为准但未在真实答案上校准。
6. **`emit` 只从 `draft.fields` 与 `draft` 顶层取字段**，`limits` 必须写在 `draft` 顶层（写在 `fields` 里会丢），这是实现细节，官方契约未确认。
7. **冲突并列未在真实矛盾材料上验证**：自测里只构造了 v1/v2 数值差异。
8. **状态枚举**：本包用 `ok/partial/blocked/refused`，平台是否另有取值未知。
