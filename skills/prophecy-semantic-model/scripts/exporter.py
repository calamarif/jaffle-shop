"""Compile an Apache Ossie semantic model from a whole Prophecy project.

Structure is DERIVED from the gem graph across every pipeline in the project.
Intent (descriptions, synonyms, key declarations) is authored in semantics.yml.
Anything that cannot be derived faithfully is REPORTED, never invented -- silent
dropping rebuilds the drift problem a semantic layer exists to solve.

Spec: https://github.com/apache/ossie  (core-spec 0.2.0.dev0)
"""

from __future__ import annotations

import argparse
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

OSSIE_VERSION = "0.2.0.dev0"
TARGET_DIALECTS = ["ANSI_SQL", "DATABRICKS", "SNOWFLAKE"]

PROPHECY_TO_OSSIE_TYPE = {
    "String": "String", "Integer": "Integer", "Bigint": "Integer", "Short": "Integer",
    "Long": "Integer", "Double": "Float", "Float": "Float", "Decimal": "Decimal",
    "Boolean": "Boolean", "Date": "Date", "Timestamp": "DateTime",
    "TimestampNTZ": "DateTime", "TimestampTZ": "DateTimeTz",
}

# A metric must REDUCE rows. `COUNT(DISTINCT x) > 1` is a boolean predicate that
# merely happens to contain an aggregate -- it is a field, not a metric.
AGG_ONLY = re.compile(r"^\s*(SUM|COUNT|AVG|MIN|MAX)\s*\(.*\)\s*$", re.I)
COMPARISON = re.compile(r"(?<![<>=!])\s(?:>|<|>=|<=|=|!=)\s|\bTHEN\b", re.I)


@dataclass
class Unmapped:
    kind: str
    name: str
    reason: str


@dataclass
class Model:
    datasets: list = field(default_factory=list)
    relationships: list = field(default_factory=list)
    metrics: list = field(default_factory=list)
    unmapped: list = field(default_factory=list)


def _ext(vendor: str, payload: dict) -> dict:
    return {"vendor_name": vendor, "data": json.dumps(payload, separators=(",", ":"))}


def _dialects(expr: str) -> dict:
    expr = " ".join(expr.split())
    return {"dialects": [{"dialect": d, "expression": expr} for d in TARGET_DIALECTS]}


def _ctx(meta: dict) -> dict | None:
    out = {k: meta[k] for k in ("instructions", "synonyms", "examples") if meta.get(k)}
    return out or None


class Resolver:
    """Resolves a gem reference to the physical dataset it ultimately represents.

    A join operand may name an intermediate gem (an Aggregate). Walking upstream
    to the nearest Source/Target gem recovers the real dataset -- but only when
    the join column survives that hop as a genuine key. See resolve().
    """

    def __init__(self, pipeline: dict, keys: dict):
        self.gems = {g["name"]: g for g in pipeline["gems"]}
        self.keys = keys

    def resolve(self, gem_name: str, column: str) -> tuple[str | None, str | None]:
        """Return (table, None) or (None, reason-it-cannot-be-resolved)."""
        gem = self.gems.get(gem_name)
        if gem is None:
            return None, f"'{gem_name}' is not a gem in this pipeline"
        if gem["type"] in ("Source", "Target"):
            return gem["table"], None

        if gem["type"] == "Aggregate":
            if column not in gem.get("group_by", []):
                return None, (f"'{column}' is an aggregated measure of '{gem_name}', not one of its "
                              f"grouping keys, so it identifies no row in any dataset")
            upstream = gem.get("inputs", [])
            if len(upstream) != 1:
                return None, f"'{gem_name}' has {len(upstream)} inputs; cannot resolve unambiguously"
            # GROUP BY makes `column` unique in the aggregate's OUTPUT, but the
            # underlying rows are the MANY side. That is fine: uniqueness is only
            # ever required of a relationship's `to` side, which the caller checks.
            return self.resolve(upstream[0], column)

        upstream = gem.get("inputs", [])
        if len(upstream) == 1:
            return self.resolve(upstream[0], column)
        return None, f"'{gem_name}' is a {gem['type']} gem with {len(upstream)} inputs; not a dataset"


