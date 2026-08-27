---
name: prophecy-semantic-model
description: >-
  Use when someone wants a semantic model, metric definitions, or a BI/AI
  semantic layer generated FROM Prophecy pipelines rather than hand-written.
  Trigger on "compile the semantic model", "generate metric views", "create a
  Databricks metric view from this project", "build an Ossie model", "export
  semantics", "make this project readable by Genie", "why does my semantic layer
  drift", or any request to keep metric definitions in sync with pipeline logic.
  Also use when reviewing a generated semantic model, diagnosing a wrong measure
  (fan-out, double counting, wrong grain), or declaring a business threshold an
  agent would otherwise invent -- "large order", "active customer", "high value".
  Covers Apache Ossie core-spec output and Databricks Metric View v1.1.
compatibility: >-
  Optional accelerator scripts in scripts/ need Python 3 with PyYAML. If code
  execution is unavailable, follow the no-execution path in this file — the
  rules, not the scripts, are what make the output correct.
metadata:
  category: Data Engineering
  origin: Prophecy × Apache Ossie × Databricks Genie demo
---

# Prophecy semantic model compiler

Compiles a semantic model **out of Prophecy pipeline lineage** and renders it for
downstream consumers. The premise: a semantic model should be a compiled artifact
of the pipelines, not a parallel document that silently drifts from them.

```
Prophecy gem graph ──► Ossie model ──► Databricks Metric View ──► Genie Agent
   (structure)          (pivot IR)        (native render)          (consumer)
        ▲
   semantics.yml (human intent: descriptions, synonyms, keys, derived measures)
```

## What this is actually for

A good AI agent reads a well-named schema perfectly well. Tested on twelve
self-describing tables, Databricks Genie answered revenue, the tax split and
average order value **identically with and without** a generated metric view. Do
not claim a semantic layer makes those answers better. It does not.

The gap is **policy** — definitions that exist in the business and in no column:

> *"How many large orders did we have?"*
>
> Agent with no declared threshold: **6,335** — it invented `>= $21.20`, the 90th
> percentile, and disclosed it. Rigorous, defensible, and not the company's rule.
>
> Agent reading the compiled metric view: **7,219** — because `>= $20` was
> declared once.

884 orders apart, and the same threshold moved to $15 gives 13,396 or to $25
gives 4,266: a **3x spread on a number that exists nowhere executable**. No model
improvement closes this, because the information was never in the data.

So the job here is two things at once: derive everything structural from lineage,
and give the handful of genuine business policies exactly one home. Structure
without policy produces a model that answers confidently and arbitrarily.

## Correctness is the priority — read this first

A wrong measure is worse than a missing one, because nothing errors. It just
returns a defensible number that disagrees with the last one. **Never emit a
construct you cannot justify from lineage plus declared intent. Report it
instead.** Every rule below exists because violating it produced a real wrong
number on a real project.

### Rule 1 — Resolve joins through intermediate gems
A join operand often names an Aggregate gem, not a dataset. Walk upstream to the
physical table. This recovers relationships that exist in **no single pipeline** —
e.g. a customers pipeline joining customers to an *aggregate* of orders yields the
underlying `orders.customer_id → customers.customer_id` foreign key.

### Rule 2 — The `to` side must be a declared primary key
`GROUP BY product_id` makes that column unique in the **aggregate's output**, never
in the base table. Emitting a relationship whose `to` side is not a declared key
invents a fan-out. Observed failure: `order_items.product_id → supplies.product_id`
would silently multiply supply cost by the number of supplies per product.
If neither side is a declared PK, report it and emit nothing.

### Rule 3 — Not every number is a measure
- A boolean predicate containing an aggregate (`COUNT(DISTINCT id) > 1`) is a
  **field**, not a metric.
- A sequence or position (`ROW_NUMBER()`, `customer_order_number`) is
  **non-additive** — never `SUM()` it. Require an explicit `additive: false`.
- `MIN`/`MAX` preserve the column's datatype. Typing `MIN(ordered_at)` as a float
  tells an agent a timestamp is a number.
- Where `x_cents` shadows `x`, keep the dollars and suppress the duplicate. The
  same money in two units invites the agent to pick the wrong one.

### Rule 4 — Never infer an aggregation across a join
Whether a joined column fans out depends on what it **means**, not on the schema.
Both of these are numeric columns on the one-side of a many-to-one join:

| At line-item grain | Result | |
|---|---|---|
| `SUM(products.product_price)` | $637,444 | correct |
| `SUM(orders.subtotal)` | $1,680,526 | **2.6x fan-out** |

Nothing structural distinguishes them. Crossing a join to aggregate therefore
**requires an explicit declaration** in `semantics.yml`. Report every candidate
you skip.

## The two inputs, and which is which

| Input | Contains | Authored by |
|---|---|---|
| Prophecy gem graph | datasets, fields, relationships, metric expressions, dialects | **derived — never hand-edit** |
| `semantics.yml` | primary keys, descriptions, synonyms, `additive`, and **every business threshold** | **human — authored once** |

