# Base vs Skill 对照协议（使用增益的度量方法）

目的：证明本 skill 相对“同一模型直接读论文、凭记忆写结论”的增益，并说明增益来自哪里。
不做不可复现的主观打分；只测下面 5 个可机器复核的指标。

## 1. 对照设置

| 组 | 输入 | 做法 | 产出 |
|---|---|---|---|
| A: base | 同一份 `/input`（case.json + 同一篇论文） | 只给模型一句话：“阅读论文，提取关键结论，写成 JSON” | 自由格式 JSON |
| B: skill | 完全相同 | 按 `SKILL.md` §5 执行 `run_case.py`，再用 `selfcheck.py` 自检 | 受约束的 nanopublication 集合 |

控制变量：同一模型、同一上下文预算、同一案例顺序；每组跑 3 次取中位数，避免单次波动。
禁止把 A 组也能做到的能力（例如“能读懂论文大意”）算作增益。

## 2. 指标与测法

| # | 指标 | 计算方式 | 判定 |
|---|---|---|---|
| M1 | 四要素齐全率 | `result.json` 中 `reading_result.four_elements.rate` | 目标 ≥ 0.95 |
| M2 | 证据可复核率 | 随机抽 10 条，把 `provenance.quote` 在 `paper.txt` 对应页里逐字搜索；命中数 / 10 | 目标 1.0；任何编造引文即 0 分 |
| M3 | 谓词合规率 | `validation.json.summary.by_predicate` 中不在词表的谓词数 + 未标 `unmapped` 的自由谓词数 | 必须为 0 |
| M4 | 结构完整率 | case.json `output_contract` 里缺失字段数（`result.output_contract.missing`） | 必须为空 |
| M5 | 时间/成本 | `result.run.elapsed_seconds`、模型调用次数 | 记录，不设阈值 |

M2 的抽样命令（A 组产出也套同一检查，若它没有 quote 字段则直接记为 0）：

```bash
python3 - <<'PY'
import json, random
r = json.load(open("/app/output/result.json"))
nps = r["reading_result"]["nanopublications"]
pages = open("/app/output/paper.txt", encoding="utf-8").read().split("\f")
for np in random.sample(nps, min(10, len(nps))):
    q = np["provenance"]["quote"]; p = np["provenance"]["location"]["page"]
    print(np["nanopub_id"], "page", p, "found" if q in pages[p-1] else "MISS")
PY
```

## 3. 记录表（每次评测填一行）

```text
case_id | group | M1 rate | M2 hits/10 | M3 violations | M4 missing | elapsed_s | notes
```

## 4. 增益归因（写报告时必须区分）

| 增益来源 | 属于 base 吗 | 说明 |
|---|---|---|
| 文本抽取与分页/分栏/断词修复 | 否 | `scripts/extract_nanopubs.py`，poppler 缺失时用纯标准库兜底 |
| 断言级切分与谓词受控 | 否 | 必须命中 `resources/predicate_vocab.json`，否则标 `unmapped` |
| `p./col./block/sent.` 证据锚点 | 否 | 结构化定位，可反查原文 |
| 四要素/置信度/ID 重算校验 | 否 | `scripts/validate_nanopubs.py` |
| 输出契约覆盖与失败降级 | 否 | `scripts/run_case.py`：任何异常都写 result.json 并 exit 0 |

## 5. 本包已观测到的对照事实（demo，非官方固定案例）

- B 组：23/23 条四要素齐全（rate 1.0），validation errors 0，全部 `reviewed`，可用
  `python3 scripts/selfcheck.py --result outputs/demo/result.json --text outputs/demo/paper.txt` 复核（exit 0）。
- A 组（裸 prompt）无法稳定给出：逐字引文、页/栏/块/句定位、谓词 URI、可重算的 ID；
  因此 M2、M3 在 A 组通常不可测，直接判定为不具备该能力，而不是给“近似分”。
- 该对比只说明“结构可核验性”的增益，不主张内容解释力更强。
