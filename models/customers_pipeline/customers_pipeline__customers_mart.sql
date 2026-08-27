{{
  config({    
    "materialized": "table",
    "alias": "customers_mart",
    "database": "callum",
    "schema": "demo"
  })
}}

WITH orders_source AS (

  SELECT * 
  
  FROM {{ source('callum_demo', 'orders_mart_pipeline') }}

),

stg_customers_source AS (

  SELECT * 
  
  FROM {{ source('callum_demo', 'stg_customers_mart') }}

),

cust_orders_summary AS (

  SELECT 
    customer_id,
    COUNT(DISTINCT order_id) AS count_lifetime_orders,
    COUNT(DISTINCT order_id) > 1 AS is_repeat_buyer,
    MIN(ordered_at) AS first_ordered_at,
    MAX(ordered_at) AS last_ordered_at,
    SUM(subtotal) AS lifetime_spend_pretax,
    SUM(tax_paid) AS lifetime_tax_paid,
    SUM(order_total) AS lifetime_spend
  
  FROM orders_source
  
  GROUP BY customer_id

),

cust_joined AS (

  SELECT 
    stg_customers_source.customer_id,
    stg_customers_source.customer_name,
    cust_orders_summary.count_lifetime_orders,
    cust_orders_summary.first_ordered_at,
    cust_orders_summary.last_ordered_at,
    cust_orders_summary.lifetime_spend_pretax,
    cust_orders_summary.lifetime_tax_paid,
    cust_orders_summary.lifetime_spend,
    CASE
      WHEN cust_orders_summary.is_repeat_buyer
        THEN 'returning'
      ELSE 'new'
    END AS customer_type
  
  FROM stg_customers_source
  LEFT JOIN cust_orders_summary
     ON stg_customers_source.customer_id = cust_orders_summary.customer_id

)

SELECT *

FROM cust_joined
