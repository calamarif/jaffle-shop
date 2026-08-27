# extract/<project>.json — the lineage snapshot

What `exporter.py` reads. Produce it from the Prophecy MCP tools, or by hand from
`.prophecy/ide/pipelines/*.json` plus `prophecy-sources/sources.yml`.

```json
{
  "project":     {"id": 120, "name": "jaffle_shop", "language": "sql"},
  "openlineage": {"namespace": "prophecy://<host>", "job_namespace": "prophecy"},
  "physical":    {"catalog": "callum", "schema": "demo"},

  "tables": {
    "stg_orders_mart": {"order_id": "String", "subtotal": "Double",
                        "order_total": "Double", "ordered_at": "Timestamp"}
  },

  "pipelines": [{
    "name": "orders_pipeline",
    "gems": [
      {"name": "stg_orders_mart", "type": "Source", "table": "stg_orders_mart"},

      {"name": "ord_items_summary", "type": "Aggregate",
       "group_by": ["order_id"],
       "aggregates": [{"alias": "order_cost", "expression": "SUM(supply_cost)"}],
       "inputs": ["ord_items_joined"]},

      {"name": "ord_compute", "type": "Join",
       "conditions": [{"kind": "LEFT",
                       "left": "stg_orders_mart.order_id",
                       "right": "ord_items_summary.order_id"}],
       "derived": [{"alias": "is_food_order", "expression": "count_food_items > 0"}],
       "inputs": ["stg_orders_mart", "ord_items_summary"]},

      {"name": "orders_mart", "type": "Target", "table": "orders_mart_pipeline",
       "inputs": ["ord_compute"]}
    ]
  }]
}
```

## Field notes

- **`inputs` is required on every non-Source gem.** Rule 1 walks these edges; a
  missing edge turns a real relationship into an unmapped line.
- **`table` on Source/Target gems is the PHYSICAL table**, from the compiled config
  alias — not the gem name. These differ more often than you would expect.
- Datatypes are Prophecy's (`String`, `Integer`, `Bigint`, `Double`, `Boolean`,
  `Timestamp`), mapped to Ossie types by the exporter.
- Join conditions are flat strings `gem.column`. Composite keys are several
  conditions on one Join gem; the exporter pairs them by position.
- `derived` records columns computed inside a Join gem. They are reported as
  unmapped, not reconstructed.
