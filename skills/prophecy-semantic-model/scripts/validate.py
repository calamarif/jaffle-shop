"""Validate a document against the Apache Ossie core spec (0.2.0.dev0).

Checks structure, required keys, controlled vocabularies, and referential
integrity between relationships and datasets. Exits non-zero on error so it can
gate CI.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import yaml

DIALECTS = {"ANSI_SQL", "SNOWFLAKE", "MDX", "TABLEAU", "DATABRICKS", "MAQL", "BIGQUERY"}
DATATYPES = {"String", "Integer", "Decimal", "Float", "Boolean", "Date", "Time",
             "DateTime", "DateTimeTz", "Opaque"}


class Report:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def err(self, where: str, msg: str) -> None:
        self.errors.append(f"{where}: {msg}")

    def warn(self, where: str, msg: str) -> None:
        self.warnings.append(f"{where}: {msg}")


def check_expression(expr, where: str, r: Report) -> None:
    if not isinstance(expr, dict) or "dialects" not in expr:
        r.err(where, "expression must be an object with a 'dialects' list")
        return
    if not expr["dialects"]:
        r.err(where, "expression.dialects is empty")
    seen = set()
    for d in expr["dialects"]:
        name = d.get("dialect")
        if name not in DIALECTS:
            r.err(where, f"unknown dialect {name!r}; allowed: {sorted(DIALECTS)}")
        if name in seen:
            r.err(where, f"duplicate dialect {name!r}")
        seen.add(name)
        if not d.get("expression"):
            r.err(where, f"dialect {name!r} has an empty expression")


def check_extensions(exts, where: str, r: Report) -> None:
    for e in exts or []:
        if not e.get("vendor_name"):
            r.err(where, "custom_extension missing vendor_name")
        data = e.get("data")
        if not isinstance(data, str):
            r.err(where, "custom_extension 'data' must be a JSON string")
            continue
        try:
            json.loads(data)
        except json.JSONDecodeError as exc:
            r.err(where, f"custom_extension data is not valid JSON: {exc}")


def validate(doc: dict) -> Report:
    r = Report()
    if "semantic_model" not in doc:
        r.err("<root>", "missing 'semantic_model'")
        return r
    if not doc.get("version"):
        r.warn("<root>", "no 'version' declared; pin it so consumers know the schema")

    for sm in doc["semantic_model"]:
        smname = sm.get("name", "<unnamed>")
        if not sm.get("name"):
            r.err("semantic_model", "missing required 'name'")
        check_extensions(sm.get("custom_extensions"), smname, r)

        datasets = {}
        for ds in sm.get("datasets", []):
            where = f"{smname}.datasets.{ds.get('name', '<unnamed>')}"
            for req in ("name", "source"):
                if not ds.get(req):
                    r.err(where, f"missing required '{req}'")
            if ds.get("name") in datasets:
                r.err(where, "duplicate dataset name")
            datasets[ds.get("name")] = ds
            check_extensions(ds.get("custom_extensions"), where, r)

            fields = {}
            for f in ds.get("fields", []):
                fw = f"{where}.fields.{f.get('name', '<unnamed>')}"
                if not f.get("name"):
                    r.err(fw, "missing required 'name'")
                if f.get("name") in fields:
                    r.err(fw, "duplicate field name")
                fields[f.get("name")] = f
                if "expression" not in f:
                    r.err(fw, "missing required 'expression'")
                else:
                    check_expression(f["expression"], fw, r)
                dt = f.get("datatype")
                if dt and dt not in DATATYPES:
                    r.err(fw, f"unknown datatype {dt!r}")
                if dt == "Opaque":
                    r.warn(fw, "datatype is Opaque; an agent cannot reason about this field")
                check_extensions(f.get("custom_extensions"), fw, r)

            for key in ds.get("primary_key", []) or []:
                if fields and key not in fields:
                    r.err(where, f"primary_key column {key!r} is not a declared field")

        for rel in sm.get("relationships", []):
            where = f"{smname}.relationships.{rel.get('name', '<unnamed>')}"
            for req in ("name", "from", "to", "from_columns", "to_columns"):
                if not rel.get(req):
                    r.err(where, f"missing required '{req}'")
            if len(rel.get("from_columns", [])) != len(rel.get("to_columns", [])):
                r.err(where, "from_columns and to_columns must have equal length")
            for side in ("from", "to"):
                if rel.get(side) and rel[side] not in datasets:
                    r.err(where, f"'{side}' references undeclared dataset {rel[side]!r}")
            check_extensions(rel.get("custom_extensions"), where, r)

        names = set()
        for m in sm.get("metrics", []):
            where = f"{smname}.metrics.{m.get('name', '<unnamed>')}"
            if not m.get("name"):
                r.err(where, "missing required 'name'")
            if m.get("name") in names:
                r.err(where, "duplicate metric name")
            names.add(m.get("name"))
            if "expression" not in m:
                r.err(where, "missing required 'expression'")
            else:
                check_expression(m["expression"], where, r)
            dt = m.get("datatype")
            if dt and dt not in DATATYPES:
                r.err(where, f"unknown datatype {dt!r}")
            if not m.get("description") and not m.get("ai_context"):
                r.warn(where, "no description or ai_context; an agent has nothing to disambiguate this metric with")
            check_extensions(m.get("custom_extensions"), where, r)

    return r


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("model", type=Path)
    ap.add_argument("--strict", action="store_true", help="treat warnings as errors")
    args = ap.parse_args()

    doc = yaml.safe_load(args.model.read_text())
    r = validate(doc)

    for w in r.warnings:
        print(f"WARN  {w}")
    for e in r.errors:
        print(f"ERROR {e}")

    failed = bool(r.errors) or (args.strict and r.warnings)
    print(f"\n{args.model}: {len(r.errors)} error(s), {len(r.warnings)} warning(s) -- "
          f"{'FAIL' if failed else 'PASS'}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
