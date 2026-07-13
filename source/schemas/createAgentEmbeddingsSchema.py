from pymilvus import FieldSchema, CollectionSchema, DataType, Collection, utility
from connector.database.milvusConnector import _fetch_milvus_connection_config
# text-embedding-3-small → 1536
# text-embedding-3-large → 3072
EMBEDDING_DIM = 1536


# Milvus Collection Setup
async def create_agent_collection() -> Collection:
    milvus_connection_config = await _fetch_milvus_connection_config()
    collection_name = milvus_connection_config.get("collection")

    if not collection_name:
        raise ValueError("Milvus collection is not configured")

    if not utility.has_collection(collection_name):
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
            name=collection_name,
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
        collection = Collection(collection_name)

    collection.load()
    return collection