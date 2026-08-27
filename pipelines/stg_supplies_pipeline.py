from prophecy_pipeline_sdk.graph import *
from prophecy_pipeline_sdk.properties import *
args = PipelineArgs(label = "stg_supplies_pipeline", version = 1, auto_layout = False)

with Pipeline(args) as pipeline:
    raw_supplies_seed = Process(
        name = "raw_supplies_seed",
        properties = Dataset(table = Dataset.DBTSource(name = "raw_supplies", sourceType = "Seed")),
        input_ports = None
    )
    stg_supplies_pipeline__stg_supplies_mart = Process(
        name = "stg_supplies_pipeline__stg_supplies_mart",
        properties = ModelTransform(modelName = "stg_supplies_pipeline__stg_supplies_mart")
    )
    raw_supplies_seed >> stg_supplies_pipeline__stg_supplies_mart