def build_datasets(extract: dict, sem: dict, model: Model) -> dict:
    """One dataset per physical table, regardless of how many pipelines touch it."""
    cat, sch = extract["physical"]["catalog"], extract["physical"]["schema"]
    keys, ds_meta = sem.get("keys", {}), sem.get("datasets", {})

    producers: dict[str, list] = {}
    for pl in extract["pipelines"]:
        for g in pl["gems"]:
            if g["type"] in ("Source", "Target"):
                producers.setdefault(g["table"], []).append(
                    {"pipeline": pl["name"], "gem": g["name"], "role": g["type"]})

    registry = {}
    for table, cols in extract["tables"].items():
        meta = ds_meta.get(table, {})
        ds = {"name": table, "source": f"{cat}.{sch}.{table}"}
        if (pk := (keys.get(table) or {}).get("primary_key")):
            ds["primary_key"] = pk
        if meta.get("description"):
            ds["description"] = meta["description"]
        if (c := _ctx(meta.get("ai_context", {}))):
            ds["ai_context"] = c

        fields = []
        for col, ptype in cols.items():
            fmeta = (meta.get("fields") or {}).get(col, {})
            f = {"name": col, "expression": _dialects(col),
                 "datatype": PROPHECY_TO_OSSIE_TYPE.get(ptype, "Opaque")}
            if fmeta.get("is_time"):
                f["dimension"] = {"is_time": True}
            if fmeta.get("description"):
                f["description"] = fmeta["description"]
            if fmeta.get("synonyms"):
                f["ai_context"] = {"synonyms": fmeta["synonyms"]}
            if fmeta.get("additive") is False:
                f["custom_extensions"] = [_ext("PROPHECY", {"additive": False})]
            fields.append(f)
        ds["fields"] = fields

        written = [p for p in producers.get(table, []) if p["role"] == "Target"]
        ds["custom_extensions"] = [
            _ext("PROPHECY", {"project": extract["project"]["name"],
                              "project_id": extract["project"]["id"],
                              "produced_by": written or None,
                              "referenced_by": producers.get(table, [])}),
            _ext("OPENLINEAGE", {
                "namespace": extract["openlineage"]["namespace"],
                "name": f"{cat}.{sch}.{table}",
                "producedByJob": [{"namespace": extract["openlineage"]["job_namespace"],
                                   "name": f"{extract['project']['name']}.{p['pipeline']}"}
                                  for p in written] or None}),
        ]
        registry[table] = ds
        model.datasets.append(ds)
        if not written:
            model.unmapped.append(Unmapped(
                "dataset.provenance", table,
                "read but never written by this project; freshness must come from the OpenLineage backend"))
    return registry


def build_relationships(extract: dict, sem: dict, registry: dict, model: Model) -> None:
    keys = sem.get("keys", {})
    seen = set()
    for pl in extract["pipelines"]:
        r = Resolver(pl, keys)
        for gem in pl["gems"]:
            if gem["type"] != "Join":
                continue
            for cond in gem["conditions"]:
                (lg, lcol) = cond["left"].split(".", 1)
                (rg, rcol) = cond["right"].split(".", 1)
                ltab, lwhy = r.resolve(lg, lcol)
                rtab, rwhy = r.resolve(rg, rcol)
                label = f"{pl['name']}.{gem['name']}: {cond['left']} = {cond['right']}"
                if ltab is None or rtab is None:
                    model.unmapped.append(Unmapped("relationship", label, lwhy or rwhy))
                    continue

                # Orient it: the FK points at whichever side the column is the PK of.
                lpk = (keys.get(ltab) or {}).get("primary_key") == [lcol]
                rpk = (keys.get(rtab) or {}).get("primary_key") == [rcol]
                if rpk and not lpk:
                    frm, frmc, to, toc = ltab, lcol, rtab, rcol
                elif lpk and not rpk:
                    frm, frmc, to, toc = rtab, rcol, ltab, lcol
                elif lpk and rpk:
                    frm, frmc, to, toc = ltab, lcol, rtab, rcol   # 1:1
                else:
                    model.unmapped.append(Unmapped(
                        "relationship", label,
                        f"neither '{ltab}.{lcol}' nor '{rtab}.{rcol}' is a declared primary key; "
                        f"a relationship needs a unique 'to' side"))
                    continue

                key = (frm, to, frmc, toc)
                if key in seen:
                    continue
                seen.add(key)
                model.relationships.append({
                    "name": f"{frm}_to_{to}",
                    "from": frm, "to": to,
                    "from_columns": [frmc], "to_columns": [toc],
                    "custom_extensions": [_ext("PROPHECY", {
                        "pipeline": pl["name"], "gem": gem["name"],
                        "join_type": cond["kind"],
                        "derived_via": None if lg in registry or rg in registry else "aggregate resolution"})],
                })


INNER_COL = re.compile(r"^\s*(SUM|COUNT|AVG|MIN|MAX)\s*\(\s*(?:DISTINCT\s+)?([A-Za-z_][\w]*)\s*\)\s*$", re.I)


def infer_datatype(expr: str, extract: dict) -> str:
    """COUNT is always Integer. MIN/MAX preserve the column's type -- typing
    MIN(ordered_at) as Float would tell an agent a timestamp is a number."""
    m = INNER_COL.match(expr)
    fn = m.group(1).upper() if m else expr.split("(")[0].strip().upper()
    if fn == "COUNT":
        return "Integer"
    if m and fn in ("MIN", "MAX"):
        col = m.group(2)
        for cols in extract["tables"].values():
            if col in cols:
                return PROPHECY_TO_OSSIE_TYPE.get(cols[col], "Opaque")
    return "Float"


