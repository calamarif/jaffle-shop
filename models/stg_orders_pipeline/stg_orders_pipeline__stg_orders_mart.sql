{{
  config({    
    "materialized": "table",
    "alias": "stg_orders_mart",
    "database": "callum",
    "schema": "demo"
  })
}}

WITH raw_orders_seed AS (

  SELECT * 
  
  FROM {{ ref('raw_orders')}}

),

renamed AS (

  SELECT 
    id AS order_id,
    store_id AS location_id,
    customer AS customer_id,
    subtotal AS subtotal_cents,
    tax_paid AS tax_paid_cents,
    order_total AS order_total_cents,
    {{ cents_to_dollars('subtotal') }} AS subtotal,
    {{ cents_to_dollars('tax_paid') }} AS tax_paid,
    {{ cents_to_dollars('order_total') }} AS order_total,
    {{ dbt.date_trunc('day', 'ordered_at') }} AS ordered_at
  
  FROM raw_orders_seed

)

SELECT *

FROM renamed
