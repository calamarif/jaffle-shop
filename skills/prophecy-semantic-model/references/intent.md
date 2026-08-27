# semantics.yml — the human-authored half

Everything here is **policy or vocabulary**: things lineage cannot know and the
compiler must never guess. Keep it small. If you find yourself describing
structure, that belongs in the pipelines instead.

```yaml
keys:                       # REQUIRED — Rule 2 depends on these
  stg_orders_mart:      {primary_key: [order_id]}
  stg_customers_mart:   {primary_key: [customer_id]}
  stg_supplies_mart:    {primary_key: [supply_uuid]}   # NOT product_id

datasets:
  orders_mart_pipeline:
    description: Order fact table, one row per order.
    ai_context:
      instructions: >-
        Use order_total for cash collected and subtotal for revenue. order_cost
        is supply expense, not revenue.
      synonyms: [orders, sales]
      examples: ["What was revenue last month?"]
    fields:
      subtotal:
        description: Order value excluding sales tax. This is revenue.
        synonyms: [revenue, net revenue, turnover]
      order_total:
        description: Cash taken from the customer, including sales tax.
        synonyms: [gross, total collected, including tax]
      customer_order_number:
        description: "Sequence of this order for the customer; 1 = first ever."
        additive: false          # a position, not a quantity — never SUM it

metrics:                    # intent for metrics DERIVED from Aggregate gems
  order_cost:
    description: Supply expense to fulfil an order.
    ai_context:
      instructions: This is cost of goods, NOT revenue.
      synonyms: [cost, COGS]

derived_measures:           # Rule 4 — crossing a join, a CASE, or a THRESHOLD
  orders_mart_pipeline:
    # POLICY. Nothing in any column says 20 — the business chose it. At 15 this
    # is 13,396 orders; at 25 it is 4,266. A 3x spread on an undeclared number.
    large_orders:
      expr: "COUNT(CASE WHEN order_total >= 20 THEN 1 END)"
      description: "Orders of $20 or more, including tax. Threshold set by the business"
      synonyms: [large orders, big orders, high value orders]
      currency: false        # a count, not money
    large_order_revenue:
      expr: "SUM(CASE WHEN order_total >= 20 THEN subtotal ELSE 0 END)"
      description: "Revenue from orders of $20 or more, excluding tax"
      synonyms: [large order revenue, revenue from big orders]

  stg_order_items_mart:
    food_revenue:
      expr: "SUM(CASE WHEN stg_products_mart.is_food_item THEN stg_products_mart.product_price ELSE 0 END)"
      description: Revenue from food, attributed per line item, excluding tax
      synonyms: [food sales, food]
```

## Rules for authoring it

- **Reference columns by DATASET name** in `derived_measures`. The emitter rewrites
  them to whatever join alias each view uses, so intent stays readable.
- **Declare every primary key.** A missing key silently downgrades a real
  relationship into an unmapped report line.
- **`additive: false` is not optional** for sequences, positions, rates, ratios and
  percentages. The default assumption is that a numeric column can be summed.
- **Write instructions for the disagreement, not the definition.** "Revenue excludes
  tax; use gross_receipts for cash taken" earns its place. "Total revenue" does not.
- A synonym list is the cheapest accuracy win available — it is what an agent
  matches the user's words against.

## Finding the thresholds

This is the highest-value part of authoring the file, and the easiest to skip.
Every business has definitions that appear in no column. Ask directly:

| Phrase the business uses | The hidden decision |
|---|---|
| large / small / high-value order | an amount |
| active / lapsed / churned customer | a window, and from which date |
| repeat or returning buyer | more than one order — within what period? |
| high risk, at risk, priority | a score cut-off, or a category list |
| recent | days, and relative to today or to the data's last date |

**Never choose one yourself.** An agent asked "how many large orders" with no
declared threshold picked the 90th percentile — $21.20 — and reported 6,335
orders. Correct arithmetic, disclosed method, defensible statistics, and the
wrong answer, because the business uses $20 and means 7,219.

Picking a plausible threshold is the exact failure this file exists to prevent.
If nobody can tell you the number, leave the measure out and say why. A missing
measure is a question; an invented one is a wrong answer that looks right.

## Two units, one measure

Where a measure could reasonably be read on more than one basis, emit **both**
with distinct names and explicit display names, and let the agent choose:

```yaml
subtotal:     {description: Order value excluding sales tax. This is revenue.}
order_total:  {description: Cash taken from the customer, including sales tax.}
```

Asked for average order value against exactly this pair, Genie returned "$10.84
including tax ($10.29 pre-tax)" — it declined to pick, because both were named.
Collapsing them into one `revenue` measure would have hidden the choice.
