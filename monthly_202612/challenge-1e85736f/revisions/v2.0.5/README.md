# README

`challenge-1e85736f`（最新文献发现与追踪）的 Skill 包。只交方法、脚本与合成夹具；
增量清单、快照与 `result.json` 必须由运行时对实际本地库与真实快照执行生成。

入口：`scripts/increment_audit.py`（配置与记录由执行者按 `SKILL.md` 准备）；
落盘与自检用 `scripts/kernel.py emit/check`。

## 复用

本轮沿用包内既有脚本，不改写窗口判定逻辑：

- `scripts/increment_audit.py`：单窗增量判定主入口，产出增量/补抓/抑制/提醒/报告/下一窗快照/配置回执。
- `scripts/window_io.py`：日期解析（保留年/月/日粒度）、记录归一、去重键与版本链聚类。
- `scripts/window_rules.py`：新增/版本更新/更正撤稿/补抓/抑制的判定策略（纯函数）。
- `scripts/kernel.py`：契约（init）、语料索引（index）、引文核验（verify）、草稿落盘（emit）、自检（check）。
- `scripts/quote_check.py`：引文逐字核验。
- `references/tracking-protocol.md`、`references/output-contract.md`：配置字段与输出契约。

## 新写

- `examples/fixture/`：**合成**订阅配置 + 上一窗快照 + 7 行记录（含同 DOI 重复、延迟入库、
  无日期、跑题、已在基线中的版本更新、撤稿各一条）。
- `examples/selftest.py`：真实调用 `increment_audit.py`，再用 `kernel.py emit/check` 落盘核对；
  1 正例 + 2 负例共 30 项断言，正例写三件套证据文件。
- `eval/rubric.json` + `eval/metrics.py`：13 项独立复算（计数闭合、why_new 完整、快照推进、
  无日期键不推进、提醒优先级）。
- `references/blocked-reasons.md`：异常/退出信号 → 拒绝码映射。
- `scripts/pack.py`、`templates/checklist.json`：打包核对与 14 项自检。

## 未验证

1. **真实导出字段名未覆盖**：夹具用 `published` / `first_indexed` / `type`；
   组织方若用 `issued` / `created` / `update_to`，只走别名分支，未在真实数据上验证。
2. **`result.json` 字段未与官方对齐**：按 `output_contract` 回填，官方样例缺失。
3. **未在平台 3 个固定案例上运行**：只跑合成夹具。
4. **时区换算未实现**：按日期字符串的年月日比较，跨时区边界条目未验证。
5. **版本链只按标题+首作者合并**：预印本→正式版→修订的多级链路未用真实数据验证。
6. **多源并发/限流/重试未实现**：不联网，失败重试路径不存在。
7. **定时调度未实现**：`config_effective.json` 只是给调度器的配置，不代表已部署。

## v2.0.5 复核说明

先核实 --snapshot 指向上一窗已保存的文件。若给出的文件不存在，程序停止，避免把全部文献误报为首次发现。未来或缺日期的更新保留已有版本签名，待日期可用再判断。相同标题按各自的摘要筛选。题名和首作者相同但强编号不同的论文不再仅按题名归并。跨库的版本关系仍需人工确认。
