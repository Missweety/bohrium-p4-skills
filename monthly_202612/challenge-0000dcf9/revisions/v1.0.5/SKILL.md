---
name: local-edit-guard
description: 对科研插图做"只改指定区域"的局部修改（颜色/材质/形状/素材替换），并把保护区域逐像素锁回底图；支持多轮连续修改，每轮严格基于用例指定的上一轮版本，底图选错时返回 blocked 而不是继续改。输出每轮结果图、修改前后对照、差异图、编辑记录与 result.json。
version: 1.0.5
---

# 局部修改与连续版本保护

两个最容易出错的地方，这里都做成了硬约束：

1. **只改该改的**——所有像素操作限制在 target 矩形内，改完把保护区整块从底图贴回，
   再由检查逐像素复核"保护区内是否 100% 等于底图"；
2. **不选错底图**——每轮的 `base` 必须是上一轮已确认的输出，否则直接 `blocked`。
   连续改动丢版本，往往就是这一步错了。

## 触发场景

- 只想换图里某个对象的颜色 / 材质 / 形状 / 素材，其他区域绝不能动；
- 已经改过两三轮，新的一轮必须接在**上一轮结果**上，不能回到原始图；
- 需要留"改前 vs 改后 + 差异图 + 修改记录"作为可核对的证据。

不适用：成组文字与中英双语排版（属 G04）；凭空补出原图里没有的实验细节。

## 输入

`/input/case.json`：

| 字段 | 含义 |
|---|---|
| `versions[]` | `{id, file, parent?, confirmed?}`；`file` 可为 PNG/JPG/SVG |
| `base_version` | 起始版本 id（也可以由 `versions[0]` 推断） |
| `rounds[]` | 每轮：`{round, base, target:{region:[x,y,w,h]}, change:{...}, protect:[{name, region}], mode?}` |
| `change.type` | `fill_color` / `replace_color` / `hatch` / `shape` / `asset_replace` |
| `change.value` | 目标颜色（`#RRGGBB`） |
| `change.from_color` | 可选：只改与该色相近的像素 |
| `change.tolerance` | 可选：色距阈值（默认 80） |
| `change.asset` | `asset_replace` 用到的素材文件（相对 case.json） |
| `rounds[].mode` | `accumulate`（默认）或 `independent`（从旧版本另开分支） |

## 输出

| 文件 | 内容 |
|---|---|
| `versions/<output_id>.png` | 每轮结果图 |
| `before_after/<output_id>.png` | 左右对照（左底图 / 右结果） |
| `diff/<output_id>.png` | 差异图（改动像素标红） |
| `edit_log.json` | 逐轮：底图 sha、区域、变更参数、改动像素数、均值色、文件清单 |
| `version_chain.json` | 版本链（谁基于谁 + 每版 sha256） |
| `run.log` / `journal.jsonl` | 真实执行轨迹 |
| `result.json` | `case_id` / `status` / `outputs` / `checks` / `issues` / `reason` |

见 `references/output-contract.md`。

## 一条命令

```bash
python3 scripts/main.py --case /input/case.json --out /app/output
```

可选 `--background "#FFFFFF"`（计算对象覆盖率/材质时用）。
退出码：`0` 全过 / `1` 部分成功 / `2` blocked / `3` 参数错误。

## 执行步骤（AI 按序做）

1. 读 case，确认 `versions`、`base_version`、`rounds`、每轮 `base` 与 `target.region`；
2. 跑命令（**一次跑完，不要手工 PS 改图**）；
3. 读 `result.json`：
   - `success` → 汇报每轮改了什么、保护区是否 0 改动、链头版本；
   - `partial` → 逐条列 `check_failed:*`（典型：`target_changed` 颜色偏离、`outside_untouched` 有越界改动）；
   - `blocked` → 原样引用 `reason.code`/`detail`，说明**没有**产出任何版本图；
4. 汇报时把 `versions/`、`before_after/`、`diff/` 一并指出来，方便人工复核。

## 判定契约

| 维度 | 合格线 | 证据 |
|---|---|---|
| 指定部分改好 | 目标区改动像素 ≥ max(12, 面积 1%)；颜色类修改均值色距离 ≤70 | `target_changed` |
| 不该改的没改 | 保护区逐像素 == 底图；目标+保护之外改动像素 == 0 | `protected_intact` / `outside_untouched` |
| 保留前几轮 | 每轮底图 == 上一轮输出（sha 链闭合）；旧改动区域均值漂移 ≤40 | `version_inheritance` |
| 交付合规 | 各版本图幅一致；有对照图；日志 sha 与实际一致 | `canvas_consistent` / `deliverables` |

## 失败态

| reason.code | 触发条件 |
|---|---|
| `case_file_missing` / `case_json_invalid` | 找不到/读不懂 case.json |
| `versions_invalid` / `rounds_missing` | 版本条目缺 id / 没有轮次 |
| `region_invalid` | 区域越界或宽高非正（**不裁剪、不外扩**） |
| `unsupported_change` | 修改类型不在支持范围（不猜实现） |
| `asset_missing` | `asset_replace` 的素材不存在 |
| `unknown_base_version` | 指定底图版本不存在 |
| `stale_base_version` | 没接在上一轮已确认结果上（会丢改动） |
| `base_image_missing` / `base_image_unreadable` | 底图不存在或读不了 |

## 能力边界

- **不做生成式重绘**：不调用图像模型（`runtime.model_requests` 恒为 0），每一步都是可复算的像素运算，
  因此同一输入必得同一输出。
- `fill_color` / `hatch` 需要能界定"目标对象"：默认用区域中心色 + 色距阈值；
  若目标对象与背景同色系、或区域中心落在背景上，会改错范围——**此时应在用例里给 `from_color`**
  或收紧 `tolerance`，本 Skill 不会替你做语义分割。
- `shape` 会把区域内清成背景色再画新形状，区域内若有别的对象会被覆盖；保护请写进 `protect`。
- 不支持：渐变、纹理贴图混合、多对象同时改、文字排版（属 G04）。
- 底图为 SVG 时会先用包内栅格化器转位图（仅覆盖本包支持的 SVG 子集），复杂 SVG 的
  滤镜/蒙版会被忽略并在 `notes` 记录。

## 文件职责

`scripts/main.py` 入口（含预检）；`scripts/spec.py` 用例解析与区域校验；
`scripts/pixels.py` 像素运算（着色/材质/形状/贴图/对照图/差异图）；
`scripts/checks.py` 6 项机检；`scripts/svgcore.py` SVG 子集与栅格化；
`scripts/resultkit.py` 结果与日志；`eval/` rubric 与复算；`examples/` 正负例与 `selftest.py`。

## 复核说明

交付时复查产物是否仍在输出目录中，阻止重复登记、链接替换及文件被目录替换后误报成功。

生成任何图片前，先检查所有底图、结果编号和轮次，防止不同轮次覆盖同一文件。像素区域取整后仍须有面积且位于画布内。

第一轮默认使用指定的起始版本，后续沿用上一轮结果。若需另开分支，使用 mode=independent 并注明底图编号。各分支按其实际父版本计算差异，版本链列出使用过的底图和校验值。

颜色容差 tolerance 是 RGB 欧氏距离。省略时默认 36，设为 0 时只修改完全匹配色。负数、非有限值与布尔值将被拒绝。

保护区可以是单个矩形、矩形列表、一个带 region 的对象或名称到矩形的映射。遇到缺坐标、布尔值、非数值或格式不明的区域时停止修改，防止漏保护。
