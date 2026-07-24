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

async def generate_text_embedding(data: str) -> list[float]:
    text = json.dumps(data, ensure_ascii=False)
    return await _generate_embedding(text)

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
