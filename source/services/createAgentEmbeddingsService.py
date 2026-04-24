from openai import AzureOpenAI
import os
import json
from connector.database.milvusConnector import connect_to_milvus
from schemas.createAgentEmbeddingsSchema import create_agent_collection
from connector.database import postgresConnector
from services.llmconfigServicegraphql import get_all_llm_configs
from services.encryption.encryptionData import encrypt_key, decrypt_key

async def load_llm_config():
    db_pool = await postgresConnector.get_db_pool()
    llm_details = await get_all_llm_configs(db_pool)
    filtered_llm_details = [
        llm
        for llm in llm_details
        if str(llm.get("agent_orchestrator_name", "")).lower() == "neump"
        and str(llm.get("provider", "")).lower() == "azure openai"
    ]

    for llm in filtered_llm_details:
        if llm.get("token"):
            decrypted_token, ok = decrypt_key(str(llm["token"]))
            if not ok:
                raise Exception("Decryption failed for llm token")
            llm["token"] = decrypted_token

    return filtered_llm_details

EMBEDDING_DEPLOYMENT = os.getenv("AZURE_OPENAI_EMBEDDING_DEPLOYMENT")
API_VERSION = os.getenv("AZURE_OPENAI_API_VERSION")

# Azure OpenAI Embedding
async def generate_text_embedding(data: str) -> list[float]:
    if not isinstance(data, str) or not data.strip():
        raise ValueError("Embedding input must be a non-empty string")

    text = json.dumps(data, ensure_ascii=False)
    llm_details = await load_llm_config()
    
    # Azure OpenAI
    client = AzureOpenAI(
        api_key=llm_details[0]["token"],
        api_version=API_VERSION,
        azure_endpoint=llm_details[0]["endpoint"]
    )

    response = client.embeddings.create(
        model=EMBEDDING_DEPLOYMENT,
        input=[text]
    )

    embedding = response.data[0].embedding
    return list(map(float, embedding))

# Azure OpenAI Embedding
async def generate_query_embedding(text: str) -> list[float]:
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Embedding input must be a non-empty string")
    
    llm_details = await load_llm_config()
    
    # Azure OpenAI
    client = AzureOpenAI(
        api_key=llm_details[0]["token"],
        api_version=API_VERSION,
        azure_endpoint=llm_details[0]["endpoint"]
    )

    response = client.embeddings.create(
        model=EMBEDDING_DEPLOYMENT,
        input=[text]
    )

    embedding = response.data[0].embedding
    return list(map(float, embedding))

async def create_agent_embeddings(agent_input: dict):
    if not connect_to_milvus():
        return {
            "status_code": 1,
            "status_message": "Milvus connection failed",
        }

    embedding = await generate_text_embedding(json.dumps(agent_input["manifest"], ensure_ascii=False))
    collection = create_agent_collection()

    collection.insert([
        [agent_input["asset_id"]],
        [embedding],
    ])

    collection.flush()

    return {
        "status_code": 0,
        "status_message": "Agent embeddings created successfully",
    }
