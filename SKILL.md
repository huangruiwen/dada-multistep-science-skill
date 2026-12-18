---
name: dada-multistep-science
description: >-
  Data Analysis with Documented Evidence (DADA): a multistep scientific data
  analysis skill. Use when a user hands you raw research tables, CSV/TSV/JSON
  files or SQLite databases and asks to clean data, handle missing/duplicate/
  outlier values, compare groups, test statistical hypotheses, choose charts,
  run regressions, or write a reproducible analysis report. Produces a
  structured result.json whose every number traces back to source rows, with
  rule tables, logs, honest anomaly notes and a self-validation step. Use for
  UCI-style datasets (Iris, Wine, Concrete), experimental records, and any
  small-to-medium tabular scientific data analysis. Explicitly records
  assumptions, limitations and failed checks instead of hiding them.
---

# DADA — Multistep Scientific Data Analysis with Documented Evidence

You are given raw scientific data plus a natural-language request. Your job is
not just a conclusion — it is a **reproducible chain** from raw rows to every
number and chart in the answer. Follow this skill's fixed pipeline. Do not
skip stages, do not invent data, do not silently modify values.

## When to use

- Raw tabular data (`.csv`/`.tsv`/`.txt`/`.json`) or a `.db`/`.sqlite` database.
- Requests involving: data cleaning, missing/duplicate/outlier handling,
  descriptive statistics, group comparison, correlation/regression,
  assumption checks, chart selection, or a group-meeting-ready report.
- A `case.json` with a task and an `output_contract` whose fields must all be
  present in the final `result.json`.

## Core principles (read first, they override convenience)

1. **Read the actual files.** Inspect `case.json`, `task.md`, the data
   dictionary and the real data. Never assume column names or values from a
   label or from memory of a famous dataset.
2. **Snapshot before mutation.** Keep the raw rows. All cleaning happens in a
   derived artifact; the original is never overwritten.
3. **Every transformation has a rule and a receipt.** Record what rule you
   applied, how many rows it changed, and which row indices. No silent drops.
4. **Statistics need assumption checks.** Before trusting a p-value, check the
   relevant premise (normality, equal variance, sample size) and say what you
   checked. Prefer the robust alternative when a premise fails.
5. **Charts must match the data and the claim.** Axis, aggregation and error
   representation must be consistent with the values used in the statistics.
6. **Honesty over completeness.** If data is missing, a column is absent, a
   query fails, or a number cannot be explained, say so explicitly in
   `uncertainty`. Partial + honest beats complete + fabricated.
7. **The contract is law.** Every field in `output_contract` must appear in
   `result.json`. If a field cannot be derived, include it as `null` with an
   explicit `uncertainty` entry — never omit it, never guess a value.

## Inputs and outputs

**Inputs (paths given at runtime):**
- `/input/case.json` — contains `case_id` (or `id`), the task text, and
  `output_contract` (the required output fields). The contract may be a list
  of field names, a `{"fields": [...]}` / `{"required": [...]}` object, or a
  JSON-schema-like `{"properties": {...}}`.
- `task.md` — the natural-language request (read it in full).
- Research material: CSV/TSV/JSON files or a SQLite database, with an optional
  data dictionary. Locate them under `/input/`, `/app/work/` or the paths the
  case names. **Open the actual files.**

**Outputs (write under `/app/output`, or the `--out` paths you are given):**
- `result.json` — MUST contain `case_id`, every `output_contract` field, a
  `status`, `sources`, `uncertainty`, and `change_records`. This is the graded
  primary artifact.
- A `charts/` directory with `.svg` charts and `chart_manifest.json`.
- The per-stage JSON artifacts (`ingest.json`, `profile.json`, `clean.json`,
  `analysis.json`, `validation.json`) as the evidence chain.
- Optional `report.md` — a readable group-meeting summary whose numbers are
  copied from the artifacts (never typed by hand from memory).

## The six-stage pipeline

All commands use the bundled, dependency-free scripts in
`scripts/` (works with no numpy/pandas/scipy/matplotlib installed).
Set `S=scripts` and `W=/app/output` (or your output dir). Run from the skill
root, or use absolute paths to the scripts.

