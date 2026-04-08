from fastapi import APIRouter, Depends
from typing import Union
from connector.database.postgresConnector import get_db_pool
from schemas.agentTableSchema import (
    AgentCreate,
    AgentGet,
    ResponseModel,
    AgentResponseModel,
)
import services.agentService as service

router = APIRouter()

@router.get("/agents", response_model=Union[AgentResponseModel, ResponseModel])
async def get_agents(pool=Depends(get_db_pool)):
    try:
        agents = await service.get_all_agents(pool)
        return AgentResponseModel(
            status_code=200,
            status_message="Success",
            data=agents,
        )
    except Exception as e:
        return ResponseModel(status_code=500, status_message="Failed", data=str(e))

@router.post("/agents", response_model=ResponseModel)
async def create_agent_api(agent: AgentCreate, pool=Depends(get_db_pool)):
    try:
        created, agent_id, reason = await service.create_agent(pool, agent)
        if created:
            return ResponseModel(
                status_code=200,
                status_message="Success",
                data=f"Agent created with ID: {agent_id}"
            )
        return ResponseModel(
            status_code=409,
            status_message="Failed",
            data=reason
        )
    except Exception as e:
        return ResponseModel(status_code=500, status_message="Failed", data=str(e))

@router.get("/agents/{agent_id}", response_model=Union[AgentGet, ResponseModel])
async def get_agent_api(agent_id: int, pool=Depends(get_db_pool)):
    try:
        agent = await service.get_agent_by_id(pool, agent_id)
        if not agent:
            return ResponseModel(
                status_code=404,
                status_message="Failed",
                data=f"Agent with ID {agent_id} not found"
            )
        return agent
    except Exception as e:
        return ResponseModel(status_code=500, status_message="Failed", data=str(e))

@router.put("/agents/{agent_id}", response_model=ResponseModel)
async def update_agent_api(agent_id: int, agent: AgentCreate, pool=Depends(get_db_pool)):
    try:
        result = await service.update_agent(pool, agent_id, agent)
        if result == "UPDATE 0":
            return ResponseModel(
                status_code=404,
                status_message="Failed",
                data=f"Agent with ID {agent_id} not found"
            )
        return ResponseModel(status_code=200, status_message="Success", data="Admin agent updated successfully")
    except Exception as e:
        return ResponseModel(status_code=500, status_message="Failed", data=str(e))

@router.delete("/agents/{agent_id}", response_model=ResponseModel)
async def delete_agent_api(agent_id: int, pool=Depends(get_db_pool)):
    try:
        result = await service.delete_agent(pool, agent_id)
        if result == "DELETE 0":
            return ResponseModel(
                status_code=404,
                status_message="Failed",
                data=f"Agent with ID {agent_id} not found"
            )
        return ResponseModel(status_code=200, status_message="Success", data=f"Agent with ID {agent_id} deleted successfully")
    except Exception as e:
        return ResponseModel(status_code=500, status_message="Failed", data=str(e))
