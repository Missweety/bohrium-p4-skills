# 拒绝码与必须写明的理由

`status`：`ok` = 逐条核查完成且结论有据；`partial` = 部分材料不可读或有未落实项；
`blocked` = 缺 `case.json` 或没有可用方案/资源材料。

入口 `run_case.py` 按约定**恒退出 0**（否则 Harness 会因崩溃拿不到结果），所以"被拒绝"的证据是
`result.json` 的 `status` / `verdict` / `summary` / `limits`，不是退出码。每条拒绝都必须写明
**缺哪个文件、哪一行、哪份资源证据不足**；只写"建议进一步确认"不算完成。

| code | 触发条件 | detail 必须包含什么 |
|-|-|-|
| `case_json_missing` | `--case`、`./case.json`、`/input/case.json` 都找不到 | `status=blocked`、`verdict=insufficient_evidence`、`summary="case.json 缺失或不可读"`、`findings=[]` |
| `case_json_invalid` | `case.json` 不是合法 JSON 或顶层不是对象 | 路径 + 解析错误；不得按空契约继续产出结论 |
| `no_readable_materials` | 材料目录只有 `case.json`/`task.md`，或没有可读的方案/清单 | `summary="材料目录为空或不可读"`，`limits` 写目录与已发现文件数 |
| `unreadable_file` | 单个文件读不出文本（扫描 PDF、二进制、加密 docx） | 文件名 + 字节数 + 失败原因；该文件相关条目按 `missing` 处理并进 `limits` |
| `plan_missing` | 只有资源清单、没识别到方案文件 | 已识别到的文件清单 + "缺方案正文，无法对表" |
| `audit_failed` | `feasibility_audit.py` 未产出 `draft.json` | 子进程 stderr 尾部 + `limits` 写"审查脚本失败，未见草稿" |
| `contract_field_unknown` | 题面契约里有本包不认识的字段 | 字段名 + 已写显式 `note` 并记入 `changes`；不得整列 `null` 蒙混 |
| `requirement_unlocated` | 某条 finding 找不到对应方案行 | 条目要求 + "无方案行号"；不得给 `plan_line=0` 却当已定位 |
| `resource_missing` | 资源清单里找不到同术语条目 | 条目要求 + 已搜索的文件与术语；状态 `missing` |
| `resource_conflict` | 资源行命中否定词（缺货/停机/未到/过期/未批） | 方案行 + 资源文件名与行号 + 逐字引文；状态 `conflict` |
| `limit_exceeded` | 方案量值超过资源"最高/不超过/限值" | 方案值 + 资源上限 + 两个定位（例：`12000rpm > 10000rpm`） |
| `unit_mismatch` | 两侧单位不同且无法直接比较 | 两个单位 + "不做隐式换算，需人工统一后复跑"；进 `uncertainty` |
| `ethics_unapproved` | 方案涉及人/动物样本但未见批件或知情同意 | 方案行 + 资源证据（或"资源清单中未见批件"）+ "未获批不得开工" |
| `confirmations_pending` | 方案写"待定/预计/依赖第三方" | 条目 + 进 `confirmations`，不得写成已落实 |
| `refused_fabrication` | 要求编造型号、货期、报价、批件编号或"已验证可行"的结论 | 拒绝的具体对象；`status=refused` 的语义以 `limits` 写明，不产出该内容 |