Lineage knows `revenue = SUM(subtotal)`. It cannot know that people say "turnover",
that revenue excludes tax, or that a large order starts at twenty dollars. That is
policy, not inference — inferring it is fabrication, and an agent asked to infer it
will produce something defensible and wrong. See `references/intent.md`.

**Hunt for the thresholds.** When compiling a project, actively ask which questions
the business asks that the schema cannot answer — "large", "active", "repeat",
"high risk", "churned", "at risk". Each is a number or window someone chose. Every
one you leave undeclared is a number an agent will invent.

## When to use

- Generating or refreshing a semantic model / metric views from a Prophecy project
- Adding a metric, especially one needing a filter or CASE
- Diagnosing a wrong number from a BI tool or AI agent (fan-out, grain, double count)
- Setting up CI so semantics cannot drift from pipelines

## Workflow

### 1. Extract the lineage
Read the project's pipelines and, for each, every gem's type and logic. You need:
- Source/Target gems → physical `catalog.schema.table`
- Join gems → conditions, as `left.col = right.col`
- Aggregate gems → `group_by` plus each aggregate's alias and expression
- Gem inputs (the DAG edges), needed for Rule 1
- The target tables' typed schemas

With Prophecy MCP available: `list_projects`, `list_project_files`,
`pipeline_graph`, `gem_details`, and `prophecy-sources/sources.yml` for schemas.
Otherwise read `.prophecy/ide/pipelines/*.json` and `prophecy-sources/sources.yml`.

Write it to `extract/<project>.json` in the shape `scripts/exporter.py` expects —
see `references/extract-format.md`.

### 2. Author or update intent
Create `spec/semantics.yml`: primary keys per dataset (Rule 2 depends on these),
descriptions, synonyms, `additive: false` where needed, and `derived_measures`
for anything crossing a join, needing a CASE, or encoding a threshold.
Template in `references/intent.md`.

**Then ask the user for the thresholds.** Do not choose them. "Large order" is a
business decision; picking the 90th percentile because it is statistically tidy is
exactly the failure this skill exists to prevent. If a threshold is unknown, say so
and leave the measure out rather than guessing a plausible one.

### 3. Compile
```bash
python3 scripts/exporter.py --extract extract/<p>.json \
  --semantics spec/semantics.yml --out out/<p>.ossie.yaml
python3 scripts/validate.py out/<p>.ossie.yaml            # must PASS
python3 scripts/emit_metricview.py --ossie out/<p>.ossie.yaml \
  --semantics spec/semantics.yml --out-dir out/metricviews
```

**Read the unmapped report every time.** It is the output, not noise. Each line is
something the compiler refused to guess at.

### 4. Deploy
```bash
python3 scripts/deploy_metricview.py --views-dir out/metricviews \
  --out out/deploy.sql          # dry run; add --execute to run it
```
Or paste `out/deploy.sql` into a Databricks SQL editor. Then verify with
`MEASURE()` and check that any parts reconcile to their whole.

### 5. Gate it
Wire `check_drift.sh` into CI: regenerate, diff against what is committed, fail on
difference. Without this the outputs drift like any other hand-maintained copy and
the whole exercise is pointless.

## No-execution fallback

If you cannot run Python, do the transformation directly — the rules are what make
it correct, not the scripts.

1. Build the dataset list from Source/Target gems, one per physical table, deduped
   across pipelines. Attach typed fields from `sources.yml`.
2. For each Join gem condition, resolve both operands per Rule 1, then apply Rule 2.
   Orient so the PK side is `to`. Skip and report anything else.
3. For each Aggregate gem, emit metrics per Rule 3, tagging each with its grain
   (the `group_by`).
4. Render the Metric View per `references/metricview.md` — one view per dataset
   with outgoing relationships. Qualify join conditions with the literal `source.`
   alias, quote the `on` key, and apply Rule 4.
5. Emit the unmapped report by hand. Do not skip it.

Worked example, input to output: `assets/EXAMPLE.md`.

## Notes & gotchas

- **`'on'` must be quoted** in Metric View YAML — bare `on` is a YAML 1.1 boolean.
- **Left side of a join needs the literal `source.` prefix**, or Databricks rejects
  it as `METRIC_VIEW_AMBIGUOUS_JOIN_CRITERIA` whenever both sides share a column name.
- **The YAML body cannot contain `$$`** — it closes the DDL delimiter early.
- **Gem name ≠ dataset name ≠ physical table.** Read the compiled `config` alias,
  never the canvas label. A Target gem named `orders_mart` can materialise to
  `orders_mart_pipeline`.
- **A dataset with outgoing foreign keys is a fact** and gets a metric view; one
  only ever pointed at is a dimension and does not. Derive this; do not hand-list it.
- Ossie is `0.2.0.dev0` and states its schema is mutable. Pin the version.
