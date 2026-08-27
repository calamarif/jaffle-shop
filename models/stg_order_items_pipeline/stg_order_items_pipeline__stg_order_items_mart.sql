{{
  config({    
    "materialized": "table",
    "alias": "stg_order_items_mart",
    "database": "callum",
    "schema": "demo"
  })
}}

WITH raw_items_seed AS (

  SELECT * 
  
  FROM {{ ref('raw_items')}}

),

renamed AS (

  SELECT 
    id AS order_item_id,
    order_id,
    sku AS product_id
  
  FROM raw_items_seed

)

SELECT *

FROM renamed
