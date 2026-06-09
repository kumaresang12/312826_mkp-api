from openai import AzureOpenAI
import json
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

    client_llm_config = await load_llm_config("LLM","AZUREOPENAI")
    response_llm_config = await load_llm_config("EMBEDDING", "AZUREOPENAI_EMBEDDING")

    client_config_data = client_llm_config["config_data"]
    client_secret_data = client_llm_config["secret_data"]
    response_config_data = response_llm_config["config_data"]

    client = AzureOpenAI(
        api_key=client_secret_data["token"],
        api_version=client_config_data["api_version"],
        azure_endpoint=client_config_data["endpoint"]
    )

    response = client.embeddings.create(
        model=response_config_data["model"],
        input=[input_text]
    )

    embedding = response.data[0].embedding
    return list(map(float, embedding))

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

    embedding = await generate_text_embedding(json.dumps(agent_input["manifest"], ensure_ascii=False))
    collection = await create_agent_collection()

    collection.insert([
         [agent_input["asset_id"]],
         [embedding],
     ])

    collection.flush()

    return {
        "status_code": 0,
        "status_message": "Embeddings created successfully",
    }
