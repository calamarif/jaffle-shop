{{
  config({    
    "materialized": "table",
    "alias": "orders_mart_pipeline",
    "database": "callum",
    "schema": "demo"
  })
}}

WITH stg_orders_mart AS (

  SELECT * 
  
  FROM {{ source('callum_demo', 'stg_orders_mart') }}

),

stg_products_mart AS (

  SELECT * 
  
  FROM {{ source('callum_demo', 'stg_products_mart') }}

),

stg_order_items_mart AS (

  SELECT * 
  
  FROM {{ source('callum_demo', 'stg_order_items_mart') }}

),

stg_supplies_mart AS (

  SELECT * 
  
  FROM {{ source('callum_demo', 'stg_supplies_mart') }}

),

ord_order_supplies_summary AS (

  SELECT 
    product_id,
    SUM(supply_cost) AS supply_cost
  
  FROM stg_supplies_mart
  
  GROUP BY product_id

),

ord_order_items_joined AS (

  SELECT 
    stg_order_items_mart.order_item_id,
    stg_order_items_mart.order_id,
    stg_order_items_mart.product_id,
    stg_orders_mart.ordered_at,
    stg_products_mart.product_name,
    stg_products_mart.product_price,
    stg_products_mart.is_food_item,
    stg_products_mart.is_drink_item,
    ord_order_supplies_summary.supply_cost
  
  FROM stg_order_items_mart
  LEFT JOIN stg_orders_mart
     ON stg_order_items_mart.order_id = stg_orders_mart.order_id
  LEFT JOIN stg_products_mart
     ON stg_order_items_mart.product_id = stg_products_mart.product_id
  LEFT JOIN ord_order_supplies_summary
     ON stg_order_items_mart.product_id = ord_order_supplies_summary.product_id

),

ord_order_items_summary AS (

  SELECT 
    order_id,
    SUM(supply_cost) AS order_cost,
    SUM(product_price) AS order_items_subtotal,
    COUNT(order_item_id) AS count_order_items,
    SUM(CASE
      WHEN is_food_item
        THEN 1
      ELSE 0
    END) AS count_food_items,
    SUM(CASE
      WHEN is_drink_item
        THEN 1
      ELSE 0
    END) AS count_drink_items
  
  FROM ord_order_items_joined
  
  GROUP BY order_id

),

ord_compute_booleans AS (

  SELECT 
    stg_orders_mart.order_id,
    stg_orders_mart.location_id,
    stg_orders_mart.customer_id,
    stg_orders_mart.subtotal_cents,
    stg_orders_mart.tax_paid_cents,
    stg_orders_mart.order_total_cents,
    stg_orders_mart.subtotal,
    stg_orders_mart.tax_paid,
    stg_orders_mart.order_total,
    stg_orders_mart.ordered_at,
    ord_order_items_summary.order_cost,
    ord_order_items_summary.order_items_subtotal,
    ord_order_items_summary.count_food_items,
    ord_order_items_summary.count_drink_items,
    ord_order_items_summary.count_order_items,
    ord_order_items_summary.count_food_items > 0 AS is_food_order,
    ord_order_items_summary.count_drink_items > 0 AS is_drink_order
  
  FROM stg_orders_mart
  LEFT JOIN ord_order_items_summary
     ON stg_orders_mart.order_id = ord_order_items_summary.order_id

),

ord_customer_order_count AS (

  SELECT 
    *,
    ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY ordered_at ASC) AS customer_order_number
  
  FROM ord_compute_booleans

)

SELECT *

FROM ord_customer_order_count
