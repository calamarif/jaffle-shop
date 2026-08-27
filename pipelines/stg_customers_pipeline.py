from prophecy_pipeline_sdk.graph import *
from prophecy_pipeline_sdk.properties import *
args = PipelineArgs(label = "stg_customers_pipeline", version = 1, auto_layout = False)

with Pipeline(args) as pipeline:
    raw_customers_seed = Process(
        name = "raw_customers_seed",
        properties = Dataset(table = Dataset.DBTSource(name = "raw_customers", sourceType = "Seed")),
        input_ports = None
    )
    stg_customers_pipeline__stg_customers_mart = Process(
        name = "stg_customers_pipeline__stg_customers_mart",
        properties = ModelTransform(modelName = "stg_customers_pipeline__stg_customers_mart")
    )
    raw_customers_seed >> stg_customers_pipeline__stg_customers_mart
