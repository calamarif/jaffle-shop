from prophecy_pipeline_sdk.graph import *
from prophecy_pipeline_sdk.properties import *
args = PipelineArgs(label = "stg_order_items_pipeline", version = 1, auto_layout = False)

with Pipeline(args) as pipeline:
    raw_items_seed = Process(
        name = "raw_items_seed",
        properties = Dataset(table = Dataset.DBTSource(name = "raw_items", sourceType = "Seed")),
        input_ports = None
    )
    stg_order_items_pipeline__stg_order_items_mart = Process(
        name = "stg_order_items_pipeline__stg_order_items_mart",
        properties = ModelTransform(modelName = "stg_order_items_pipeline__stg_order_items_mart")
    )
    raw_items_seed >> stg_order_items_pipeline__stg_order_items_mart
