"""make_plots.py - rule-based chart generation from analysis artifacts.

Reads a clean-stage artifact (contains rows) and/or analysis-stage artifact,
then generates SVG charts with an explicit selection rationale for each chart.
Writes charts to --outdir and a manifest chart_manifest.json documenting why
each chart type was chosen (evidence for the chart-selection rubric).

    python make_plots.py --clean clean.json --analysis analysis.json --outdir charts/

Author: DADA skill (agent-6aefb2fd)
"""

from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone

import statlib as S
import plotlib as P


def _read_json(path):
    with open(path, "r", encoding="utf-8-sig") as f:
        return json.load(f)


def _write_text(path, text):
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def _write_json(path, obj):
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write("\n")


def main():
    ap = argparse.ArgumentParser(description="Generate charts with selection rationale")
    ap.add_argument("--clean", required=True, help="clean-stage JSON artifact")
    ap.add_argument("--analysis", default=None, help="analysis-stage JSON artifact (optional)")
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--max-charts", type=int, default=8)
    args = ap.parse_args()

    clean = _read_json(args.clean)
    analysis = _read_json(args.analysis) if args.analysis and os.path.exists(args.analysis) else {}
    rows, cols = clean["rows"], clean["columns"]
    types = clean.get("detected_types", {})
    numeric = [c for c in cols if types.get(c) in ("integer", "float")]
    categorical = [c for c in cols if types.get(c) == "categorical"]
    n = len(rows)
    manifest = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "n_rows": n, "numeric_columns": numeric, "categorical_columns": categorical,
        "charts": [],
    }
    made = 0

    # Rule 1: group comparison -> box plot (one per requested group/value pair)
    gc_reqs = (analysis.get("options", {}).get("group_comparisons", [])
               if analysis else [])
    for req in gc_reqs:
        if made >= args.max_charts:
            break
        gcol, vcol = req.get("group"), req.get("value")
        if gcol not in cols or vcol not in numeric:
            continue
        groups = {}
        for r in rows:
            groups.setdefault(str(r.get(gcol)).strip(), []).append(r.get(vcol))
        caption = f"source: group={gcol}, value={vcol}; n={n}; clean rule: duplicates removed, missing imputed, outliers flagged"
        svg = P.boxplot(groups, title=f"{vcol} by {gcol}", ylabel=vcol, caption=caption)
        fn = f"box_{vcol}_by_{gcol}".replace(" ", "_") + ".svg"
        _write_text(os.path.join(args.outdir, fn), svg)
        manifest["charts"].append({
            "file": fn, "type": "box_plot", "columns": [gcol, vcol],
            "selection_reason": "categorical grouping + numeric outcome -> box plot shows median, spread and outliers without hiding distribution",
            "data_consistency": "one box per observed group; y-axis uses same cleaned values as analysis stage",
        })
        made += 1

    # Rule 2: two numeric variables -> scatter with OLS line
    corr_reqs = (analysis.get("options", {}).get("correlations", [])
                 if analysis else [])
    seen = set()
    for req in corr_reqs:
        if made >= args.max_charts:
            break
        x, y = req.get("x"), req.get("y")
        if x not in numeric or y not in numeric:
            continue
        key = tuple(sorted([x, y]))
        if key in seen:
            continue
        seen.add(key)
        caption = f"source: x={x}, y={y}; n={n}; OLS line shown dashed; see analysis for r and p"
        svg = P.scatter([r.get(x) for r in rows], [r.get(y) for r in rows],
                        title=f"{y} vs {x}", xlabel=x, ylabel=y, caption=caption)
        fn = f"scatter_{y}_vs_{x}".replace(" ", "_") + ".svg"
        _write_text(os.path.join(args.outdir, fn), svg)
        manifest["charts"].append({
            "file": fn, "type": "scatter_plot", "columns": [x, y],
            "selection_reason": "two continuous variables -> scatter plot reveals shape/outliers; OLS line must be read together with regression diagnostics",
            "data_consistency": "points are the same paired cleaned values used by Pearson/Spearman",
        })
        made += 1

    # Rule 3: fallback distributions for numeric columns (if no charts yet or room remains)
    for c in numeric:
        if made >= args.max_charts:
            break
        caption = f"source: column={c}; n={n}; cleaned data"
        svg = P.histogram([r.get(c) for r in rows], title=f"Distribution of {c}",
                          xlabel=c, caption=caption)
        fn = f"hist_{c}".replace(" ", "_") + ".svg"
        _write_text(os.path.join(args.outdir, fn), svg)
        manifest["charts"].append({
            "file": fn, "type": "histogram", "columns": [c],
            "selection_reason": "single continuous variable -> histogram for distribution shape and modality",
            "data_consistency": "bins computed from the same cleaned column values",
        })
        made += 1

    # Rule 4: categorical frequency bar chart (if room remains)
    for c in categorical:
        if made >= args.max_charts:
            break
        counter = S.Counter(str(r.get(c)).strip() for r in rows
                            if r.get(c) is not None and str(r.get(c)).strip().lower() not in S._MISSING_TOKENS)
        if not counter:
            continue
        labels = [k for k, _ in counter.most_common(12)]
        vals = [counter[k] for k in labels]
        caption = f"source: column={c}; n={n}; value counts from cleaned data"
        svg = P.bar_chart(labels, vals, title=f"Frequency of {c}", xlabel=c,
                          caption=caption)
        fn = f"bar_{c}".replace(" ", "_") + ".svg"
        _write_text(os.path.join(args.outdir, fn), svg)
        manifest["charts"].append({
            "file": fn, "type": "bar_chart", "columns": [c],
            "selection_reason": "categorical variable -> bar chart for level frequencies (never pie for ordered comparison)",
            "data_consistency": "bar heights equal counts in cleaned column",
        })
        made += 1

    _write_json(os.path.join(args.outdir, "chart_manifest.json"), manifest)
    print(json.dumps({"charts": made, "outdir": args.outdir,
                      "files": [c["file"] for c in manifest["charts"]]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
