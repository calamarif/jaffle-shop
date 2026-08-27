from prophecy_pipeline_sdk.graph import *
from prophecy_pipeline_sdk.properties import *
args = PipelineArgs(label = "stg_products_pipeline", version = 1, auto_layout = False)

with Pipeline(args) as pipeline:
    raw_products_seed = Process(
        name = "raw_products_seed",
        properties = Dataset(table = Dataset.DBTSource(name = "raw_products", sourceType = "Seed")),
        input_ports = None
    )
    stg_products_pipeline__stg_products_mart = Process(
        name = "stg_products_pipeline__stg_products_mart",
        properties = ModelTransform(modelName = "stg_products_pipeline__stg_products_mart")
    )
    raw_products_seed >> stg_products_pipeline__stg_products_mart
