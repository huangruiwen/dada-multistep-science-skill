# 最小调用示例（标注：示例，非正式案例结果）

> ⚠️ 本示例中的输入与数字均为**演示构造**，仅用于说明接口与完整流程，
> **不是任何正式测试案例的结果，也不是预制答案**。正式运行时请读取
> 平台提供的 `/input/case.json`、`task.md` 与真实数据。

## 场景

一份实验记录 `experiment.csv`：`sample_id, group, dose, response`。
需求：比较 treatment 与 control 两组的 `response` 是否有差异，并给出可
复核的结果。

## 步骤

### 0. 理解契约（读 case.json）

假设 `case.json` 含：
```json
{"case_id": "demo", "task": "...", "output_contract": {"fields": ["method", "mean_difference", "p_value", "cleaned_n"]}}
```
据此写 `options.json`：
```json
{"group_comparisons": [{"group": "group", "value": "response"}]}
```
`rules.json`：
```json
{"missing": {"float": "mean", "categorical": "mode"}, "duplicates": "drop_exact", "outliers": "keep_with_flag"}
```

### 1–4. 执行流水线

```bash
S=/path/to/skill/scripts; W=./demo_output; mkdir -p "$W/charts"
python $S/analyze.py ingest   --input experiment.csv --out $W/ingest.json
python $S/analyze.py profile  --in $W/ingest.json --out $W/profile.json
python $S/analyze.py clean    --in $W/ingest.json --rules rules.json --out $W/clean.json
python $S/analyze.py analyze  --in $W/clean.json --options options.json --out $W/analysis.json
python $S/make_plots.py --clean $W/clean.json --analysis $W/analysis.json --outdir $W/charts
python $S/analyze.py validate --in $W/analysis.json --profile $W/profile.json --out $W/validation.json
```

### 5. 字段映射并构建结果

写 `fieldmap.json`（路径相对 artifacts）：
```json
{"field_map": {
  "method":           "analysis.results.group_comparisons.0.test.method",
  "mean_difference":  "analysis.results.group_comparisons.0.test.mean_difference",
  "p_value":          "analysis.results.group_comparisons.0.test.p_value",
  "cleaned_n":        "clean.rows_after"
}}
```
```bash
python $S/analyze.py build --case case.json --dir $W --map fieldmap.json --out $W/result.json
```

### 6. 示意输出（**示例数字，非正式结果**）

`result.json` 关键字段形态：
```json
{
  "case_id": "demo",
  "method": "Welch two-sample t-test (unequal variances)",
  "mean_difference": 3.21,
  "p_value": 0.0042,
  "cleaned_n": 58,
  "status": "ok",
  "field_provenance": {
    "p_value": {"path": "analysis.results.group_comparisons.0.test.p_value", "resolved": true}
  },
  "uncertainty": [],
  "output_contract": {"declared_fields": ["method","mean_difference","p_value","cleaned_n"], "unresolved_fields": []}
}
```
`charts/` 下生成 `box_response_by_group.svg` 等，每个都带选图理由清单。

## 接口要点

- 所有脚本为独立 CLI，输入/输出均为 JSON 文件路径，便于编排与复核。
- 不改变原始数据；每步输出都可读、可 diff、可回归测试。
- 无法解析的契约字段会被置 null 并列入 `uncertainty`，不猜测数值。
