from prophecy_pipeline_sdk.graph import *
from prophecy_pipeline_sdk.properties import *
args = PipelineArgs(label = "stg_orders_pipeline", version = 1, auto_layout = False)

with Pipeline(args) as pipeline:
    raw_orders_seed = Process(
        name = "raw_orders_seed",
        properties = Dataset(table = Dataset.DBTSource(name = "raw_orders", sourceType = "Seed")),
        input_ports = None
    )
    stg_orders_pipeline__stg_orders_mart = Process(
        name = "stg_orders_pipeline__stg_orders_mart",
        properties = ModelTransform(modelName = "stg_orders_pipeline__stg_orders_mart")
    )
    raw_orders_seed >> stg_orders_pipeline__stg_orders_mart
