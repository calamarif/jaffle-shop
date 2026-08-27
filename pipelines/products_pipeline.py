from prophecy_pipeline_sdk.graph import *
from prophecy_pipeline_sdk.properties import *
args = PipelineArgs(label = "products_pipeline", version = 1, auto_layout = False)

with Pipeline(args) as pipeline:
    products_pipeline__products_mart_1 = Process(
        name = "products_pipeline__products_mart_1",
        properties = ModelTransform(modelName = "products_pipeline__products_mart_1")
    )

