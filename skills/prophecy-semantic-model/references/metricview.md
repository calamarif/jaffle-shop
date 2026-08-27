# Databricks Metric View v1.1 — what to emit

```sql
CREATE OR REPLACE VIEW <catalog>.<schema>.<name>_metrics
WITH METRICS
LANGUAGE YAML
COMMENT '<provenance>'
AS $$
version: '1.1'
source: SELECT * FROM <catalog>.<schema>.<fact table>
joins:
- name: <alias>
  source: <catalog>.<schema>.<dimension table>
  'on': source.<fk> = <alias>.<pk>
fields:                       # dimensions: group and filter by these
- name: ordered_at
  expr: ordered_at
  display_name: Timestamp the order was placed
- name: customers_customer_name
  expr: customers.customer_name
measures:                     # aggregations: MEASURE() these
- name: subtotal
  expr: SUM(subtotal)
  display_name: Order value excluding sales tax. This is revenue
  synonyms: [revenue, net revenue, turnover]
  format:
    type: currency
    currency_code: USD
    decimal_places: {type: exact, places: 2}
$$;
```

## Non-obvious requirements

| | |
|---|---|
| `'on'` | **Must be quoted.** Bare `on` is a YAML 1.1 boolean. |
| left operand | **Must be `source.<col>`.** Bare columns are rejected as `METRIC_VIEW_AMBIGUOUS_JOIN_CRITERIA` whenever both sides share a name — the common case. |
| `$$` | Cannot appear anywhere in the YAML body; it closes the delimiter early. Refuse to emit rather than escaping. |
| fields vs measures | A field is referenced plainly; a measure only through `MEASURE(name)`. Numeric non-key columns belong in measures, everything else in fields. |
| one view per fact | A dataset with outgoing foreign keys. Dimensions get no view of their own. |
| `cardinality` | Supported as an optimisation hint. **Do not emit it unverified** — a wrong hint changes results, not just speed. |

## Verifying a deployed view

```sql
SELECT MEASURE(subtotal) AS revenue, MEASURE(order_total) AS gross,
       MEASURE(orders_count) AS orders
FROM <catalog>.<schema>.<name>_metrics;
```

Then check a whole against its parts — e.g. `food_revenue + drink_revenue` should
equal `product_revenue`. If parts exceed the whole, a join is fanning out and
Rule 4 was violated somewhere.
