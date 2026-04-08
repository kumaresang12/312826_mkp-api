from fastapi import APIRouter, Depends
from typing import Union
from connector.database.postgresConnector import get_db_pool
from schemas.projectDetails import (
    ProjectDetailsCreate,
    ProjectDetailsGet,
    ResponseModel,
    ProjectDetailsResponseModel,
)
import services.projectDetailsService as service

router = APIRouter()


@router.get(
    "/projects",
    response_model=Union[ProjectDetailsResponseModel, ResponseModel],
)
async def get_projects(pool=Depends(get_db_pool)):
    try:
        projects = await service.get_all_projects(pool)
        return ProjectDetailsResponseModel(
            status_code=200,
            status_message="Success",
            data=projects,
        )
    except Exception as e:
        return ResponseModel(status_code=500, status_message="Failed", data=str(e))


@router.post("/projects", response_model=ResponseModel)
async def create_project_api(
    project: ProjectDetailsCreate,
    pool=Depends(get_db_pool),
):
    try:
        project_id = await service.create_project(pool, project)
        return ResponseModel(
            status_code=200,
            status_message="Success",
            data=f"Project created with ID: {project_id}",
        )
    except Exception as e:
        return ResponseModel(status_code=500, status_message="Failed", data=str(e))


@router.get(
    "/projects/{project_id}",
    response_model=Union[ProjectDetailsGet, ResponseModel],
)
async def get_project_by_id_api(
    project_id: int,
    pool=Depends(get_db_pool),
):
    try:
        project = await service.get_project_by_id(pool, project_id)
        if not project:
            return ResponseModel(
                status_code=404,
                status_message="Failed",
                data=f"Active project with ID {project_id} not found",
            )
        return project
    except Exception as e:
        return ResponseModel(status_code=500, status_message="Failed", data=str(e))


@router.put("/projects/{project_id}", response_model=ResponseModel)
async def update_project_api(
    project_id: int,
    project: ProjectDetailsCreate,
    pool=Depends(get_db_pool),
):
    try:
        result = await service.update_project(pool, project_id, project)
        if result == "UPDATE 0":
            return ResponseModel(
                status_code=404,
                status_message="Failed",
                data=f"Project with ID {project_id} not found",
            )
        return ResponseModel(
            status_code=200,
            status_message="Success",
            data="Project updated successfully",
        )
    except Exception as e:
        return ResponseModel(status_code=500, status_message="Failed", data=str(e))


@router.delete("/projects/{project_id}", response_model=ResponseModel)
async def delete_project_api(
    project_id: int,
    pool=Depends(get_db_pool),
):
    try:
        result = await service.delete_project(pool, project_id)
        if result == "DELETE 0":
            return ResponseModel(
                status_code=404,
                status_message="Failed",
                data=f"Project with ID {project_id} not found",
            )
        return ResponseModel(
            status_code=200,
            status_message="Success",
            data=f"Project with ID {project_id} deleted successfully",
        )
    except Exception as e:
        return ResponseModel(status_code=500, status_message="Failed", data=str(e))
