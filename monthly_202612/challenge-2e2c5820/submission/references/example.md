# 最小示例（合成材料，非正式案例结果）

## 输入

`case.json`

```json
{"case_id": "demo-001", "task": "评估该方案能否开工",
 "materials": ["plan.md", "equipment.csv", "materials.csv"],
 "output_contract": ["verdict", "summary", "findings", "conditions", "blockers", "risks", "confirmations"]}
```

`plan.md`

```markdown
## 3. 样品处理
使用高速离心机 4℃、12000 rpm 离心 10 min。
## 5. 伦理
采集 30 例患者外周血，签署知情同意。
```

`equipment.csv`

```csv
设备,最高转速,状态
高速离心机,10000 rpm,可用
```

`materials.csv`

```csv
品名,规格,库存
采血管,5 mL,0
```

## 调用

```bash
python scripts/run_case.py --case case.json --materials . --work work --out out
```

## 示意输出（节选，示例）

```json
{"case_id": "demo-001", "status": "ok", "verdict": "not_feasible",
 "summary": "结论：不可行。共核查 9 条，阻塞 3 条、待补 0 条。",
 "blockers": [
   {"category": "parameter", "requirement": "12000rpm 超过资源上限 10000rpm",
    "plan_file": "plan.md", "plan_line": 2,
    "resource_evidence": [{"source": "equipment.csv", "line": 2, "quote": "高速离心机,10000 rpm,可用"}]},
   {"category": "materials", "requirement": "采血管 库存 0", "plan_file": "plan.md", "plan_line": 2},
   {"category": "ethics", "requirement": "伦理审批/知情同意", "status": "missing",
    "action": "补充伦理批件编号与有效期，未获批不得开工"}]}
```

该输出仅用于说明接口与字段，不代表任何正式案例得分。
