# #98203 v1.0.0 路演复测

输入全是合成资料。原创 Skill 的五个文件位于 skill/，与原提交包一致。demo/ 为路演新增独立夹具和复测结果。synthesis.json 是为演示准备的人工判定输入，脚本只负责验证与组稿。

## 复跑
在 ZIP 解压目录运行以下命令，Python 3.10+。示例只用纯文本，无第三方依赖。

```sh
mkdir -p work
python3 skill/scripts/synthesis.py prepare --input demo/corpus --protocol demo/protocol.json --records demo/records.json --out work/sources
python3 skill/scripts/synthesis.py assemble --sources work/sources/sources.json --work demo/synthesis.json --systematic --out work/normal
python3 skill/scripts/synthesis.py assemble --sources work/sources/sources.json --work demo/synthesis-negative.json --systematic --out work/negative
```

正常输出：5 条题录，1 条重复、1 条题录排除、3 条待取全文，其中 2 份纳入、1 份未取全文。flow.json 中 closed 为 true。validation.json 中 passed 为 true，并有未取全文提示。负例应读取 work/negative/validation.json，核对 passed=false 与引文错误。

## 完整 Task

只使用随包资料，不访问数据库。先冻结 protocol.json，再逐条判断题录和可得全文的去向。保留重复关系、依据条款与来源位置。缺全文时单列，摘要数字不得支持综述结论。对照两份纳入报告，解释语境差异与不能合并的原因。产出成稿、筛选计数、证据矩阵与校验结果。禁止推断独立研究数或一般科研结论。
