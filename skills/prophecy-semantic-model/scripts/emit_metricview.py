"""Render Databricks Metric Views from a compiled Ossie semantic model.

The Ossie model is the pivot format: Prophecy lineage compiles into it once, and
each consumer format is a rendering of it. This proves the portability claim --
the same compile feeds Databricks Genie natively AND anything that reads Ossie.

Metric View schema (v1.1): source / joins / fields / measures.
https://docs.databricks.com/aws/en/metric-views/create
"""

from __future__ import annotations

import argparse
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

MV_VERSION = "1.1"

# Ossie datatype -> is this a measurable quantity or a dimension?
NUMERIC = {"Integer", "Decimal", "Float"}
TEMPORAL = {"Date", "Time", "DateTime", "DateTimeTz"}

AGG_OF_COL = re.compile(r"^\s*(SUM|COUNT|AVG|MIN|MAX)\s*\(\s*(?:DISTINCT\s+)?([A-Za-z_][\w]*)\s*\)\s*$", re.I)


@dataclass
class Skipped:
    kind: str
    name: str
    reason: str


@dataclass
class Result:
    views: dict = field(default_factory=dict)
    skipped: list = field(default_factory=list)


def load_ossie(path: Path) -> dict:
    doc = yaml.safe_load(path.read_text())
    return doc["semantic_model"][0]


def ext(obj: dict, vendor: str) -> dict:
    for e in obj.get("custom_extensions") or []:
        if e.get("vendor_name") == vendor:
            try:
                return json.loads(e["data"])
            except json.JSONDecodeError:
                return {}
    return {}


def ansi(expr_obj: dict) -> str | None:
    for d in (expr_obj or {}).get("dialects", []):
        if d.get("dialect") == "ANSI_SQL":
            return d.get("expression")
    return None


def synonyms_of(obj: dict) -> list:
    ctx = obj.get("ai_context")
    if isinstance(ctx, dict):
        return list(ctx.get("synonyms") or [])
    return []


def humanise(name: str, fieldobj: dict, metricobj: dict | None) -> str:
    """A label, not a provenance note. Generated descriptions are for the comment."""
    for src in (fieldobj, metricobj or {}):
        d = (src.get("description") or "").strip()
        if d and not d.startswith("Derived from Prophecy"):
            return d.rstrip(".")
    return name.replace("_", " ").title()


def is_fact(ds: dict, relationships: list) -> bool:
    """A fact is a dataset that points AT other datasets -- it has foreign keys.

    A dimension is only ever pointed at. Deriving this from the relationship
    graph avoids a hand-maintained list of which tables are facts.
    """
    return any(r["from"] == ds["name"] for r in relationships)


def build_joins(ds_name: str, relationships: list, datasets: dict) -> tuple[list, dict]:
    """One join per outgoing relationship. Returns (joins, alias->dataset)."""
    joins, alias_map = [], {}
    for r in relationships:
        if r["from"] != ds_name:
            continue
        target = datasets.get(r["to"])
        if target is None:
            continue
        alias = r["to"].replace("stg_", "").replace("_mart", "") or r["to"]
        if alias in alias_map:
            alias = r["to"]
        # The left side MUST be qualified with the literal `source.` alias. Leaving it
        # bare is rejected as METRIC_VIEW_AMBIGUOUS_JOIN_CRITERIA whenever the join
        # columns share a name on both sides -- which is the common case.
        on = " AND ".join(
            f"source.{fc} = {alias}.{tc}" for fc, tc in zip(r["from_columns"], r["to_columns"]))
        joins.append({
            "name": alias,
            "source": target["source"],
            "on": on,
            "_prophecy": ext(r, "PROPHECY"),
        })
        alias_map[alias] = target
    return joins, alias_map


