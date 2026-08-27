{{
  config({    
    "materialized": "table",
    "alias": "order_items_mart",
    "database": "callum",
    "schema": "demo"
  })
}}

WITH stg_supplies_mart AS (

  SELECT * 
  
  FROM {{ source('callum_demo', 'stg_supplies_mart') }}

),

stg_order_items_mart AS (

  SELECT * 
  
  FROM {{ source('callum_demo', 'stg_order_items_mart') }}

),

stg_products_mart AS (

  SELECT * 
  
  FROM {{ source('callum_demo', 'stg_products_mart') }}

),

stg_orders_mart AS (

  SELECT * 
  
  FROM {{ source('callum_demo', 'stg_orders_mart') }}

),

oi_order_supplies_summary AS (

  SELECT 
    product_id,
    SUM(supply_cost) AS supply_cost
  
  FROM stg_supplies_mart
  
  GROUP BY product_id

),

oi_joined AS (

  SELECT 
    stg_order_items_mart.order_item_id,
    stg_order_items_mart.order_id,
    stg_order_items_mart.product_id,
    stg_orders_mart.ordered_at,
    stg_products_mart.product_name,
    stg_products_mart.product_price,
    stg_products_mart.is_food_item,
    stg_products_mart.is_drink_item,
    oi_order_supplies_summary.supply_cost
  
  FROM stg_order_items_mart
  LEFT JOIN stg_orders_mart
     ON stg_order_items_mart.order_id = stg_orders_mart.order_id
  LEFT JOIN stg_products_mart
     ON stg_order_items_mart.product_id = stg_products_mart.product_id
  LEFT JOIN oi_order_supplies_summary
     ON stg_order_items_mart.product_id = oi_order_supplies_summary.product_id

)

SELECT *

FROM oi_joined
