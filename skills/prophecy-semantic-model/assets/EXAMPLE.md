# Worked example — jaffle_shop

A real run, start to finish, against two live Databricks Genie Agents. Every
number below is verified against `callum.demo`.

## Input

6 Prophecy pipelines, 12 physical tables. The interesting shape is in
`customers_pipeline`:

```
orders_source ──► cust_orders_summary ──┐
                  [Aggregate, by         ├──► cust_joined ──► customers_mart
                   customer_id]          │      [Join]         [Target]
stg_customers_source ────────────────────┘
```

The Join condition is
`stg_customers_source.customer_id = cust_orders_summary.customer_id` — and
`cust_orders_summary` is an **Aggregate gem, not a dataset**.

## What Rule 1 recovers

Walking upstream from `cust_orders_summary` reaches `orders_source`, which is the
physical `orders_mart_pipeline`. Rule 2 then checks the `to` side:
`customer_id` **is** the declared PK of `stg_customers_mart`, so the relationship
is real and oriented many→one:

```yaml
- name: orders_mart_pipeline_to_stg_customers_mart
  from: orders_mart_pipeline
  to: stg_customers_mart
  from_columns: [customer_id]
  to_columns: [customer_id]
```

**This relationship appears in no single pipeline.** Reading `orders_pipeline`
alone never reveals it; reading `customers_pipeline` alone shows only a join to an
aggregate. Only the whole-project lineage graph has it.

It survives into the deployed Metric View, where it groups correctly:

```sql
SELECT customers_customer_name, MEASURE(subtotal) AS revenue
FROM callum.demo.orders_mart_pipeline_metrics
GROUP BY customers_customer_name;
-- Mr. Matthew Meyer   2915
```

## What the rules refuse

| Candidate | Rule | Outcome |
|---|---|---|
| `order_items.product_id → supplies.product_id` | 2 | rejected — `supplies` PK is `supply_uuid`, so `product_id` is not unique. Emitting it would multiply supply cost by supplies-per-product. |
| `is_repeat_buyer = COUNT(DISTINCT order_id) > 1` | 3 | field, not metric — a boolean predicate that happens to contain an aggregate |
| `SUM(customer_order_number)` | 3 | suppressed — a position, declared `additive: false` |
| `SUM(subtotal_cents)` | 3 | suppressed — shadows `subtotal` in a different unit |
| `SUM(orders.subtotal)` at item grain | 4 | reported, not emitted — **$1,680,526 vs a true $637,444**, a 2.6x fan-out |
| `ROW_NUMBER() OVER (...)` | — | no Ossie expression form; carried as a materialised column |

14 unmapped items in total, each with a reason.

## Output

```
6 pipelines ──► 12 datasets · 3 relationships · 12 metrics · 0 errors
            ──► 2 Metric Views (orders grain, line-item grain)
```

Verified against the deployed views:

```
MEASURE(subtotal)        637,444.00     revenue, excludes tax
MEASURE(order_total)     671,425.37     cash collected
MEASURE(orders_count)         61,948
MEASURE(order_cost)      131,788.38

MEASURE(food_revenue)    240,877.00  ┐
MEASURE(drink_revenue)   396,567.00  ├─ reconciles exactly
MEASURE(product_revenue) 637,444.00  ┘
```

The parts summing to the whole is the check that matters: it proves item-grain
attribution is right and nothing fans out.

## The failure this prevents

Asked *"how much revenue comes from food versus drinks?"* against the raw tables,
the natural approach classifies each order as food or drink and sums `order_total`.
Most orders contain both, so those orders land in both buckets:

```
food     368,220.26
drink    646,915.48
         ----------
sum    1,015,135.74   =  151% of true revenue (671,425.37)
```

The metric view makes that error unreachable, because `food_revenue` is defined
once, at item grain, with the rule attached.

## The measured outcome

Two Genie Agents over the same warehouse. **Agent A**: all 12 tables, no metric
view. **Agent B**: the two generated metric views only, empty instructions box.

### Where the metric view changed nothing

| Question | Agent A | Agent B |
|---|---|---|
| Total revenue | $637,444 | $637,444 |
| Collected including tax | $671,425.37 = $637,444 + $33,981.37 | identical |
| Average order value | $10.84 inc / $10.29 pre-tax | identical |

Both decomposed the tax unprompted. Both volunteered each AOV basis. On a
well-named schema a good agent needs no help, and claiming otherwise fails the
moment someone checks.

### Where it changed everything

> *"How many large orders did we have, and how much revenue did they represent?"*

```
Agent A   6,335 large orders (>= $21.20, top 10% by value)  ->  $235,427.51
Agent B   7,219 large orders                                 ->  $240,328
```

**884 orders and $4,901 apart. Neither is wrong.**

Agent A's work is flawless and was independently verified: the 90th percentile
of `order_total` is exactly $21.20, `>= 21.20` really is 6,335 orders, and
$235,427.51 really is their gross total. It even disclosed its definition.

It simply used a different one. The business uses $20:

| Threshold | Orders | % of all orders |
|---|---|---|
| `>= 15` | 13,396 | 21.6% |
| `>= 20` | **7,219** | 11.7% |
| `>= 25` | 4,266 | 6.9% |

A **3x spread** on a number that lived nowhere executable until one line was
added to `semantics.yml`. No model improvement closes this.

Note the second, quieter divergence: Agent A reported revenue on the **gross**
basis, Agent B on **ex-tax**. Two undeclared decisions compounding inside one
answer.

### What Agent B was actually reading

```yaml
- name: large_orders
  expr: COUNT(CASE WHEN order_total >= 20 THEN 1 END)
  display_name: Orders of $20 or more, including tax
  synonyms: [large orders, big orders, high value orders]
```

Generated, not typed. The threshold came from one declared line; everything
around it — the grain, the join, the field types — came from the gem graph.