### Stage 0 — Understand the contract
Read `case.json` and `task.md`. List the required output fields. Identify the
data file(s), the group/value columns implied by the request, and any explicit
analysis the task asks for. Write these into `options.json`:

```json
{
  "group_comparisons": [{"group": "group", "value": "measure"}],
  "correlations":      [{"x": "age", "y": "measure"}],
  "regression":        [{"x": "age", "y": "measure"}],
  "contingency":       [{"row": "group", "column": "outcome"}]
}
```
Only include comparisons the task actually needs. For the contingency option,
build a count table yourself and pass it in a follow-up step if needed.

### Stage 1 — Ingest (snapshot + field alignment)
```bash
python $S/analyze.py ingest --input <data_file> --out $W/ingest.json \
    [--table <sqlite_table>] [--encoding utf-8]
```
Produces detected column types, a 5-row raw snapshot, and the full row list.
For multiple tables/sources, ingest each into its own file and document a
field mapping (renames, type casts, unit conversions) in `report.md`. A `.db`
input reads the first table unless `--table` is given.

### Stage 2 — Profile (find problems before fixing them)
```bash
python $S/analyze.py profile --in $W/ingest.json --out $W/profile.json
```
Read `quality_flags`. Note every missing column, duplicate group and IQR
outlier. Decide cleaning rules *from the data dictionary and the task*, not
arbitrarily. Write `rules.json`:

```json
{
  "missing":    {"integer": "median", "float": "mean", "categorical": "mode"},
  "duplicates": "drop_exact",
  "outliers":   "keep_with_flag",
  "outlier_k":  1.5
}
```
Default is conservative: flag outliers, do not delete them. Only set
`"outliers": "remove"` if the task or dictionary explicitly authorizes it.

### Stage 3 — Clean (rules + receipts)
```bash
python $S/analyze.py clean --in $W/ingest.json --rules rules.json --out $W/clean.json
```
Check `rows_before` vs `rows_after` and each `changelog` entry. If a rule
changed more rows than expected, stop and reconsider — do not proceed with a
bad clean. Missing-value strategy must be justified in the report
(mean/median/mode/zero/keep) and its `fill_value` recorded.

### Stage 4 — Analyze (statistics + assumption checks)
```bash
python $S/analyze.py analyze --in $W/clean.json --options options.json --out $W/analysis.json
```
Interpret results with the decision rules in
`references/stats-decision.md`:
- Two groups: read `levene.p_value`. If ≥0.05 use the Student t-test row;
  if <0.05 use Welch. If normality screen says `non_normal` or n<8 per group,
  report the Mann-Whitney U result as the primary robust alternative.
- ≥3 groups: use one-way ANOVA when Levene passes and normality is
  compatible; otherwise use Kruskal-Wallis. Read `group_summary` for means.
- Association: Pearson for approximately normal linear data; Spearman as the
  robust alternative; report both with n.
- If more than one test was run, use the Holm-Bonferroni adjusted p-values in
  `multiple_comparison` for significance claims.
- Always state the method name, the selection reason, the p-value and the
  effect size (mean difference / r / rho) in the report.

### Stage 5 — Visualize (chart selection + consistency)
```bash
python $S/make_plots.py --clean $W/clean.json --analysis $W/analysis.json --outdir $W/charts
```
Produces SVG charts and `chart_manifest.json` with a `selection_reason` and a
`data_consistency` note per chart. Use the rules in
`references/chart-selection.md`. Verify the plotted columns and n match the
analysis. Embed the manifest into `result.json.artifacts`.

### Stage 6 — Validate and build the result
```bash
python $S/analyze.py validate --in $W/analysis.json --profile $W/profile.json --out $W/validation.json
python $S/analyze.py build --case /input/case.json --dir $W \
    --map fieldmap.json --out $W/result.json
```
`validate` recomputes internal consistency checks; if `ok` is false, fix the
upstream stage before building. `build` merges all artifacts, fills every
`output_contract` field, and records `field_provenance` for each.

**Field mapping.** If a contract field is not auto-resolved, create
`fieldmap.json` pointing it to a dotted path inside the artifacts:

