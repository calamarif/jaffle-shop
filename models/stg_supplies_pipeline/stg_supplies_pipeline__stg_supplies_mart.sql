{{
  config({    
    "materialized": "table",
    "alias": "stg_supplies_mart",
    "database": "callum",
    "schema": "demo"
  })
}}

WITH raw_supplies_seed AS (

  SELECT * 
  
  FROM {{ ref('raw_supplies')}}

),

renamed AS (

  SELECT 
    {{ dbt_utils.generate_surrogate_key(['id', 'sku']) }} AS supply_uuid,
    id AS supply_id,
    sku AS product_id,
    name AS supply_name,
    {{ cents_to_dollars('cost') }} AS supply_cost,
    perishable AS is_perishable_supply
  
  FROM raw_supplies_seed

)

SELECT *

FROM renamed
