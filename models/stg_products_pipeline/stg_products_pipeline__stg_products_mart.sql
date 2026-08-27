{{
  config({    
    "materialized": "table",
    "alias": "stg_products_mart",
    "database": "callum",
    "schema": "demo"
  })
}}

WITH raw_products_seed AS (

  SELECT * 
  
  FROM {{ ref('raw_products')}}

),

renamed AS (

  SELECT 
    sku AS product_id,
    name AS product_name,
    type AS product_type,
    description AS product_description,
    {{ cents_to_dollars('price') }} AS product_price,
    coalesce(
      type = 'jaffle', 
      false) AS is_food_item,
    coalesce(
      type = 'beverage', 
      false) AS is_drink_item
  
  FROM raw_products_seed

)

{#Loads product data from the staging table for further processing and analysis.#}
SELECT *

FROM renamed
