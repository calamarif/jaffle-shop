"""Emit and optionally run the Databricks DDL that creates each Metric View.

A metric view is a view carrying a YAML body:

    CREATE OR REPLACE VIEW <name> WITH METRICS LANGUAGE YAML AS $$ ... $$

Writing DDL is a deploy, so this prints by default. Pass --execute to run it,
which requires an authenticated Databricks CLI profile and a SQL warehouse.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

import yaml

SUFFIX = "_metrics"


def ddl_for(path: Path, catalog: str, schema: str) -> tuple[str, str]:
    body = path.read_text()
    view = f"{catalog}.{schema}.{path.name.split('.metricview')[0]}{SUFFIX}"

    if "$$" in body:
        raise SystemExit(f"{path}: YAML contains '$$', which would close the DDL delimiter early")

    doc = yaml.safe_load(body)
    comment = (doc.get("comment") or "").replace("'", "''")

    stmt = (f"CREATE OR REPLACE VIEW {view}\n"
            f"WITH METRICS\n"
            f"LANGUAGE YAML\n"
            + (f"COMMENT '{comment}'\n" if comment else "")
            + f"AS $$\n{body.rstrip()}\n$$;")
    return view, stmt


def run(sql: str, profile: str, warehouse: str) -> int:
    proc = subprocess.run(
        ["databricks", "api", "post", "/api/2.0/sql/statements",
         "--profile", profile,
         "--json", yaml.dump({"statement": sql, "warehouse_id": warehouse,
                              "wait_timeout": "50s"}, default_flow_style=True)],
        capture_output=True, text=True)
    sys.stdout.write(proc.stdout)
    sys.stderr.write(proc.stderr)
    return proc.returncode


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--views-dir", required=True, type=Path)
    ap.add_argument("--catalog", default="callum")
    ap.add_argument("--schema", default="demo")
    ap.add_argument("--execute", action="store_true", help="actually create the views")
    ap.add_argument("--profile", help="Databricks CLI profile (required with --execute)")
    ap.add_argument("--warehouse-id", help="SQL warehouse id (required with --execute)")
    ap.add_argument("--out", type=Path, help="also write the DDL to this file")
    args = ap.parse_args()

    if args.execute and not (args.profile and args.warehouse_id):
        ap.error("--execute requires --profile and --warehouse-id")

    statements = []
    for path in sorted(args.views_dir.glob("*.metricview.yaml")):
        view, stmt = ddl_for(path, args.catalog, args.schema)
        statements.append((view, stmt))

    script = "\n\n".join(s for _, s in statements)
    if args.out:
        args.out.write_text(script + "\n")
        print(f"wrote {args.out}  ({len(statements)} view(s))")
    else:
        print(script)

    if not args.execute:
        print(f"\n-- dry run: {len(statements)} view(s) not created. Re-run with --execute "
              f"--profile <p> --warehouse-id <id> to deploy.", file=sys.stderr)
        return 0

    for view, stmt in statements:
        print(f"\n-- creating {view}", file=sys.stderr)
        if (rc := run(stmt, args.profile, args.warehouse_id)) != 0:
            print(f"FAILED on {view}", file=sys.stderr)
            return rc
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
