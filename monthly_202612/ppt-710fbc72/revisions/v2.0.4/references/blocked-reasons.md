# 拒绝码与必须写明的理由

`status` 取值：`ok` = 合规无硬错误且有导出件；`partial` = 有硬错误、缺依赖或有开放项；
`blocked` = 模板与内容都不可读；`refused` = 要求伪造模板信息或数据。

`fit` 在出现硬错误时**退出码非 0**（`run_case` 之外的独立步骤），合规报告写在
`compliance.json`；每条拒绝都必须写明**哪一页、哪个槽位、哪个阈值、差多少**。
只写"不合规"不算完成。

| code | 触发条件 | detail 必须包含什么 |
|-|-|-|
| `case_json_missing` | `--case`、`./case.json`、`/input/case.json` 都找不到 | 尝试过的路径；`contract.json` 写 `{"status":"blocked","missing":"case.json not found"}`，退 1 |
| `case_json_invalid` | `case.json` 不是合法 JSON 或顶层不是对象 | 文件路径 + 解析错误；不得按空契约继续产出 |
| `contract_unsupported` | `output_contract` 既不是 JSON Schema、也不是字段名数组/对象 | 实际形态（键名清单）+ 支持的三形态说明；退 2 |
| `invalid_contract_field` | 契约字段名里有空串或非字符串 | 第几个字段 + 实际值 |
| `template_unreadable` | 模板 pptx 损坏/加密/不是 zip，或 template.json 无法解析 | 文件名 + 字节数 + 失败原因；显式传入时停止生成，不静默换默认模板 |
| `template_missing` | `case.json` 指明模板但目录里找不到该文件 | 期望路径 + 目录实际清单；降级默认槽位并标 `template.source=default` |
| `spec_missing_or_invalid` | `deck_spec.json` 不存在或不是合法 JSON | 路径 + 解析错误；不得回退到默认页级内容 |
| `empty_spec` | 规格里一页都没有（`slides=[]`） | "规格没有任何页；空稿不能判合规"；`compliance.ok=false`、`errors≥1`、退 1 |
| `font_floor_violation` | 使用的版式里 title <28 / body <18 / caption <12 / footer <9 pt | 版式名 + 槽位 + 实际字号 + 下限（例：`版式 Title and Content 的 body 字号 14 < 18 pt`），级别 `error` |
| `contrast_low` | 正文/背景 <4.5，或强调色/背景 <3.0 | 实际对比度 + 阈值 + 参与计算的两个颜色值 |
| `whitespace_overflow` | 槽位覆盖率 >90% | 页号 + 覆盖率 + 上限；75%–90% 记 `warning` |
| `char_overflow` | 标题+主张+要点合计超过 380 字（或题面给定上限） | 页号 + 实际字数 + 上限，提示"拆页或精简，不得压字号" |
| `slot_missing` | 非标题页没有 title+body，或图表页没有 caption 槽位 | 页号 + 缺哪个槽位 + 建议换的版式名 |
| `slot_map_incomplete` | `slot_map` 条数 ≠ 页数 | 实际条数 + 页数 + 缺页号 |
| `pptx_dependency_missing` | 缺 `python-pptx`，只能用标准库兜底 | 缺哪个依赖 + 已降级的产物（文本版 pptx）+ "未继承母版"；`status=partial` |
| `render_unverified` | 没有 `soffice`/`lowriter`，或 PDF 未生成 | 说明未渲染、`exports` 只列真实存在的文件，不得声称已渲染 |
| `base_deck_layout_mismatch` | 起始稿复用页的实际版式与规格期望版式不一致 | 页号 + 实际版式 + 期望版式；`status=partial`，不得静默 |
| `image_missing` | `visual.path` 指向的文件不存在 | 页号 + 期望路径 + 匹配到的候选（若有）；不再按图号猜替代图 |
| `figure_ref_untraceable` | `visual.ref` 的图号在材料目录里找不到对应文件 | 页号 + ref 原文 + "按整词匹配未命中" |
| `no_evidence_on_page` | 非标题页没有任何 `evidence` | 页号 + 说明"建议补证据或合并到相邻页"，进 `uncertainty` |
| `refused_fabrication` | 要求补造模板颜色/字号/图号或原文没有的数据 | 说明拒绝的具体对象；`status=refused`，不产出该内容 |

降级顺序（不满足时逐级下沉）：换版式 → 拆页 → 精简文字 → 调模板；
**不允许**为通过检查而压字号、改单位、删证据。
