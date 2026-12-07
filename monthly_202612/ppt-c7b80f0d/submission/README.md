# 复用、新写与未验证

本包做的是"论文 → 10–14 页学术汇报"的转换：先抽取原文事实，再排页序、写页级规格、
跑机检、导出可编辑文件与讲稿。本文件只说三件事：哪些是沿用的、哪些是这轮补的、
哪些还没跑过。

## 1. 复用（沿用原有实现，本轮未重写）

| 文件 | 作用 | 本轮状态 |
|-|-|-|
| `scripts/kernel.py` | 契约归一化、材料索引、结果落盘、输出自检 | 未改动 |
| `scripts/paper_parse.py` | PDF/docx/md/txt 字段抽取，缺字段标 `missing` | 未改动 |
| `scripts/spec_io.py` | 页级规格归一化、Marp/讲稿/时间表渲染、可选 pptx/pdf 导出 | 未改动 |
| `scripts/deck_plan.py` | 页/秒预算、全部机检项、`selfcheck.json` | 未改动 |
| `scripts/quote_check.py` | 独立引文逐字核验 | 未改动 |
| `references/deck-contract.md`、`quality-rubric.md`、`slide-narrative.md`、`example.md` | 字段契约、评分维度映射、写法与反例、合成示例 | 未改动 |
| `SMOKE.md` | 历史真实命令与输出记录 | 未改动 |

## 2. 新写（本轮按统一规范补的）

| 文件 | 作用 |
|-|-|
| `examples/selftest.py` | 现场生成**合成**论文与页级规格，真实跑 8 步流水线；1 正例 + 2 负例；生成 `run.log`、`journal.jsonl`、`result_snapshot.sha` |
| `eval/rubric.json` | 12 条可复算检查（case_id、status、契约字段、页数、秒数、页级字段、引文、selfcheck、产物页数、导出件） |
| `eval/metrics.py` | 独立复算上述检查，输出 `{checks, all_pass}`，退出码 0/1；不 import 被测脚本 |
| `references/blocked-reasons.md` | 13 个拒绝码：输入缺失、字段非法、证据不足、依赖缺失、预算越界 |
| `templates/checklist.json` | 14 项交付前自检 |
| `scripts/pack.py` | 打包到包外 `dist/`，附 sha256、文件数/单文件/总量核对 |
| `README.md`、`WORKLOG.md` | 复用与新写的边界、本轮改动与实测数字 |
| `SKILL.md` | 补"触发场景/输入/输出/一条命令/失败态/能力边界/自检"七段，版本号统一为 2.0.0 |

## 3. 未验证（没跑过就不写"已验证"）

1. **官方 3 个固定案例未运行**：平台案例不在本机，正例全部是合成夹具（`examples/_out/materials/paper.md` 为自写论文）。
2. **pdf 渲染只在本机验证**：`deck.pdf` 由本机 soffice 转出；换一台没有 soffice 的机器会降级为 `partial`，该路径未在目标评测机实测。
3. **pptx 跨软件打开未验证**：只确认 `python-pptx` 能生成且页数正确，未在 PowerPoint/Keynote 里逐页检查溢出与字体替换。
4. **真实 PDF 文本层**：合成夹具用 Markdown，未覆盖"扫描版无文本层 PDF"的 `blocked` 路径。
5. **图表图片插入未验证**：合成夹具没有真实图片文件，第 6 页走了"找不到图像文件"的降级分支（已写入 `uncertainty`）。
6. **数字回溯的严格模式**：只验证过"数字都在原文"的正例，未构造"页面数字原文没有"的负例。
7. **题面 `max_slides` 小于 10** 时的窗口收敛逻辑：本轮只用到 12 的上限，未实测 6 页上限。

## 4. 怎么复核本包

```bash
python3 examples/selftest.py     # 27 项断言，0 项失败
python3 eval/metrics.py          # 12 项检查，全过
python3 scripts/pack.py          # 资源上限核对 + zip + sha256
```

正例输出在 `examples/_out/positive/`，负例证据在 `examples/_out/negative_no_case/`
与 `examples/_out/negative_bad_quote/`。
