from prophecy_pipeline_sdk.graph import *
from prophecy_pipeline_sdk.properties import *
args = PipelineArgs(label = "orders_pipeline", version = 1, auto_layout = False)

with Pipeline(args) as pipeline:
    orders_pipeline__orders_mart = Process(
        name = "orders_pipeline__orders_mart",
        properties = ModelTransform(modelName = "orders_pipeline__orders_mart"),
        input_ports = ["in_0", "in_1", "in_2", "in_3", "in_4"]
    )

