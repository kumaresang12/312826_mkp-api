from fastapi import APIRouter, Depends
from typing import Union
from connector.database.postgresConnector import get_db_pool
from services.llmconfigService  import create_llm_config, update_llm_config
from services.appConfigServicegraphql import get_config_by_type_and_name
from schemas.llmconfig import (
    ResponseModel,
    LlmconfigResponseModel,
    LlmconfigCreate,
    LlmconfigGet,
)

router = APIRouter()

@router.get("/llmconfig", response_model=Union[LlmconfigResponseModel, ResponseModel])
async def get_all_llm_config(pool=Depends(get_db_pool)):
    try:
        llm_config = await get_config_by_type_and_name(pool, "LLM", "AZUREOPENAI")

        if not llm_config:
            return ResponseModel(
                status_code=404,
                status_message="Failed",
                data="LLM config not found"
            )

        config_data = llm_config.get("config_data") or {}
        secret_data = llm_config.get("secret_data") or {}

        configs = [
            LlmconfigGet(
                llm_id=llm_config.get("id") or 0,
                agent_orchestrator_name=llm_config.get("config_name"),
                provider=config_data.get("provider"),
                model=config_data.get("model") or "",
                model_description=config_data.get("model_description"),
                version=config_data.get("version"),
                endpoint=config_data.get("endpoint"),
                token=secret_data.get("token") or "",
            )
        ]

        return LlmconfigResponseModel(
            status_code=200,
            status_message="Success",
            data=configs
        )
    except Exception as e:
        return ResponseModel(
            status_code=500,
            status_message="Failed",
            data=str(e)
        )

@router.post("/llmconfig", response_model=ResponseModel)
async def create_llm_configuration(
    llmconfig: LlmconfigCreate,
    pool=Depends(get_db_pool)
):
    try:
        await create_llm_config(pool, llmconfig)
        return ResponseModel(
            status_code=200,
            status_message="Success",
            data="LLM config created successfully"
        )
    except Exception as e:
        return ResponseModel(
            status_code=500,
            status_message="Failed",
            data=str(e)
        )

@router.delete("/llmconfig/{llm_id}", response_model=ResponseModel)
async def delete_llm_config(llm_id: int, pool=Depends(get_db_pool)):
    async with pool.acquire() as conn:
        result = await conn.execute(
            "DELETE FROM neump.llm_config WHERE llm_id = $1",
            llm_id
        )

        if result == "DELETE 0":
            return ResponseModel(
                status_code=404,
                status_message="Failed",
                data=f"LLM config with id {llm_id} not found"
            )

        return ResponseModel(
            status_code=200,
            status_message="Success",
            data=f"LLM config with id {llm_id} deleted successfully"
        )



@router.put("/llmconfig/{llm_id}", response_model=ResponseModel)
async def update_llm_configuration(
    llm_id: int,
    llmconfig: LlmconfigCreate,
    pool=Depends(get_db_pool)
):
    try:
        result = await update_llm_config(pool, llm_id, llmconfig)

        if result == "UPDATE 0":
            return ResponseModel(
                status_code=404,
                status_message="Failed",
                data=f"LLM config with id {llm_id} not found"
            )

        return ResponseModel(
            status_code=200,
            status_message="Success",
            data=f"LLM config with id {llm_id} updated successfully"
        )

    except Exception as e:
        return ResponseModel(
            status_code=500,
            status_message="Failed",
            data=str(e)
        )
