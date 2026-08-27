{{
  config({    
    "materialized": "table",
    "alias": "stg_customers_mart",
    "database": "callum",
    "schema": "demo"
  })
}}

WITH raw_customers_seed AS (

  SELECT * 
  
  FROM {{ ref('raw_customers')}}

),

renamed AS (

  SELECT 
    id AS customer_id,
    name AS customer_name
  
  FROM raw_customers_seed AS raw_customers_source

)

SELECT *

FROM renamed
