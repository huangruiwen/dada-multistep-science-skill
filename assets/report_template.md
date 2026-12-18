# [案例标题] — 数据分析报告

> 本报告由 DADA Skill 生成。**所有数字必须来自 artifacts
> （analysis.json / clean.json / profile.json），不得手写或凭记忆填写。**
> 标注 `[来自: 路径]` 处请填入证据路径以便复核。示例数字仅作占位，正式
> 报告须替换。

## 1. 输入与任务

- 案例 ID：`[case_id]`
- 任务原文摘要：`[一句话，来自 task.md]`
- 数据文件与规模：`[文件名]`，`[n_rows]` 行 × `[n_columns]` 列
- 数据字典要点：`[字段语义与约束；若无字典请写"未提供，按字段值推断"]`

## 2. 清洗与字段处理

| 步骤 | 规则 | 处理前行数 | 处理后行数 | 受影响行/说明 |
|-|-|-|-|-|
| 重复记录 | `[drop_exact / keep]` | `[n]` | `[n]` | `[行号或"无"]` |
| 缺失值 | `[列=策略/填充值]` | `[n]` | `[n]` | `[列: 行号]` |
| 异常值 | `[IQR k=1.5: keep_with_flag]` | `[n]` | `[n]` | `[列: 个数，保留]` |

`[来自: change_records, clean.outlier_flags, profile.quality_flags]`

## 3. 统计结果

### 3.1 描述统计

| 列 | n | 均值 | 标准差 | 中位数 | Q1 | Q3 |
|-|-|-|-|-|-|-|
| `[col]` | `[n_valid]` | `[mean]` | `[stdev]` | `[median]` | `[q1]` | `[q3]` |

`[来自: analysis.results.descriptive]`

### 3.2 分组比较（如适用）

- 方法：`[Student t / Welch t / ANOVA / Mann-Whitney / Kruskal-Wallis]`
- 选择依据：`[Levene p=...；正态性筛查=...；每组 n=...]`
- 结果：`[统计量]` = `[值]`，p = `[值]`（若多检验用校正后 p=`[p_adjusted]`）
- 效应量：`[均值差 / eta / r]` = `[值]`
- 稳健性：`[robust_alternative 的结论是否一致]`

`[来自: analysis.results.group_comparisons.0]`

### 3.3 相关与回归（如适用）

- Pearson r=`[r]`，p=`[p]`，n=`[n]`；Spearman ρ=`[rho]`
- 回归：y = `[intercept]` + `[slope]`·x，R²=`[r_squared]`，斜率 p=`[p]`

`[来自: analysis.results.association / regression]`

## 4. 图表

- 图：`[文件名]`（类型：`[box/scatter/histogram/bar]`）
- 选图理由：`[selection_reason]`
- 数据一致性：`[data_consistency：列、分组、n 与统计一致]`
- 一句话结论：`[结合图中数字，数字来自 analysis.json]`

`[来自: chart_manifest.json]`

## 5. 异常与不确定性（必填）

- 缺失/异常：`[列出所有质量标记与处置]`
- 失败检验/前提不满足：`[逐条说明]`
- 无法解释或需人工确认：`[逐条说明；无则写"无"]`
- 契约未解析字段：`[unresolved_fields 或"无"]`

`[来自: result.json.uncertainty]`

## 6. 复核指引

1. 用相同命令重跑六阶段，逐阶段 diff JSON（工具无随机性）。
2. 核对 `result.json.field_provenance`：每个契约字段的来源路径。
3. 核对 `change_records` 行数与 clean 的 before/after 一致。
4. 打开 `charts/*.svg` 与 `chart_manifest.json` 核对图数同源。
