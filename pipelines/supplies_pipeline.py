from prophecy_pipeline_sdk.graph import *
from prophecy_pipeline_sdk.properties import *
args = PipelineArgs(label = "supplies_pipeline", version = 1, auto_layout = False)

with Pipeline(args) as pipeline:
    supplies_pipeline__supplies_mart_1 = Process(
        name = "supplies_pipeline__supplies_mart_1",
        properties = ModelTransform(modelName = "supplies_pipeline__supplies_mart_1")
    )

