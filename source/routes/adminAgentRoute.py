from fastapi import APIRouter, Depends
from typing import Union
from connector.database.postgresConnector import get_db_pool
from schemas.admin_agent import (
    AdminAgentCreate,
    AdminAgentGet,
    ResponseModel,
    AdminAgentResponseModel,
    AdminAgentUpdate,
)
import services.adminAgentService as service

router = APIRouter()

@router.get("/admin_agents", response_model=Union[AdminAgentResponseModel, ResponseModel])
async def get_admin_agents(pool=Depends(get_db_pool)):
    try:
        agents = await service.get_all_admin_agents(pool)
        return AdminAgentResponseModel(
            status_code=200,
            status_message="Success",
            data=agents,
        )
    except Exception as e:
        return ResponseModel(status_code=500, status_message="Failed", data=str(e))

@router.get("/admin_agents_setting", response_model=Union[AdminAgentResponseModel, ResponseModel])
async def get_admin_agents_setting(pool=Depends(get_db_pool)):
    try:
        agents = await service.get_all_admin_agents_setting(pool)
        return AdminAgentResponseModel(
            status_code=200,
            status_message="Success",
            data=agents,
        )
    except Exception as e:
        return ResponseModel(status_code=500, status_message="Failed", data=str(e))

@router.post("/admin_agents", response_model=ResponseModel)
async def create_admin_agent_api(agent: AdminAgentCreate, pool=Depends(get_db_pool)):
    try:
        admin_agent_id = await service.create_admin_agent(pool, agent)
        return ResponseModel(
            status_code=200,
            status_message="Success",
            data=f"Admin agent created with ID: {admin_agent_id}"
        )
    except Exception as e:
        return ResponseModel(status_code=500, status_message="Failed", data=str(e))

@router.get("/admin_agents/{admin_agent_id}", response_model=Union[AdminAgentGet, ResponseModel])
async def get_admin_agent_api(admin_agent_id: int, pool=Depends(get_db_pool)):
    try:
        agent = await service.get_admin_agent_by_id(pool, admin_agent_id)
        if not agent:
            return ResponseModel(
                status_code=404,
                status_message="Failed",
                data=f"Active admin agent with ID {admin_agent_id} not found"
            )
        return agent
    except Exception as e:
        return ResponseModel(status_code=500, status_message="Failed", data=str(e))

@router.put("/admin_agents/{admin_agent_id}", response_model=ResponseModel)
async def update_admin_agent_api(admin_agent_id: int, agent_update: AdminAgentUpdate, pool=Depends(get_db_pool)):
    try:
        # Call service with 'is_active' field
        admin_agent_id_updated = await service.update_admin_agent(pool, admin_agent_id, agent_update.is_active)
        
        if not admin_agent_id_updated:
            return ResponseModel(
                status_code=404,
                status_message="Failed",
                data=f"Admin agent with ID {admin_agent_id} not found"
            )
        return ResponseModel(status_code=200, status_message="Success", data="Admin agent updated successfully")
    except Exception as e:
        return ResponseModel(status_code=500, status_message="Failed", data=str(e))


@router.delete("/admin_agents/{admin_agent_id}", response_model=ResponseModel)
async def delete_admin_agent_api(admin_agent_id: int, pool=Depends(get_db_pool)):
    try:
        result = await service.delete_admin_agent(pool, admin_agent_id)
        if result == "DELETE 0":
            return ResponseModel(
                status_code=404,
                status_message="Failed",
                data=f"Admin agent with ID {admin_agent_id} not found"
            )
        return ResponseModel(status_code=200, status_message="Success", data=f"Admin agent with ID {admin_agent_id} deleted successfully")
    except Exception as e:
        return ResponseModel(status_code=500, status_message="Failed", data=str(e))

