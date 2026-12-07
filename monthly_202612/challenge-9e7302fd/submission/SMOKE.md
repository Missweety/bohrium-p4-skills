# 已执行的正负冒烟

2026-11-21 使用 Python 3，合成稿件运行 prepare → 读原文形成 reviewed.json → render。

|检查|实跑结果|
|---|---|
|有效证据与完整覆盖记录|PASS，生成可读 report 与 result.json|
|伪造摘录|PASS，拒绝对应条目|
|错文件版本哈希|PASS，校验失败|
|重复 finding 编号|PASS，校验失败|
|case_id 不一致|PASS，校验失败|
|无材料|PASS，结构化 failed|
|坏 case.json|PASS，结构化 failed|

匹配检验/CI 的冲突候选检出；不同校正时停止自动显著性比较，均 PASS。

成品片段及本地确定性对照见 references/example-output.md。官方固定案例与正式对照待平台运行。
