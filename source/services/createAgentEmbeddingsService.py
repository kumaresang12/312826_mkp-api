import json
from litellm import embedding
from connector.database.milvusConnector import connect_to_milvus
from schemas.createAgentEmbeddingsSchema import create_agent_collection
from connector.database import postgresConnector
from services.appConfigServicegraphql import get_config_by_type_and_name

async def load_llm_config(config_type: str, config_name: str):
    db_pool = await postgresConnector.get_db_pool()
    llm_config = await get_config_by_type_and_name(db_pool, config_type, config_name)

    if not llm_config:
        raise Exception("LLM config not found")

    config_data = llm_config.get("config_data") or {}
    secret_data = llm_config.get("secret_data") or {}

    if not config_data:
        raise Exception("Invalid LLM config")

    return {
        "config_data": config_data,
        "secret_data": secret_data,
    }

async def _generate_embedding(input_text: str) -> list[float]:
    if not isinstance(input_text, str) or not input_text.strip():
        raise ValueError("Embedding input must be a non-empty string")

    response_llm_config = await load_llm_config("EMBEDDING", "LITELLM_EMBEDDING")

    response_secret_data = response_llm_config["secret_data"]
    response_config_data = response_llm_config["config_data"]

    response = embedding(
        model=response_config_data["model"],
        input=[input_text],
        api_key=response_secret_data["token"],
        api_base=response_config_data["endpoint"],
    )

    try:
        response_data = response["data"] if isinstance(response, dict) else response.data
        first_item = response_data[0]
    except Exception as e:
        raise ValueError(f"LiteLLM embedding response is invalid: {str(e)}")

    embedding_vector = first_item.get("embedding") if isinstance(first_item, dict) else getattr(first_item, "embedding", None)
    if embedding_vector is None or not isinstance(embedding_vector, list) or len(embedding_vector) == 0:
        raise ValueError("LiteLLM embedding vector missing in response")

    return list(map(float, embedding_vector))

# Approx character budget per chunk. Kept conservative so a chunk stays well
# under the embedding model's max input tokens (~4 chars per token heuristic).
DEFAULT_CHUNK_SIZE = 2000
DEFAULT_CHUNK_OVERLAP = 200

def _chunk_text(text: str, chunk_size: int = DEFAULT_CHUNK_SIZE, overlap: int = DEFAULT_CHUNK_OVERLAP) -> list[str]:
    if not isinstance(text, str) or not text.strip():
        return []

    if chunk_size <= 0:
        raise ValueError("chunk_size must be a positive integer")

    overlap = max(0, min(overlap, chunk_size - 1))

    chunks: list[str] = []
    start = 0
    text_length = len(text)

    while start < text_length:
        end = start + chunk_size
        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end >= text_length:
            break
        start = end - overlap

    return chunks

def _mean_pool(vectors: list[list[float]]) -> list[float]:
    if not vectors:
        raise ValueError("Cannot pool an empty list of embedding vectors")

    dimension = len(vectors[0])
    if any(len(vector) != dimension for vector in vectors):
        raise ValueError("All embedding vectors must share the same dimension")

    return [sum(values) / len(vectors) for values in zip(*vectors)]

async def generate_text_embedding(text: str, chunk_size: int = DEFAULT_CHUNK_SIZE, overlap: int = DEFAULT_CHUNK_OVERLAP) -> list[float]:
    """
    Embed text that may exceed the model's max input size by splitting it into chunks, embedding each chunk, and mean-pooling the results into a single
    vector. Small inputs fall back to a single embedding call.
    """
    chunks = _chunk_text(text, chunk_size, overlap)

    if not chunks:
        raise ValueError("Embedding input must be a non-empty string")

    if len(chunks) == 1:
        return await _generate_embedding(chunks[0])

    chunk_embeddings = [await _generate_embedding(chunk) for chunk in chunks]
    return _mean_pool(chunk_embeddings)


async def generate_query_embedding(text: str) -> list[float]:
    return await _generate_embedding(text)

async def create_agent_embeddings(agent_input: dict):
    if not await connect_to_milvus():
        return {
            "status_code": 1,
            "status_message": "Milvus connection failed",
        }

    try:
        embedding = await generate_text_embedding(json.dumps(agent_input["manifest"], ensure_ascii=False))
    except Exception as e:
        return {
            "status_code": 1,
            "status_message": f"Embedding creation failed: {str(e)}",
        }

    if not embedding:
        return {
            "status_code": 1,
            "status_message": "Embedding creation failed: empty embedding vector",
        }

    try:
        embedding_dimension = (await load_llm_config("EMBEDDING", "LITELLM_EMBEDDING"))["config_data"].get("embedding_dimension")
        collection = await create_agent_collection(embedding_dimension)
    except Exception as e:
        return {
            "status_code": 1,
            "status_message": f"Collection validation failed: {str(e)}",
        }

    collection.insert([
         [agent_input["asset_id"]],
         [embedding],
     ])

    collection.flush()

    return {
        "status_code": 0,
        "status_message": "Embeddings created successfully",
    }