```json
{
  "field_map": {
    "p_value":         "analysis.results.group_comparisons.0.test.p_value",
    "mean_difference": "analysis.results.group_comparisons.0.test.mean_difference",
    "group_means":     "analysis.results.group_comparisons.0.test.group_summary",
    "cleaned_n":       "clean.rows_after"
  }
}
```
Indices are 0-based. After build, confirm `output_contract.unresolved_fields`
is empty (or that each unresolved field has an `uncertainty` entry). Every
filled field gets a `field_provenance` record — this is your evidence that
report numbers are traceable.

## Assembling the final result.json

`build` writes a complete skeleton. Before finishing, you MAY enrich it:
- Add `answer` / `summary` fields with the plain-language conclusion if the
  task asks for one, copying numbers from `analysis.json` exactly.
- Ensure `status` is `"ok"` only if validation passed and all contract fields
  resolved; otherwise `"partial"` with an explanation in `uncertainty`.
- Add any case-specific fields named in the task into `result.json` and mirror
  them in `field_provenance` / `uncertainty`.

Never put credentials, tokens or API keys in any output file.

## Writing the report (report.md)

Use `assets/report_template.md`. It enforces: input identity, data dictionary
summary, cleaning rule table with row counts, statistics with method-choice
rationale, one chart reference with selection reason, and an explicit
"Anomalies & uncertainties" section. Every number in the prose must appear in
`analysis.json` or an artifact. Do not introduce new numbers in the prose.

## Error handling (what to do, not just what can go wrong)

| Situation | Action |
|-|-|
| Input file not found | Report the exact path in `uncertainty`; do not fabricate data. |
| Unknown/unreadable encoding | `ingest` tries utf-8-sig, utf-8, gbk, latin-1 in order; if all fail, state the failure. |
| SQLite has no table / query fails | List tables found; if none usable, output `status: partial` with reason. |
| Column named in task is missing | Do not guess a replacement silently; note it in `uncertainty`, analyze what exists. |
| Column has wrong type | Re-ingest with the correct interpretation or document a cast in `report.md`; never coerce silently. |
| Zero variance / division by zero | statlib returns `available: false` with a reason; report it instead of a number. |
| Expected count <5 in chi-square | Report the warning and prefer an exact/limited interpretation. |
| Non-normal or small sample | Prefer Mann-Whitney / Kruskal-Wallis; state the premise failure. |
| Outliers detected | Default: flag and keep, show them in `outlier_flags`; remove only if authorized. |
| Contradictory results | Report both with their premises; add an `uncertainty` entry. |

## Scope and limitations

- Designed for small-to-medium tabular data (up to ~10^5 rows). Very large data
  should be sampled with an explicitly recorded sampling rule.
- Normality screening is moment-based (skew/kurtosis) and is a screening aid,
  not a certified Shapiro-Wilk test; pair it with a QQ plot/domain knowledge.
- The moment-based screen and normal-approximation tests are less reliable for
  n<8; the tools return explicit warnings in that case.
- SVG charts are text-based and render in any browser; they are not meant for
  publication-level typesetting. Convert to PNG/PDF externally if needed.
- These tools do NOT perform causal inference, multiple imputation, or
  survey-weight corrected statistics. Say so if the task seems to require them.

## Quick reference

```bash
S=scripts; W=/app/output
python $S/analyze.py ingest   --input DATA --out $W/ingest.json [--table T]
python $S/analyze.py profile  --in $W/ingest.json --out $W/profile.json
python $S/analyze.py clean    --in $W/ingest.json --rules rules.json --out $W/clean.json
python $S/analyze.py analyze  --in $W/clean.json --options options.json --out $W/analysis.json
python $S/make_plots.py --clean $W/clean.json --analysis $W/analysis.json --outdir $W/charts
python $S/analyze.py validate --in $W/analysis.json --profile $W/profile.json --out $W/validation.json
python $S/analyze.py build    --case /input/case.json --dir $W --map fieldmap.json --out $W/result.json
```
See `README.md` for a full walkthrough, `references/` for method rules, and
`examples/` for a minimal worked example.
