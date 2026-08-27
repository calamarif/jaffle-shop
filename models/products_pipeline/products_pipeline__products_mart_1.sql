{{
  config({    
    "materialized": "table",
    "alias": "products_mart",
    "database": "callum",
    "schema": "demo"
  })
}}

WITH stg_products_mart AS (

  SELECT * 
  
  FROM {{ source('callum_demo', 'stg_products_mart') }}

),

products_mart AS (

  SELECT 
    product_id,
    product_name,
    product_type,
    product_description,
    product_price,
    is_food_item,
    is_drink_item
  
  FROM stg_products_mart

)

SELECT *

FROM products_mart
