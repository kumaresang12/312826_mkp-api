from pymilvus import FieldSchema, CollectionSchema, DataType, Collection, utility
from connector.database.milvusConnector import _fetch_milvus_connection_config
from typing import Optional
# text-embedding-3-small → 1536
# text-embedding-3-large → 3072
DEFAULT_EMBEDDING_DIM = 1536


def _extract_embedding_dim(collection: Collection) -> Optional[int]:
    for field in collection.schema.fields:
        if field.name != "embedding":
            continue

        params = getattr(field, "params", None) or {}
        if isinstance(params, dict) and params.get("dim"):
            return int(params["dim"])

        if hasattr(field, "dim") and getattr(field, "dim") is not None:
            return int(getattr(field, "dim"))

    return None


def _create_collection(collection_name: str, embedding_dim: int) -> Collection:
    if utility.has_collection(collection_name):
        collection = Collection(collection_name)
        existing_dim = _extract_embedding_dim(collection)

        if existing_dim is None or existing_dim == embedding_dim:
            return collection

        utility.drop_collection(collection_name)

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
            dim=embedding_dim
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

    return collection


# Milvus Collection Setup
async def create_agent_collection(embedding_dim: Optional[int] = None) -> Collection:
    milvus_connection_config = await _fetch_milvus_connection_config()
    collection_name = milvus_connection_config.get("collection")

    if isinstance(embedding_dim, str) and embedding_dim.isdigit():
        embedding_dim = int(embedding_dim)

    if embedding_dim is not None and (not isinstance(embedding_dim, int) or embedding_dim <= 0):
        raise ValueError("Invalid embedding_dim provided")

    resolved_embedding_dim = embedding_dim or DEFAULT_EMBEDDING_DIM

    if not collection_name:
        raise ValueError("Milvus collection is not configured")

    collection = _create_collection(collection_name, resolved_embedding_dim)

    collection.load()
    return collection