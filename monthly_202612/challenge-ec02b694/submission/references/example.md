# 最小调用示例（合成示例，非正式案例）

> 下面全部为合成数据，只用于说明接口，不代表任何真实实验室、供应商报价或实测响应。

## 输入

`case.json`

```json
{"case_id": "demo-001", "task": "在预算内给出一组可执行的反应条件参数",
 "output_contract": ["recommended_parameters", "cost_estimate", "search_strategy"]}
```

`domains.csv`

```csv
参数,最小,最大,步进,单位
温度,20,60,2,℃
转速,2000,10000,500,rpm
```

`plans.md`

```
方案A：温度=80 ℃，转速=12000 rpm
方案B：温度=45 ℃，转速=6000 rpm
```

`price.md`

```
单价 120 元/次；每轮机时 1.5 h；预算 3000 元
```

## 调用

```bash
python scripts/run_case.py --case case.json --materials . --work work --out out
```

## 示意输出（节选）

```json
{"case_id":"demo-001","status":"ok",
 "recommendation":{"choice":"candidate_plan","plan_id":"B",
   "rationale":"方案A 的温度 80 ℃ 与转速 12000 rpm 均超上限；方案B 在域内且成本最低"},
 "parameter_plan":[{"parameter":"温度","suggested":45,"min":20,"max":60,"step":2,"unit":"℃","in_domain":true},
                   {"parameter":"转速","suggested":6000,"min":2000,"max":10000,"step":500,"unit":"rpm","in_domain":true}],
 "cost_model":{"estimated_cost_per_run":120,"estimated_total_hours":1.5,
   "arithmetic":["cost = runs(1) × unit_price(120) = 120","time = runs(1) × duration(1.5 h) = 1.5 h"]},
 "validation":{"checks":[{"check":"参数是否落在可行域","result":"PASS"},
                         {"check":"成本与时长复算","result":"PASS"}]}}
```

`parameter_plan.csv` 会列出每个参数的 `min/max/step/证据定位`，便于逐行回查。
