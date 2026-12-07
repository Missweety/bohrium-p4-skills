# README（challenge-308a6fdc 学术论文写作）

版本 v2.0.0。入口 `scripts/kernel.py`（子命令）与 `scripts/section_audit.py`。
本包只交 Skill 与脚本，不含预制稿件；`result.json`、`manuscript.md` 必须由运行时真实执行生成。

## 怎么跑

```bash
python3 scripts/kernel.py init   --case /input/case.json --out /app/work
python3 scripts/kernel.py index  --out /app/work
python3 scripts/kernel.py build  --draft /app/work/draft.json --out /app/work
python3 scripts/kernel.py verify --text /app/work/manuscript.md --evidence-dir /app/work --out /app/work
python3 scripts/section_audit.py --draft /app/work/manuscript.md --map /app/work/source_map.json \
  --template /app/work/section_template.json --corpus /app/work/corpus.txt \
  --plan /app/work/draft.json --out /app/work/audit.json
python3 scripts/kernel.py emit   --draft /app/work/draft.json --contract-dir /app/work \
  --work-dir /app/work --out /app/output
python3 scripts/kernel.py check  --out /app/output --contract-dir /app/work      # 必须 PASS

python3 examples/selftest.py                                                     # 1 正例 + 3 负例
python3 eval/metrics.py --out /app/output --work /app/work                       # 独立复算
python3 scripts/pack.py                                                          # 打包 + 上限核对
```

依赖：Python 3.9+ 标准库。

## 复用

既有链路的职责未改，本轮只补外围契约与自测。

| 模块 | 作用 |
| --- | --- |
| `scripts/kernel.py` `init` | 读 case.json（别名容错），写 `contract.json`；缺案例时 `status=blocked` 并退出 1 |
| `scripts/kernel.py` `index` | 走材料目录（含内联 materials），写 `evidence.json` + `corpus.txt`；零文件时退出 1 |
| `scripts/kernel.py` `build` | 由 `draft.json` 渲染 `manuscript.md`（章节/图注/参考文献/声明） |
| `scripts/kernel.py` `verify` | 数值按数值相等比较、引用按 bib/编号解析，写 `claims.json` |
| `scripts/kernel.py` `emit` | 合并 draft + 契约 + 审计结论，写 `result.json` 与 md 产物 |
| `scripts/kernel.py` `check` | 校验契约字段、产物存在、source_map 结构、status/limits 一致 |
| `scripts/section_audit.py` | 章节完整性、数值绑定、引用可解析、冲突与占位符检查 |
| `references/section-template.md`、`references/example.md` | 章节模板与示意输入输出 |

## 新写

- `references/blocked-reasons.md`：10 类拒绝/降级原因（缺案例、零材料、编造数字、引用未解析、
  事实卡损坏、契约字段缺失、审计失败等），逐条写触发条件与必须写明的措辞。
- `references/output-contract.md`：改为「产物 | 是否必需 | 字段 | 生成条件」表，末尾列未确认项。
- `eval/rubric.json` + `eval/metrics.py`：9 条可机检项（契约、产物、事实卡可追溯、正文数值可绑定、
  审计一致、结构完整、无绝对路径、状态枚举）；`metrics.py` 不 import 被测脚本。
- `examples/selftest.py`：合成材料（csv/md/bib），1 正例 + 3 负例共 31 项断言；正例输出目录写
  `run.log`、`journal.jsonl`、`result_snapshot.sha`。
- `scripts/pack.py`、`templates/checklist.json`（14 项）、README、WORKLOG、`GITHUB_URL.txt`。
- `SKILL.md`：版本 1.1.0 → 2.0.0，补「失败态」判定表与「自检」段。
- 两处实测修复见下。

## 本轮修的两个实测缺陷

1. **`emit` 把契约字段 `artifact_path` 写成 null**：契约填充循环先跑，`artifact_path` 被补成
   `None`，后面的 `setdefault` 再也填不上，导致 `emit` 退 1、`check` 判 `artifact_path empty`。
   修法：在契约循环之前先把 `artifact_path=manuscript.md` / `artifact_format=md` 就位。
2. **零材料时 `index` 返回 0**：`_candidate_materials` 总会回落到 case 目录，`roots` 非空但
   文件数为 0，旧逻辑只在 `roots`/`inline` 都空时才拦截，于是空语料被当成 `ok`。
   修法：索引结果为空时写 `evidence.json{status:blocked}` 并退出 1（打印 `no material files found`）。

## 未验证

1. **未在平台固定案例上跑过**：本轮只用自造的合成材料（一张 csv、一条 md 实验记录、一条 bib）验证。
2. **官方契约字段名未确认**：`artifact_path`、`source_map` 的键名见 `references/output-contract.md` 待确认项。
3. **`status` 枚举未与平台核对**：本包输出 `ok`/`partial`/`blocked`/`refused`，同时接受 `success`。
4. **docx/xlsx/pdf 抽取未实测**：`index` 内置抽取器只在 md/csv/bib 上跑过，未用真实 docx/xlsx/PDF 验证。
5. **`refused` 状态未触发过**：只在枚举中预留，缺少官方判定口径。
6. **章节字数与期刊模板未对齐**：`section_template.json` 的 `min_words` 是自定阈值，未按目标期刊核对。
7. **图表题注只在文本层校验**：不读取图片内容，无法判断题注与图是否真的对应。
8. **多材料冲突处理只做了"两值都保留"**：`conflicts` 的结构与平台字段未对齐。