def build_fields(ds: dict, joins: list, alias_map: dict) -> list:
    """Dimensions: keys, strings, booleans, timestamps -- plus joined attributes."""
    out = []
    for f in ds.get("fields", []):
        dt = f.get("datatype")
        if dt in NUMERIC and not f["name"].endswith("_id"):
            continue  # numeric non-keys become measures, not fields
        entry = {"name": f["name"], "expr": ansi(f.get("expression")) or f["name"]}
        if f.get("description"):
            entry["display_name"] = f["description"].rstrip(".")[:60]
        if (syn := synonyms_of(f)):
            entry["synonyms"] = syn
        out.append(entry)

    for j in joins:
        target = alias_map[j["name"]]
        for f in target.get("fields", []):
            if f["name"].endswith("_id"):
                continue  # the key is already the join condition
            entry = {"name": f"{j['name']}_{f['name']}",
                     "expr": f"{j['name']}.{f['name']}"}
            if f.get("description"):
                entry["display_name"] = f["description"].rstrip(".")[:60]
            if (syn := synonyms_of(f)):
                entry["synonyms"] = syn
            out.append(entry)
    return out


def build_measures(ds: dict, metrics: list, joins: list, alias_map: dict,
                   derived: dict, result: Result) -> list:
    """Derive measures from the Ossie metrics that live at this dataset's grain.

    A Prophecy Aggregate at grain X produced a COLUMN on the X-grain table. The
    Metric View measure is the further aggregation of that column across rows --
    so SUM(order_cost), not the original SUM(supply_cost) that produced it.
    """
    pk = ds.get("primary_key") or []
    by_name = {m["name"]: m for m in metrics if (ext(m, "PROPHECY").get("grain") or []) == pk}
    out = []

    if len(pk) == 1:
        stem = ds["name"].replace("stg_", "").replace("_mart", "").replace("_pipeline", "")
        out.append({"name": f"{stem}_count", "expr": f"COUNT(DISTINCT {pk[0]})",
                    "display_name": f"Number of {stem.replace('_', ' ')}"})

    # Every numeric non-key column is measurable, whether it came from an Aggregate
    # gem or straight through from staging. Skipping the latter would silently drop
    # revenue, which is the column anyone actually asks about.
    names = {f["name"] for f in ds.get("fields", [])}
    for f in ds.get("fields", []):
        name, dt = f["name"], f.get("datatype")
        if name in pk or name.endswith("_id"):
            continue
        # The same money in two units invites the agent to pick the wrong one.
        # Where a _cents column shadows a dollar column, only the dollars survive.
        if name.endswith("_cents") and name[: -len("_cents")] in names:
            result.skipped.append(Skipped(
                "measure", f"{ds['name']}.{name}",
                f"duplicates '{name[:-len('_cents')]}' in a different unit; dollars kept"))
            continue
        if ext(f, "PROPHECY").get("additive") is False:
            result.skipped.append(Skipped(
                "measure", f"{ds['name']}.{name}",
                "declared non-additive; it is a position or rate, not a quantity to sum"))
            continue
        if dt in NUMERIC:
            expr = f"SUM({name})"
        elif dt in TEMPORAL and name in by_name:
            expr = f"MAX({name})"
        else:
            continue

        entry = {"name": name, "expr": expr,
                 "display_name": humanise(name, f, by_name.get(name))}
        syn = synonyms_of(f) or synonyms_of(by_name.get(name, {}))
        if syn:
            entry["synonyms"] = syn
        if dt in ("Float", "Decimal"):
            entry["format"] = {"type": "currency", "currency_code": "USD",
                               "decimal_places": {"type": "exact", "places": 2}}
        out.append(entry)

    # Aggregating a joined column is NOT derivable. Whether it fans out depends on
    # what the column means, not on the schema: SUM(products.product_price) at item
    # grain is correct ($637,444), while SUM(orders.subtotal) at the same grain is
    # 2.6x too large ($1,680,526) because the order total repeats per line item.
    # Both are numeric columns on the one-side of a many-to-one join. Only a human
    # can tell them apart, so crossing a join requires an explicit declaration.
    for j in joins:
        target = alias_map[j["name"]]
        for f in target.get("fields", []):
            if f.get("datatype") in NUMERIC and not f["name"].endswith(("_id", "_cents")):
                result.skipped.append(Skipped(
                    "measure", f"{ds['name']}.{j['name']}.{f['name']}",
                    "numeric column reached through a join; aggregating it may fan out. "
                    "Declare it in semantics.yml derived_measures if it should be a measure"))

    # Declared intent: measures that need a filter or CASE cannot be read off
    # lineage. They are authored once and rendered here, with dataset names
    # rewritten to the join aliases this view actually uses.
    for name, spec in (derived or {}).items():
        expr = spec.get("expr", "")
        for alias, target in alias_map.items():
            expr = expr.replace(f"{target['name']}.", f"{alias}.")
        entry = {"name": name, "expr": expr,
                 "display_name": (spec.get("description") or name).rstrip(".")[:60]}
        if spec.get("synonyms"):
            entry["synonyms"] = spec["synonyms"]
        if spec.get("currency", True):
            entry["format"] = {"type": "currency", "currency_code": "USD",
                               "decimal_places": {"type": "exact", "places": 2}}
        out.append(entry)

    for m in metrics:
        if (ext(m, "PROPHECY").get("grain") or []) != pk:
            continue
        if m["name"] not in {f["name"] for f in ds.get("fields", [])}:
            result.skipped.append(Skipped(
                "measure", f"{ds['name']}.{m['name']}",
                "metric is at this grain but is not a column on the table"))
    return out


