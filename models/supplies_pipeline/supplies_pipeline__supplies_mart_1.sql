{{
  config({    
    "materialized": "table",
    "alias": "supplies_mart",
    "database": "callum",
    "schema": "demo"
  })
}}

WITH stg_supplies_mart AS (

  SELECT * 
  
  FROM {{ source('callum_demo', 'stg_supplies_mart') }}

),

supplies_mart AS (

  SELECT 
    supply_uuid,
    supply_id,
    product_id,
    supply_name,
    supply_cost,
    is_perishable_supply
  
  FROM stg_supplies_mart

)

SELECT *

FROM supplies_mart
