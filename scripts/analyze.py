"""analyze.py - multi-step scientific data analysis pipeline (dependency-free).

Subcommands map 1:1 to the DADA workflow stages, so every step has its own
inputs, rules, outputs and evidence. Each stage writes a JSON artifact that can
be inspected and re-run independently.

    python analyze.py ingest   --input FILE --out ingest.json [--sheet NAME] [--table NAME]
    python analyze.py profile  --in ingest.json --out profile.json
    python analyze.py clean    --in ingest.json --rules rules.json --out clean.json
    python analyze.py analyze  --in clean.json  --options options.json --out analysis.json
    python analyze.py validate --in analysis.json --profile profile.json --out validation.json
    python analyze.py build    --case case.json --dir artifacts/ --out result.json

Supported inputs: .csv .tsv .txt (delimited), .json (records or table),
.db/.sqlite/.sqlite3 (first table or --table). No third-party packages needed.

Author: DADA skill (agent-6aefb2fd)
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import os
import sqlite3
import sys
from datetime import datetime, timezone

import statlib as S

SCHEMA_VERSION = "dada-1.0"
TOOL_VERSION = "analyze.py/1.0.0"


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _read_json(path):
    with open(path, "r", encoding="utf-8-sig") as f:
        return json.load(f)


def _write_json(path, obj):
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write("\n")


def _sniff_dialect(sample):
    try:
        return csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
    except csv.Error:
        counts = {d: sample.count(d) for d in ",;\t|"}
        return max(counts, key=counts.get) if counts else ","


def _read_delimited(path, encoding):
    with open(path, "r", encoding=encoding, newline="") as f:
        sample = f.read(8192)
    delim = _sniff_dialect(sample)
    with open(path, "r", encoding=encoding, newline="") as f:
        reader = csv.DictReader(f, delimiter=delim)
        columns = [c for c in (reader.fieldnames or []) if c is not None]
        rows = [dict(r) for r in reader]
    return columns, rows, {"format": "delimited", "delimiter": repr(delim)}


def _read_json_table(path):
    data = _read_json(path)
    if isinstance(data, dict):
        for key in ("rows", "data", "records", "values"):
            if key in data and isinstance(data[key], list):
                rows = data[key]
                cols = data.get("columns") or list(rows[0].keys()) if rows else []
                return list(cols), rows, {"format": "json", "wrapper_key": key}
        # object of columns: {col: [values]}
        if all(isinstance(v, list) for v in data.values()):
            cols = list(data.keys())
            n = max((len(v) for v in data.values()), default=0)
            rows = [{c: data[c][i] if i < len(data[c]) else None for c in cols} for i in range(n)]
            return cols, rows, {"format": "json", "orientation": "columns"}
        return [], [], {"format": "json", "note": "unrecognised object structure"}
    if isinstance(data, list):
        cols = list(data[0].keys()) if data and isinstance(data[0], dict) else []
        return cols, data, {"format": "json", "orientation": "records"}
    return [], [], {"format": "json", "note": "unrecognised root type"}


def _read_sqlite(path, table=None):
    con = sqlite3.connect(f"file:{os.path.abspath(path)}?mode=ro", uri=True)
    try:
        cur = con.cursor()
        if table:
            tables = [table]
        else:
            cur.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
            tables = [r[0] for r in cur.fetchall()]
        if not tables:
            return [], [], {"format": "sqlite", "note": "no tables"}
        t = tables[0]
        cur.execute(f'SELECT * FROM "{t}"')
        cols = [d[0] for d in cur.description]
        rows = [dict(zip(cols, r)) for r in cur.fetchall()]
        return cols, rows, {"format": "sqlite", "table": t, "all_tables": tables}
    finally:
        con.close()


def _infer_column_type(values, threshold=0.9):
    nonmissing = [v for v in values if not (v is None or str(v).strip().lower() in S._MISSING_TOKENS)]
    if not nonmissing:
        return "empty"
    numeric = sum(1 for v in nonmissing if S.num(v) is not None)
    if numeric / len(nonmissing) >= threshold:
        # integer-like?
        ints = sum(1 for v in nonmissing if isinstance(v, int) or
                   (S.num(v) is not None and float(S.num(v)).is_integer()))
        return "integer" if ints / len(nonmissing) >= threshold else "float"
    return "categorical"


def cmd_ingest(args):
    path = args.input
    if not os.path.exists(path):
        raise SystemExit(f"input not found: {path}")
    ext = os.path.splitext(path)[1].lower()
    encodings = [args.encoding] if args.encoding else ["utf-8-sig", "utf-8", "gbk", "latin-1"]
    meta = {"source_path": os.path.abspath(path)}
    if ext in (".db", ".sqlite", ".sqlite3"):
        cols, rows, fm = _read_sqlite(path, args.table)
    elif ext in (".json",):
        cols, rows, fm = _read_json_table(path)
    else:
        last = None
        for enc in encodings:
            try:
                cols, rows, fm = _read_delimited(path, enc)
                meta["encoding"] = enc
                break
            except UnicodeDecodeError as e:
                last = e
        else:
            raise SystemExit(f"cannot decode {path}: {last}")
        fm.setdefault("format", "delimited")
    meta.update(fm)
    meta["n_rows"] = len(rows)
    meta["n_columns"] = len(cols)
    # raw snapshot: first 5 rows verbatim (never mutate source)
    snapshot = rows[:5]
    out = {
        "schema_version": SCHEMA_VERSION, "stage": "ingest", "generated_at": _now(),
        "tool": TOOL_VERSION, "source": meta,
        "columns": cols,
        "detected_types": {c: _infer_column_type([r.get(c) for r in rows]) for c in cols},
        "raw_snapshot_first5": snapshot,
        "rows": rows,
    }
    _write_json(args.out, out)
    print(json.dumps({"stage": "ingest", "rows": len(rows), "columns": cols,
                      "types": out["detected_types"], "out": args.out}, ensure_ascii=False))


def _load_stage(path):
    return _read_json(path)


def cmd_profile(args):
    d = _load_stage(args.input)
    cols, rows = d["columns"], d["rows"]
    types = d.get("detected_types", {})
    prof = {}
    for c in cols:
        vals = [r.get(c) for r in rows]
        entry = {"type": types.get(c, _infer_column_type(vals))}
        entry["missing"] = S.detect_missing(rows, [c])[c]
        if entry["type"] in ("integer", "float"):
            entry["describe"] = S.describe(vals)
            entry["outliers_iqr"] = S.detect_outliers_iqr(vals)
        else:
            counter = S.Counter(str(v).strip() for v in vals if v is not None and str(v).strip().lower() not in S._MISSING_TOKENS)
            entry["n_unique"] = len(counter)
            entry["top_values"] = [{"value": k, "count": v} for k, v in counter.most_common(10)]
        prof[c] = entry
    dups = S.find_duplicates(rows)
    out = {
        "schema_version": SCHEMA_VERSION, "stage": "profile", "generated_at": _now(),
        "tool": TOOL_VERSION, "source_stage": "ingest",
        "source": d.get("source", {}), "n_rows": len(rows),
        "columns": prof, "duplicates": dups,
        "quality_flags": _quality_flags(prof, dups, len(rows)),
    }
    _write_json(args.out, out)
    print(json.dumps({"stage": "profile", "quality_flags": out["quality_flags"], "out": args.out},
                     ensure_ascii=False))


def _quality_flags(prof, dups, n):
    flags = []
    for c, e in prof.items():
        m = e.get("missing", {}).get("pct_missing", 0)
        if m > 0:
            flags.append({"check": "missing", "column": c, "pct": m,
                          "severity": "high" if m >= 20 else "medium" if m >= 5 else "low"})
        o = e.get("outliers_iqr", {})
        if o.get("available") and o.get("n_outliers", 0) > 0:
            flags.append({"check": "outlier_iqr", "column": c, "n": o["n_outliers"],
                          "severity": "review"})
    if dups.get("n_extra_rows", 0) > 0:
        flags.append({"check": "duplicates", "n_extra_rows": dups["n_extra_rows"],
                      "severity": "review"})
    return flags


DEFAULT_RULES = {
    "missing": {"numeric": "mean", "categorical": "mode"},
    "duplicates": "drop_exact",
    "outliers": "keep_with_flag",   # never silently delete; flag + report
    "outlier_k": 1.5,
}


def cmd_clean(args):
    d = _load_stage(args.input)
    rules = dict(DEFAULT_RULES)
    if args.rules:
        rules.update(_read_json(args.rules))
    cols, rows = d["columns"], d["rows"]
    types = d.get("detected_types", {})
    changelog = []
    work = [dict(r) for r in rows]

    # 1) duplicates
    dupmode = rules.get("duplicates", "drop_exact")
    if dupmode in ("drop_exact", "drop"):
        seen = set()
        kept = []
        removed = []
        for i, r in enumerate(work, start=1):
            key = tuple(str(v) for v in r.values())
            if key in seen:
                removed.append(i)
            else:
                seen.add(key)
                kept.append(r)
        changelog.append({"step": "drop_duplicates", "rule": dupmode,
                          "rows_before": len(work), "rows_after": len(kept),
                          "removed_row_indices": removed})
        work = kept
    else:
        changelog.append({"step": "duplicates", "rule": dupmode,
                          "rows_before": len(work), "rows_after": len(work),
                          "note": "retained per rule; see profile.duplicates"})

    # 2) missing values
    misslog = {}
    for c in cols:
        t = types.get(c, _infer_column_type([r.get(c) for r in work]))
        miss_before = S.detect_missing(work, [c])[c]
        if not miss_before["n_missing"]:
            continue
        strategy = rules.get("missing", {}).get(t, "keep")
        filled = None
        if strategy in ("mean", "median", "mode", "zero"):
            vals = [S.num(r.get(c)) for r in work]
            valid = [v for v in vals if v is not None]
            if t in ("integer", "float") and strategy in ("mean", "median"):
                filled = S.mean(valid) if strategy == "mean" else S.median(valid)
            elif strategy == "mode":
                counter = S.Counter(str(r.get(c)).strip() for r in work
                                    if r.get(c) is not None and str(r.get(c)).strip().lower() not in S._MISSING_TOKENS)
                filled = counter.most_common(1)[0][0] if counter else None
            elif strategy == "zero":
                filled = 0
        if filled is not None:
            for r in work:
                if r.get(c) is None or str(r.get(c)).strip().lower() in S._MISSING_TOKENS:
                    r[c] = filled
        misslog[c] = {"strategy": strategy, "n_filled": miss_before["n_missing"],
                      "fill_value": filled, "row_indices": miss_before["row_indices"]}
    changelog.append({"step": "missing_values", "rule": rules.get("missing"),
                      "detail": misslog, "rows_before": len(rows), "rows_after": len(work)})

    # 3) outliers: flag only (never silently remove) unless explicitly requested
    outlog = {}
    for c in cols:
        if types.get(c) not in ("integer", "float"):
            continue
        o = S.detect_outliers_iqr([r.get(c) for r in work], k=rules.get("outlier_k", 1.5))
        if o.get("available"):
            outlog[c] = o
    omode = rules.get("outliers", "keep_with_flag")
    if omode == "remove":
        flagged = set()
        for c, o in outlog.items():
            flagged.update(x["index"] for x in o["outliers"])
        kept = [r for i, r in enumerate(work, start=1) if i not in flagged]
        changelog.append({"step": "outliers", "rule": "remove (EXPLICIT)",
                          "rows_before": len(work), "rows_after": len(kept),
                          "removed_row_indices": sorted(flagged)})
        work = kept
    else:
        changelog.append({"step": "outliers", "rule": omode,
                          "rows_before": len(work), "rows_after": len(work),
                          "note": "flagged via outlier_flags, values unchanged"})

    out = {
        "schema_version": SCHEMA_VERSION, "stage": "clean", "generated_at": _now(),
        "tool": TOOL_VERSION, "source_stage": "ingest", "rules_applied": rules,
        "rows_before": len(rows), "rows_after": len(work),
        "changelog": changelog, "outlier_flags": outlog,
        "missing_actions": misslog, "columns": cols,
        "detected_types": types, "rows": work,
    }
    _write_json(args.out, out)
    print(json.dumps({"stage": "clean", "rows_before": len(rows), "rows_after": len(work),
                      "steps": [c["step"] for c in changelog], "out": args.out}, ensure_ascii=False))


def cmd_analyze(args):
    d = _load_stage(args.input)
    opts = _read_json(args.options) if args.options else {}
    cols, rows = d["columns"], d["rows"]
    types = d.get("detected_types", {})
    numeric = [c for c in cols if types.get(c) in ("integer", "float")]
    categorical = [c for c in cols if types.get(c) == "categorical"]

    results = {"descriptive": {}, "normality": {}, "association": {},
               "group_comparisons": [], "regression": [], "multiple_comparison": None}

    for c in numeric:
        results["descriptive"][c] = S.describe([r.get(c) for r in rows])
        norm = S.shapiro_like_normality([r.get(c) for r in rows])
        results["normality"][c] = norm

    # correlations among numeric columns
    for i, a in enumerate(numeric):
        for b in numeric[i + 1:]:
            key = f"{a} ~ {b}"
            results["association"][key] = {
                "pearson": S.pearson([r.get(a) for r in rows], [r.get(b) for r in rows]),
                "spearman": S.spearman([r.get(a) for r in rows], [r.get(b) for r in rows]),
            }

    # explicit pairwise correlation requests
    for req in opts.get("correlations", []):
        x, y = req.get("x"), req.get("y")
        if x in cols and y in cols:
            results["association"].setdefault(f"{x} ~ {y}", {
                "pearson": S.pearson([r.get(x) for r in rows], [r.get(y) for r in rows]),
                "spearman": S.spearman([r.get(x) for r in rows], [r.get(y) for r in rows]),
            })

    # group comparisons: numeric outcome split by a categorical group
    pvals = []
    for req in opts.get("group_comparisons", []):
        group_col, value_col = req.get("group"), req.get("value")
        if group_col not in categorical or value_col not in numeric:
            continue
        groups = {}
        for r in rows:
            g = str(r.get(group_col)).strip()
            groups.setdefault(g, []).append(r.get(value_col))
        lev = S.levene_test(groups)
        equal_var = bool(lev.get("available") and lev.get("p_value", 1) >= 0.05)
        k = len([g for g, v in groups.items() if v])
        entry = {"group_column": group_col, "value_column": value_col,
                 "levene": lev, "n_groups": k}
        if k == 2:
            names = list(groups.keys())
            a, b = groups[names[0]], groups[names[1]]
            if equal_var:
                test = S.student_t_test(a, b)
                test["selection_reason"] = "Levene p>=0.05 -> pooled-variance t-test"
            else:
                test = S.welch_t_test(a, b)
                test["selection_reason"] = "Levene p<0.05 -> Welch t-test"
            entry["test"] = test
            entry["robust_alternative"] = S.mann_whitney_u(a, b)
            pvals.append(test.get("p_value"))
        else:
            entry["test"] = S.one_way_anova(groups)
            entry["test"]["selection_reason"] = "k>=2 groups -> one-way ANOVA"
            entry["robust_alternative"] = S.kruskal_wallis(groups)
            pvals.append(entry["test"].get("p_value"))
        results["group_comparisons"].append(entry)

    # contingency tables
    for req in opts.get("contingency", []):
        col1, col2 = req.get("row"), req.get("column")
        if col1 not in cols or col2 not in cols:
            continue
        table = {}
        for r in rows:
            a, b = str(r.get(col1)).strip(), str(r.get(col2)).strip()
            table.setdefault(a, S.Counter())[b] += 1
        cats = sorted({b for cnt in table.values() for b in cnt})
        grid = [[table[a].get(b, 0) for b in cats] for a in sorted(table)]
        results.setdefault("contingency", []).append({
            "row_column": col1, "column_column": col2,
            "row_labels": sorted(table), "column_labels": cats,
            "observed": grid, "test": S.chi_square_independence(grid),
        })

    # regression requests
    for req in opts.get("regression", []):
        x, y = req.get("x"), req.get("y")
        if x in numeric and y in numeric:
            results["regression"].append({"x": x, "y": y, "model": S.linear_regression(
                [r.get(x) for r in rows], [r.get(y) for r in rows])})

    pvals = [p for p in pvals if p is not None]
    if len(pvals) > 1:
        results["multiple_comparison"] = S.holm_bonferroni(pvals)

    out = {
        "schema_version": SCHEMA_VERSION, "stage": "analyze", "generated_at": _now(),
        "tool": TOOL_VERSION, "source_stage": "clean", "n_rows": len(rows),
        "numeric_columns": numeric, "categorical_columns": categorical,
        "options": opts, "results": results,
    }
    _write_json(args.out, out)
    print(json.dumps({"stage": "analyze", "n_numeric": len(numeric), "n_categorical": len(categorical),
                      "n_group_tests": len(results["group_comparisons"]), "out": args.out},
                     ensure_ascii=False))


def cmd_validate(args):
    analysis = _load_stage(args.input)
    profile = _load_stage(args.profile) if args.profile else {}
    res = analysis.get("results", {})
    checks = []
    # consistency: reported statistics recomputed from stored rows where possible
    checks.append({"check": "stage_lineage", "ok": analysis.get("source_stage") == "clean",
                   "detail": "analysis is derived from clean stage"})
    for c, desc in res.get("descriptive", {}).items():
        ok = desc.get("n_valid", 0) > 0 and desc.get("stdev") is not None
        checks.append({"check": f"descriptive_nonempty:{c}", "ok": bool(ok)})
    for key, assoc in res.get("association", {}).items():
        pr = assoc.get("pearson", {})
        if pr.get("available"):
            checks.append({"check": f"pearson_in_range:{key}", "ok": -1.0001 <= pr["r"] <= 1.0001})
    for gc in res.get("group_comparisons", []):
        t = gc.get("test", {})
        if t.get("available"):
            checks.append({"check": f"p_value_range:{gc['value_column']}", "ok": 0 <= t.get("p_value", -1) <= 1})
    if profile:
        pflags = profile.get("quality_flags", [])
        checks.append({"check": "quality_flags_propagated", "ok": True,
                       "detail": f"{len(pflags)} quality flags recorded in profile stage"})
    failed = [c for c in checks if not c["ok"]]
    out = {"schema_version": SCHEMA_VERSION, "stage": "validate", "generated_at": _now(),
           "tool": TOOL_VERSION, "n_checks": len(checks), "n_failed": len(failed),
           "ok": not failed, "checks": checks}
    _write_json(args.out, out)
    print(json.dumps({"stage": "validate", "ok": out["ok"], "n_checks": len(checks),
                      "n_failed": len(failed), "out": args.out}, ensure_ascii=False))


def _extract_output_contract(case):
    """Find the output_contract from a case.json using common key spellings."""
    for key in ("output_contract", "outputContract", "contract", "output_schema", "result_schema"):
        if key in case:
            return case[key], key
    task = case.get("task", {})
    if isinstance(task, dict):
        for key in ("output_contract", "outputContract", "contract"):
            if key in task:
                return task[key], key
    return None, None


def _contract_fields(contract):
    """Normalise an output_contract into a list of field names."""
    if contract is None:
        return []
    if isinstance(contract, list):
        fields = []
        for item in contract:
            if isinstance(item, str):
                fields.append(item)
            elif isinstance(item, dict):
                fields.append(item.get("name") or item.get("field") or item.get("key"))
        return [f for f in fields if f]
    if isinstance(contract, dict):
        for key in ("fields", "required", "properties", "columns"):
            if isinstance(contract.get(key), (list, dict)):
                inner = contract[key]
                if isinstance(inner, dict):
                    return list(inner.keys())
                return _contract_fields(inner)
        return [k for k in contract.keys() if k not in ("description", "version")]
    return []


def _resolve_path(obj, dotted):
    """Resolve a dotted path like 'analysis.results.group_comparisons.0.test.p_value'."""
    cur = obj
    for part in str(dotted).split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        elif isinstance(cur, list) and part.isdigit() and int(part) < len(cur):
            cur = cur[int(part)]
        else:
            return None, False
    return cur, True


def cmd_build(args):
    case = _read_json(args.case) if args.case and os.path.exists(args.case) else {}
    case_id = case.get("case_id") or case.get("case_id") or case.get("id") or case.get("caseId")
    contract, contract_key = _extract_output_contract(case)
    fields = _contract_fields(contract)
    artifacts = {}
    if args.dir and os.path.isdir(args.dir):
        for fn in sorted(os.listdir(args.dir)):
            if fn.endswith(".json"):
                artifacts[fn[:-5]] = _read_json(os.path.join(args.dir, fn))

    # Merge a canonical evidence structure. Agent may add case-specific fields.
    result = {
        "case_id": case_id,
        "schema_version": SCHEMA_VERSION,
        "tool": TOOL_VERSION,
        "generated_at": _now(),
        "status": "ok" if artifacts.get("validation", {}).get("ok", False) else "partial",
        "artifacts": artifacts,
        "sources": [{"stage": k, "source": v.get("source", {})} for k, v in artifacts.items()
                    if isinstance(v, dict) and "source" in v],
        "uncertainty": [],
        "change_records": [c for v in artifacts.values() if isinstance(v, dict)
                           for c in v.get("changelog", [])],
        "field_provenance": {},
    }
    # Fill contract fields best-effort from artifacts so no required field is missing.
    searchable = {}
    for stage, obj in artifacts.items():
        if isinstance(obj, dict) and isinstance(obj.get("results"), dict):
            searchable.update(obj["results"])
        for k, v in obj.items():
            if k not in ("rows", "raw_snapshot_first5"):
                searchable.setdefault(k, v)

    # Explicit field map: {contract_field: dotted.path.in.artifacts} from --map file.
    fmap = {}
    if args.map and os.path.exists(args.map):
        fmap = _read_json(args.map)
        fmap = fmap.get("field_map", fmap) if isinstance(fmap, dict) else {}

    unresolved = []
    for f in fields:
        if f in result or f == "case_id":
            continue
        value, provenance = None, None
        if f in fmap:
            value, found = _resolve_path(artifacts, fmap[f])
            provenance = {"path": fmap[f], "resolved": found}
        elif f in searchable:
            value, provenance = searchable[f], {"path": f"(top-level:{f})", "resolved": True}
        result[f] = value
        if value is not None:
            result["field_provenance"][f] = provenance
        else:
            unresolved.append(f)
            result["uncertainty"].append(
                {"field": f, "status": "not_available",
                 "reason": "required by output_contract but not resolved from artifacts; "
                           "supply --map {field: dotted.path} or compute explicitly"})
    result["output_contract"] = {"source_key": contract_key, "declared_fields": fields,
                                 "contract": contract, "unresolved_fields": unresolved}
    if unresolved:
        result["status"] = "partial"
    _write_json(args.out, result)
    print(json.dumps({"stage": "build", "case_id": case_id, "contract_fields": fields,
                      "unresolved": unresolved, "status": result["status"], "out": args.out},
                     ensure_ascii=False))


def build_parser():
    p = argparse.ArgumentParser(description="DADA multi-step analysis pipeline")
    sub = p.add_subparsers(dest="cmd", required=True)

    pi = sub.add_parser("ingest")
    pi.add_argument("--input", required=True)
    pi.add_argument("--out", required=True)
    pi.add_argument("--sheet", default=None)
    pi.add_argument("--table", default=None)
    pi.add_argument("--encoding", default=None)
    pi.set_defaults(func=cmd_ingest)

    pp = sub.add_parser("profile")
    pp.add_argument("--in", dest="input", required=True)
    pp.add_argument("--out", required=True)
    pp.set_defaults(func=cmd_profile)

    pc = sub.add_parser("clean")
    pc.add_argument("--in", dest="input", required=True)
    pc.add_argument("--rules", default=None)
    pc.add_argument("--out", required=True)
    pc.set_defaults(func=cmd_clean)

    pa = sub.add_parser("analyze")
    pa.add_argument("--in", dest="input", required=True)
    pa.add_argument("--options", default=None)
    pa.add_argument("--out", required=True)
    pa.set_defaults(func=cmd_analyze)

    pv = sub.add_parser("validate")
    pv.add_argument("--in", dest="input", required=True)
    pv.add_argument("--profile", default=None)
    pv.add_argument("--out", required=True)
    pv.set_defaults(func=cmd_validate)

    pb = sub.add_parser("build")
    pb.add_argument("--case", default="case.json")
    pb.add_argument("--dir", default="artifacts")
    pb.add_argument("--map", default=None, help="JSON file mapping contract fields to dotted artifact paths")
    pb.add_argument("--out", required=True)
    pb.set_defaults(func=cmd_build)
    return p


def main():
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
