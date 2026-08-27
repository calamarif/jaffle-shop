from prophecy_pipeline_sdk.graph import *
from prophecy_pipeline_sdk.properties import *
args = PipelineArgs(label = "stg_locations_pipeline", version = 1, auto_layout = False)

with Pipeline(args) as pipeline:
    raw_stores_seed = Process(
        name = "raw_stores_seed",
        properties = Dataset(table = Dataset.DBTSource(name = "raw_stores", sourceType = "Seed")),
        input_ports = None
    )
    stg_locations_pipeline__stg_locations_mart = Process(
        name = "stg_locations_pipeline__stg_locations_mart",
        properties = ModelTransform(modelName = "stg_locations_pipeline__stg_locations_mart")
    )
    raw_stores_seed >> stg_locations_pipeline__stg_locations_mart
