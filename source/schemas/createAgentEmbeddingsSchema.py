from pymilvus import FieldSchema, CollectionSchema, DataType, Collection, utility
import os

# Milvus Configuration
MILVUS_COLLECTION = os.getenv("MILVUS_COLLECTION")
# text-embedding-3-small → 1536
# text-embedding-3-large → 3072
EMBEDDING_DIM = 1536


# Milvus Collection Setup
def create_agent_collection() -> Collection:
    if not utility.has_collection(MILVUS_COLLECTION):
        fields = [
            FieldSchema(
                name="asset_id",
                dtype=DataType.VARCHAR,
                max_length=256,
                is_primary=True,
                auto_id=False
            ),
            FieldSchema(
                name="embedding",
                dtype=DataType.FLOAT_VECTOR,
                dim=EMBEDDING_DIM
            )
        ]

        schema = CollectionSchema(
            fields=fields,
            description="Contribution agent vector search collection"
        )

        collection = Collection(
            name=MILVUS_COLLECTION,
            schema=schema
        )

        collection.create_index(
            field_name="embedding",
            index_params={
                "metric_type": "COSINE",
                "index_type": "HNSW",
                "params": {"M": 16, "efConstruction": 200}
            }
        )
    else:
        collection = Collection(MILVUS_COLLECTION)

    collection.load()
    return collection