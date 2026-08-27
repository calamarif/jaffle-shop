from prophecy_pipeline_sdk.graph import *
from prophecy_pipeline_sdk.properties import *
args = PipelineArgs(label = "order_items_pipeline", version = 1, auto_layout = False)

with Pipeline(args) as pipeline:
    order_items_pipeline__order_items_mart = Process(
        name = "order_items_pipeline__order_items_mart",
        properties = ModelTransform(modelName = "order_items_pipeline__order_items_mart"),
        input_ports = ["in_0", "in_1", "in_2", "in_3"]
    )