def render(sm: dict, derived_all: dict | None = None) -> Result:
    result = Result()
    datasets = {d["name"]: d for d in sm["datasets"]}
    rels = sm.get("relationships", [])
    metrics = sm.get("metrics", [])

    for ds in sm["datasets"]:
        if not is_fact(ds, rels):
            result.skipped.append(Skipped(
                "view", ds["name"],
                "no outgoing relationships; it is a dimension, not a fact grain"))
            continue
        joins, alias_map = build_joins(ds["name"], rels, datasets)
        measures = build_measures(ds, metrics, joins, alias_map,
                                  (derived_all or {}).get(ds["name"], {}), result)
        fields = build_fields(ds, joins, alias_map)

        derived = [j["_prophecy"] for j in joins if j["_prophecy"].get("derived_via")]
        comment = (f"Generated from Prophecy lineage via the Ossie semantic model. "
                   f"Do not edit by hand.")
        if derived:
            comment += (f" {len(derived)} join(s) recovered by walking through "
                        f"intermediate gems, not declared in any single pipeline.")

        view = {
            "version": MV_VERSION,
            "comment": comment,
            "source": f"SELECT * FROM {ds['source']}",
            "joins": [{k: v for k, v in j.items() if not k.startswith("_")} for j in joins],
            "fields": fields,
            "measures": measures,
        }
        if not joins:
            view.pop("joins")
        result.views[ds["name"]] = view
    return result


def to_yaml(view: dict) -> str:
    """`on` must be quoted -- bare `on` is a YAML 1.1 boolean."""
    text = yaml.dump(view, sort_keys=False, width=100, default_flow_style=False)
    return re.sub(r"^(\s+)on:", r"\1'on':", text, flags=re.M)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--ossie", required=True, type=Path)
    ap.add_argument("--out-dir", required=True, type=Path)
    ap.add_argument("--semantics", type=Path, help="semantics.yml, for declared derived measures")
    args = ap.parse_args()

    sm = load_ossie(args.ossie)
    derived = {}
    if args.semantics:
        derived = (yaml.safe_load(args.semantics.read_text()) or {}).get("derived_measures", {})
    result = render(sm, derived)
    args.out_dir.mkdir(parents=True, exist_ok=True)

    for name, view in result.views.items():
        path = args.out_dir / f"{name}.metricview.yaml"
        path.write_text(to_yaml(view))
        print(f"wrote {path}")
        print(f"    joins:    {len(view.get('joins', []))}")
        print(f"    fields:   {len(view['fields'])}")
        print(f"    measures: {len(view['measures'])}")

    if result.skipped:
        print(f"\nskipped ({len(result.skipped)}):")
        for s in result.skipped:
            print(f"  [{s.kind}] {s.name}\n      -> {s.reason}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
