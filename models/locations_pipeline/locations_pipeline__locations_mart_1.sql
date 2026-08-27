{{
  config({    
    "materialized": "table",
    "alias": "locations_mart",
    "database": "callum",
    "schema": "demo"
  })
}}

WITH stg_locations_mart AS (

  SELECT * 
  
  FROM {{ source('callum_demo', 'stg_locations_mart') }}

),

locations_mart AS (

  SELECT 
    location_id,
    location_name,
    tax_rate,
    opened_date
  
  FROM stg_locations_mart

)

SELECT *

FROM locations_mart
