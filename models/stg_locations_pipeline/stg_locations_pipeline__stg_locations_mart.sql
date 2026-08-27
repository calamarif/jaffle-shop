{{
  config({    
    "materialized": "table",
    "alias": "stg_locations_mart",
    "database": "callum",
    "schema": "demo"
  })
}}

WITH raw_stores_seed AS (

  SELECT * 
  
  FROM {{ ref('raw_stores')}}

),

renamed AS (

  SELECT 
    id AS location_id,
    name AS location_name,
    tax_rate,
    {{ dbt.date_trunc('day', 'opened_at') }} AS opened_date
  
  FROM raw_stores_seed

)

SELECT *

FROM renamed