def build_metrics(extract: dict, sem: dict, model: Model) -> None:
    meta = sem.get("metrics", {})
    emitted: dict[str, str] = {}
    for pl in extract["pipelines"]:
        for gem in pl["gems"]:
            if gem["type"] != "Aggregate":
                continue
            grain = gem["group_by"]
            for agg in gem["aggregates"]:
                name, expr = agg["alias"], " ".join(agg["expression"].split())
                label = f"{pl['name']}.{gem['name']}.{name}"
                if name in grain:
                    continue  # the grouping key itself
                if COMPARISON.search(expr) and not expr.upper().startswith(("SUM(CASE", "COUNT(CASE")):
                    model.unmapped.append(Unmapped(
                        "metric", label,
                        "boolean predicate over an aggregate, not a reducing measure; "
                        "carried as a field on the target dataset instead"))
                    continue
                if not AGG_ONLY.match(expr):
                    model.unmapped.append(Unmapped("metric", label, "not a reducing aggregate expression"))
                    continue
                if name in emitted:
                    if emitted[name] != expr:
                        model.unmapped.append(Unmapped(
                            "metric", label,
                            f"name collides with a different definition already emitted "
                            f"({emitted[name]}); this one skipped"))
                    continue
                emitted[name] = expr
                m = meta.get(name, {})
                entry = {
                    "name": name,
                    "expression": _dialects(expr),
                    "datatype": infer_datatype(expr, extract),
                    "description": m.get("description")
                                   or f"Derived from Prophecy Aggregate gem '{gem['name']}' at grain ({', '.join(grain)}).",
                    "custom_extensions": [_ext("PROPHECY", {
                        "pipeline": pl["name"], "gem": gem["name"], "grain": grain})],
                }
                if (c := _ctx(m.get("ai_context", {}))):
                    entry["ai_context"] = c
                model.metrics.append(entry)


def build_field_notes(extract: dict, model: Model) -> None:
    for pl in extract["pipelines"]:
        for gem in pl["gems"]:
            if gem["type"] == "WindowFunction":
                for e in gem["expressions"]:
                    model.unmapped.append(Unmapped(
                        "field", f"{pl['name']}.{gem['name']}.{e['alias']}",
                        f"{e['expression']} OVER (PARTITION BY {', '.join(gem['partition_by'])}) has no "
                        f"Ossie expression form; materialised as a column on the target"))
            for d in gem.get("derived", []):
                model.unmapped.append(Unmapped(
                    "field", f"{pl['name']}.{gem['name']}.{d['alias']}",
                    "computed inside a Join gem; materialised as a column, expression not reconstructed"))


def export(extract: dict, sem: dict) -> tuple[dict, Model]:
    model = Model()
    registry = build_datasets(extract, sem, model)
    build_relationships(extract, sem, registry, model)
    build_metrics(extract, sem, model)
    build_field_notes(extract, model)
    name = extract["project"]["name"]
    sm = {
        "name": name,
        "description": f"Semantic model compiled from all {len(extract['pipelines'])} pipelines in the "
                       f"Prophecy project '{name}'. Generated -- do not edit by hand.",
        "datasets": model.datasets,
        "relationships": model.relationships,
        "metrics": model.metrics,
        "custom_extensions": [
            _ext("PROPHECY", {"generator": "prophecy-ossie-exporter",
                              "project": name, "project_id": extract["project"]["id"],
                              "pipelines": [p["name"] for p in extract["pipelines"]]}),
            _ext("OPENLINEAGE", {"namespace": extract["openlineage"]["namespace"],
                                 "note": "Each dataset carries its OpenLineage identity; resolve run "
                                         "state and freshness against the OpenLineage backend."}),
        ],
    }
    return {"version": OSSIE_VERSION, "semantic_model": [sm]}, model


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--extract", required=True, type=Path)
    ap.add_argument("--semantics", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    args = ap.parse_args()

    extract = json.loads(args.extract.read_text())
    sem = yaml.safe_load(args.semantics.read_text())
    doc, model = export(extract, sem)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(yaml.dump(doc, sort_keys=False, width=100, default_flow_style=False))

    print(f"wrote {args.out}")
    print(f"  pipelines:     {len(extract['pipelines'])}")
    print(f"  datasets:      {len(model.datasets)}")
    print(f"  relationships: {len(model.relationships)}")
    print(f"  metrics:       {len(model.metrics)}")
    print(f"  unmapped:      {len(model.unmapped)}")
    for u in model.unmapped:
        print(f"    [{u.kind}] {u.name}\n        -> {u.reason}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
