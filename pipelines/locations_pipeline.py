from prophecy_pipeline_sdk.graph import *
from prophecy_pipeline_sdk.properties import *
args = PipelineArgs(label = "locations_pipeline", version = 1, auto_layout = False)

with Pipeline(args) as pipeline:
    locations_pipeline__locations_mart_1 = Process(
        name = "locations_pipeline__locations_mart_1",
        properties = ModelTransform(modelName = "locations_pipeline__locations_mart_1")
    )

