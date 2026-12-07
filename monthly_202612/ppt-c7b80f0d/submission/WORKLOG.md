# WORKLOG

## 2026-12-04 · v2.0.0 统一规范升级

**目标**：把本包对齐统一交付规范（契约入口七段、拒绝码表、可复算 rubric、真实自测、
打包与上限核对），不改动已有的抽取与机检逻辑。

**改了什么**

1. `SKILL.md`
   - `version` 改为 `2.0.0`；`description` 保留原意，去掉实现细节堆叠。
   - 一级标题按规范重排：`触发场景`（原"何时使用"）、`输入`（原"输入识别"）、
     `输出`（原"输出契约"）、新增 `一条命令`、`失败态`、`能力边界`、`自检`。
   - `自检` 段加入 `python3 examples/selftest.py` 与 `python3 eval/metrics.py`。
2. 新增 `examples/selftest.py`：现场生成**合成**论文（10 页稿）与 `deck_spec.json`，
   依次真实执行 `kernel init` → `kernel index` → `paper_parse` → `deck_plan plan` →
   `kernel emit` → `deck_plan finalize` → `kernel check` → `deck_plan selfcheck`，
   共 27 项断言；负例为 `case.json` 缺失与"证据引文不在原文"。
3. 新增 `eval/rubric.json`（12 条）+ `eval/metrics.py`（独立复算，退出码 0/1）。
4. 新增 `references/blocked-reasons.md`：13 个拒绝码及 `detail` 必含内容。
5. 新增 `templates/checklist.json`（14 项）、`scripts/pack.py`、`README.md`、`WORKLOG.md`。

**为什么**

- 之前只有"流程说明"，没有可执行的验收：改动前后都无从判断交付是否真的成立。
  现在正例能一键复跑，负例能证明拒绝路径真的会拒绝。
- 之前 `partial` 只是状态词，现在要求 `limits` 或 `uncertainty` 写清缺哪一项
  （`eval/metrics.py: partial_reason`）。
- 之前资源上限靠人工数，现在 `scripts/pack.py` 输出 sha256 与三项上限核对结果。

**实测（本机，合成夹具）**

```
python3 examples/selftest.py   → 27 项断言，0 项失败，耗时 2.7 秒
python3 eval/metrics.py        → 12/12 项通过
python3 scripts/pack.py        → 见 dist/ppt-c7b80f0d-v2.0.0.zip.manifest.json
```

正例 `result.json`：`status=partial`，`slide_count=10`，逐页 60 秒合计 600 秒，
`selfcheck=PASS`，`render_log.exports=[deck.pptx, deck.pdf]`；
`partial` 的原因是合成夹具没有真实图片与表格数据，两页走了"保留全宽正文 + 图注"
的降级并写入 `uncertainty`——这是夹具的限制，不是脚本缺陷。

**没改的**

`kernel.py`、`paper_parse.py`、`spec_io.py`、`deck_plan.py`、`quote_check.py`
的逻辑一行未动；`references/` 下原有契约、评分维度映射、写法与示例未改。

## 历史（v2.2.0，2026-11-25）

上一轮修的是可复现的真实缺陷：题面页数上限被规格覆盖、论文不可读时误报"标题已解析"、
非法 JSON 抛栈、`visual.path` 带 `materials/` 前缀找不到图、文档命令统一 `python3`。
细节见 `SMOKE.md` 与上一版记录，本轮未重复验证这些条目。
