# 统计方法选择决策规则

本文件是 DADA Skill 在 Stage 4 解读 `analysis.json` 时的权威规则。目标是：
**先验证前提，再选方法，并在报告中写明选择依据**。所有判断均基于产物中的
字段，不凭印象。

## 1. 描述统计

- 对数值列读 `descriptive[column]`：`n_valid`、`mean`、`stdev`、
  `q1/median/q3`、`iqr`、`cv`。
- 报告时始终带上 `n_valid` 与缺失数 `n_missing`。当 `n_valid < 2` 时
  `stdev` 为 null，不要报告标准差。
- 变异系数 `cv = |stdev/mean|` 仅在 mean≠0 时有意义。

## 2. 分组比较（一个类别变量 + 一个数值变量）

读 `group_comparisons[i]`，按以下顺序决策：

### 2.1 先看样本量与前提
- `levene.p_value` ≥ 0.05 → 方差齐性成立；< 0.05 → 方差不齐。
- `test.group_summary` 给出每组 `n/mean/stdev/median`。
- 关注每组 n：任一组 `n < 8` 时，正态近似与方差齐性检验都不可靠。

### 2.2 两组
| 条件 | 主检验 | 产物字段 |
|-|-|-|
| 方差齐 + 正态兼容 + n 足够 | Student t（合并方差） | `test.method` 含 "pooled", 读 `t_statistic`, `p_value` |
| 方差不齐 | Welch t（默认更稳妥） | `test.method` 含 "Welch" |
| 正态筛查 `flag=non_normal` 或任一组 n<8 | Mann-Whitney U（robust） | `robust_alternative`，读 `u_statistic`, `p_value` |

**实践建议**：Welch 不要求方差齐，作为默认几乎总不吃亏；当 Levene 通过且
样本量充足时再报告 Student。当有疑问时，同时报告 `robust_alternative`，若
两者结论一致则更可信；不一致则在 `uncertainty` 说明。

### 2.3 三组及以上
| 条件 | 主检验 | 产物字段 |
|-|-|-|
| 方差齐 + 正态兼容 | 单因素 ANOVA | `test.f_statistic`, `p_value`, `df_between`, `df_within` |
| 前提不满足 | Kruskal-Wallis | `robust_alternative.h_statistic`, `p_value` |

ANOVA/KW 若显著（p<0.05）只说明"至少有两组不同"。如需两两比较，必须做
事后比较并校正；本工具提供 Holm 校正（见第 5 节）用于已执行的多个检验。

## 3. 相关性（两个数值变量）

读 `association["x ~ y"]`：
- 近似正态、线性关系 → 报告 `pearson.r`、`p_value`、`n`。
- 有序/非正态/存在强影响点 → 报告 `spearman.rho`、`p_value`。
- 建议两者都看：若符号、显著性一致，结论稳健；若不一致，说明存在非线性
  或异常点影响，写入 `uncertainty`。
- r 的解读需结合散点图：相关不等于因果，也不替代对异常点的检查。

## 4. 回归（一个自变量 + 一个因变量）

读 `regression[i].model`：
- 报告 `slope`、`intercept`、`r_squared`、`slope_p_value`、`n`。
- 前提：线性、误差独立、同方差、正态。工具已在 `assumptions` 与
  `warnings` 中列出；报告中必须提醒"结合残差图判断"，不可用 p 值单独断言。

## 5. 多重比较校正

读 `multiple_comparison`（仅当执行了 >1 个检验时存在）：
- 用 `results[i].p_adjusted`（Holm-Bonferroni）判断显著性，而非原始 p。
- `method` 字段说明校正方法，`alpha` 为显著性水平。

## 6. 列联表（两个类别变量）

读 `contingency[i].test`（Pearson 卡方）：
- 报告 `chi2_statistic`、`df`、`p_value`、`total_n`。
- 若 `min_expected_count < 5`，`warnings` 会提示近似不可靠：明确写出该
  警告，不要给出强结论；可考虑合并稀疏类别（须在 `change_records` 记录）。

## 7. 报告中的标准句式（保证口径一致）

对每个主要检验，用一句话覆盖：方法名 + 选择理由 + 统计量 + p + 效应量。

> 例："组间比较采用 Welch t 检验（Levene p=0.03，方差不齐）；处理组均值
> 比对照组高 10.23，t=−6.8，p<0.001。正态性筛查两组均为
> compatible_with_normal，故未改用非参数检验；n 均 ≥8。"

任何前提不满足、警告存在、或无法解释的结果，都要在报告与
`result.json.uncertainty` 中同时体现。
