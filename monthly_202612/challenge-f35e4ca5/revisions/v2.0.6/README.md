# README

`challenge-f35e4ca5`（科研图表解析与数值证据抽取）的 Skill 包。只交方法、脚本与合成材料；
正式案例的字段值与证据必须由运行时对平台提供的材料执行生成。

入口：`scripts/run_case.py`；一条命令见 `SKILL.md`。

## 复用

抽取入口和核对模块如下。

- `scripts/run_case.py`：一例一次的端到端编排（材料发现 → 抽取 → 表/图注/轴/数值 → 字段抽取 →
  证据装配 → 独立审计 → `result.json`）。
- 同目录下的抽取/审计模块与 `resources/`（字段词表、抽取协议、验收清单）一并沿用。
- `references/method.md`、`references/review_protocol.md`、`references/result_schema.json`：
  方法、评审口径与结果 schema。

## 新写

- `examples/selftest.py`：真实调用 `run_case.py`，1 正例 + 2 负例共 28 项断言；
  正例复用包内**合成**材料（`paper.md` + `table_dose.csv` + `target-fields.json`）。
- `eval/rubric.json` + `eval/metrics.py`：16 项独立复算（表格行数与数值个数复算、
  锚点格式、A3–A6 审计项、图片像素不虚报）。
- `references/blocked-reasons.md`：status/stderr → 拒绝码映射，含"退出码恒为 0"的说明。
- `scripts/pack.py`、`templates/checklist.json`：打包核对与 14 项自检。

## 已知缺陷（本轮实测发现，未修）

- 输入目录不存在、空目录、`materials` 全部缺失时，`run_case.py` **退出码仍为 0**，
  只把 `status` 写成 `failed`、`coverage` 写 null。下游若只看退出码会误判成功。
  selftest 因此按 `status` 判负例，而不是按退出码。
- 目录内只有表格、没有正文时，结果为 `status=success` 且 `parsed=null`，
  没有降级为 partial；这是"成功但没有任何结构化结果"的过宽的判定。

## 未验证

1. **PDF 路径未运行**：夹具是 markdown + CSV；`pdftotext`/`pypdf` 分支未在真实 PDF 上验证。
2. **图片像素读数**：支持已核对像素坐标的标定换算，不自动识别图例或刻度。
3. **跨页表与合并表头**：只有 `continued_from` 约定，未验证。
4. **`result.json` 字段未与官方对齐**：`parsed`/`coverage` 结构为本包自定义。
5. **未在平台 3 个固定案例上运行**：只跑包内合成材料。
6. **单位/量纲变体**：µM、μM、uM 的归一在合成材料上生效，其他写法未覆盖。
7. **审计 A7 边界字段**：只做存在性检查，语义正确性由人工抽检。

## v2.0.6 多表核对

使用相对输入路径 source_file 和横轴单位 x_unit 指定查询。剂量按十进制等值匹配，表格来源和列位置随字段保存。多个同剂量行无法唯一选取时应核对分组，不取首行。缺失材料或仅有图像时，不推测像素读数。运行 python3 examples/source_test.py 重现本地合成测试，可用 SKILL_ROOT 指定对照版本。
