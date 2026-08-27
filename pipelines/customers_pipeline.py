from prophecy_pipeline_sdk.graph import *
from prophecy_pipeline_sdk.properties import *
args = PipelineArgs(label = "customers_pipeline", version = 1, auto_layout = False)

with Pipeline(args) as pipeline:
    customers_pipeline__customers_mart = Process(
        name = "customers_pipeline__customers_mart",
        properties = ModelTransform(modelName = "customers_pipeline__customers_mart"),
        input_ports = ["in_0", "in_1"]
    )

